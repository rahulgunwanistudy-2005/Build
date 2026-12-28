"""Thin Anthropic adapter behind a protocol so engine code and tests never touch the SDK directly."""

from collections.abc import AsyncIterator
from typing import Any, Protocol, TypeVar

import anthropic
import structlog
from pydantic import BaseModel

log = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_FALLBACK_MODELS = ("claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5", "claude-sonnet-5-5")


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def stream_text(
        self,
        *,
        model: str,
        system: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        max_tokens: int,
        effort: str = "low",
    ) -> AsyncIterator[str]: ...

    async def complete_text(
        self, *, model: str, system: str, user: str, max_tokens: int, effort: str = "low"
    ) -> str: ...

    async def structured(
        self, *, model: str, system: str, user: list[dict[str, Any]] | str, schema: type[T], max_tokens: int
    ) -> T: ...


class AnthropicLLM:
    def __init__(self, api_key: str, timeout_s: float = 30.0) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key or None, timeout=timeout_s, max_retries=1)

    @staticmethod
    def _fallback_kwargs(model: str) -> dict[str, Any]:
        if model in _FALLBACK_MODELS:
            return {"betas": [_FALLBACK_BETA], "fallbacks": "default"}
        return {}

    async def stream_text(
        self,
        *,
        model: str,
        system: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        max_tokens: int,
        effort: str = "low",
    ) -> AsyncIterator[str]:
        try:
            async with self._client.beta.messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=system,  # type: ignore[arg-type]
                messages=messages,  # type: ignore[arg-type]
                output_config={"effort": effort},  # type: ignore[typeddict-item]
                **self._fallback_kwargs(model),
            ) as stream:
                async for text in stream.text_stream:
                    yield text
                final = await stream.get_final_message()
                if final.stop_reason == "refusal":
                    log.warning("llm.refusal", model=model)
        except anthropic.APIConnectionError as e:
            raise LLMError(f"connection error: {e}") from e
        except anthropic.RateLimitError as e:
            raise LLMError("rate limited") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"api error {e.status_code}: {e.message}") from e

    async def complete_text(
        self, *, model: str, system: str, user: str, max_tokens: int, effort: str = "low"
    ) -> str:
        parts: list[str] = []
        async for piece in self.stream_text(
            model=model,
            system=[{"type": "text", "text": system}],
            messages=[{"role": "user", "content": user}],
            max_tokens=max_tokens,
            effort=effort,
        ):
            parts.append(piece)
        return "".join(parts).strip()

    async def structured(
        self, *, model: str, system: str, user: list[dict[str, Any]] | str, schema: type[T], max_tokens: int
    ) -> T:
        try:
            response = await self._client.messages.parse(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],  # type: ignore[typeddict-item]
                output_format=schema,
                output_config={"effort": "medium"},  # type: ignore[typeddict-item]
            )
        except anthropic.APIConnectionError as e:
            raise LLMError(f"connection error: {e}") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"api error {e.status_code}: {e.message}") from e
        except ValueError as e:
            raise LLMError(f"schema validation failed: {e}") from e
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise LLMError(f"no usable structured output (stop_reason={response.stop_reason})")
        return response.parsed_output
