"""LLM adapter for OpenAI-compatible chat APIs. ClassAct uses it with Groq's free tier: open-weight
models (Llama 3.3, GPT-OSS) served fast enough for a live voice class.

It accepts the same Anthropic-shaped arguments as AnthropicLLM (system as text blocks, messages
with string or block content), so the engine never knows which provider is behind it."""

import json
from collections.abc import AsyncIterator
from typing import Any, TypeVar

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from classact.integrations.llm import LLMError

log = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
# Models that accept response_format json_schema with strict decoding and a reasoning_effort knob.
STRICT_SCHEMA_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
# Hybrid reasoning models: thinking is switched off, since a live classroom turn can't wait for it.
NO_THINKING_PREFIXES = ("qwen/",)


def _text(content: Any) -> str:
    """Flatten Anthropic-style content (a string or a list of text blocks) to plain text."""
    if isinstance(content, str):
        return content
    return "\n\n".join(b.get("text", "") for b in content if isinstance(b, dict))


def strict_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """A pydantic model's JSON schema rewritten for strict decoding: $refs inlined, every object
    closed (additionalProperties false) with all its properties required, defaults dropped."""
    raw = schema.model_json_schema()
    defs: dict[str, Any] = raw.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return walk(defs[node["$ref"].split("/")[-1]])
        out = {k: walk(v) for k, v in node.items() if k not in ("default", "title")}
        if out.get("type") == "object" and "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    result: dict[str, Any] = walk(raw)
    return result


class OpenAICompatLLM:
    def __init__(self, api_key: str, http: httpx.AsyncClient, base_url: str = GROQ_BASE_URL) -> None:
        self._key = api_key
        self._http = http
        self._base = base_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        if not self._key:
            raise LLMError("no LLM API key configured (set GROQ_API_KEY)")
        return {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}

    @staticmethod
    def _raise_for(r: httpx.Response) -> None:
        if r.status_code == 429:
            raise LLMError(f"rate limited (retry after {r.headers.get('retry-after', '?')}s)")
        if r.status_code >= 400:
            raise LLMError(f"api error {r.status_code}: {r.text[:300]}")

    def _body(
        self, model: str, messages: list[dict[str, Any]], max_tokens: int, effort: str
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"model": model, "messages": messages, "max_completion_tokens": max_tokens}
        if model in STRICT_SCHEMA_MODELS:
            body["reasoning_effort"] = effort if effort in ("low", "medium", "high") else "low"
            body["include_reasoning"] = False
        elif model.startswith(NO_THINKING_PREFIXES):
            body["reasoning_effort"] = "none"
        return body

    async def stream_text(
        self,
        *,
        model: str,
        system: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        max_tokens: int,
        effort: str = "low",
    ) -> AsyncIterator[str]:
        chat = [{"role": "system", "content": _text(system)}] + [
            {"role": m["role"], "content": _text(m["content"])} for m in messages
        ]
        body = self._body(model, chat, max_tokens, effort) | {"stream": True, "temperature": 0.8}
        try:
            async with self._http.stream(
                "POST", f"{self._base}/chat/completions", json=body, headers=self._headers()
            ) as r:
                if r.status_code >= 400:
                    await r.aread()
                    self._raise_for(r)
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    piece = (choices[0].get("delta") or {}).get("content") if choices else None
                    if piece:
                        yield piece
        except httpx.HTTPError as e:
            raise LLMError(f"connection error: {e}") from e

    async def _complete(self, body: dict[str, Any]) -> str:
        try:
            r = await self._http.post(f"{self._base}/chat/completions", json=body, headers=self._headers())
        except httpx.HTTPError as e:
            raise LLMError(f"connection error: {e}") from e
        self._raise_for(r)
        choice = (r.json().get("choices") or [{}])[0]
        if choice.get("finish_reason") == "length":
            raise LLMError("output was cut off at max tokens")
        content: str = (choice.get("message") or {}).get("content") or ""
        return content

    async def complete_text(
        self, *, model: str, system: str, user: str, max_tokens: int, effort: str = "low"
    ) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return (await self._complete(self._body(model, messages, max_tokens, effort))).strip()

    async def structured(
        self, *, model: str, system: str, user: list[dict[str, Any]] | str, schema: type[T], max_tokens: int
    ) -> T:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": _text(user)}]
        body = self._body(model, messages, max_tokens, "medium")
        if model in STRICT_SCHEMA_MODELS:
            strict = body | {
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "strict": True,
                        "schema": strict_json_schema(schema),
                    },
                }
            }
            try:
                return self._validate(schema, model, await self._complete(strict))
            except LLMError as e:
                if "api error 400" not in str(e):
                    raise
                log.warning("llm.strict_schema_rejected", model=model, error=str(e)[:300])
        # JSON mode: the model is told the schema and the reply is validated here.
        json_mode = body | {
            "messages": [
                {
                    "role": "system",
                    "content": system
                    + "\n\nReply with one JSON object only, matching this JSON schema:\n"
                    + json.dumps(schema.model_json_schema()),
                },
                messages[1],
            ],
            "response_format": {"type": "json_object"},
        }
        return self._validate(schema, model, await self._complete(json_mode))

    @staticmethod
    def _validate(schema: type[T], model: str, text: str) -> T:
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            log.warning("llm.schema_mismatch", model=model, schema=schema.__name__, error=str(e)[:300])
            raise LLMError(f"schema validation failed: {e.error_count()} errors") from e
