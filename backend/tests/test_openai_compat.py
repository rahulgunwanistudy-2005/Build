import json

import httpx
import pytest
import respx

from classact.integrations.llm import LLMError
from classact.integrations.offline import photosynthesis_pack
from classact.integrations.openai_compat import GROQ_BASE_URL, OpenAICompatLLM, strict_json_schema
from classact.models.lesson import LessonPack

URL = f"{GROQ_BASE_URL}/chat/completions"


def completion(content: str, finish: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}]})


def test_strict_schema_is_closed_and_inlined() -> None:
    schema = strict_json_schema(LessonPack)
    text = json.dumps(schema)
    assert "$ref" not in text and "$defs" not in text and '"default"' not in text

    def check(node: object) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for v in node.values():
                check(v)
        elif isinstance(node, list):
            for v in node:
                check(v)

    check(schema)


@respx.mock
async def test_stream_text_yields_deltas_and_flattens_blocks() -> None:
    sse = (
        'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"Why is "}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"it green?"}}]}\n\n'
        "data: [DONE]\n\n"
    )
    route = respx.post(URL).mock(return_value=httpx.Response(200, text=sse))
    async with httpx.AsyncClient() as http:
        llm = OpenAICompatLLM("k", http)
        parts = [
            p
            async for p in llm.stream_text(
                model="llama-3.3-70b-versatile",
                system=[
                    {"type": "text", "text": "rules"},
                    {"type": "text", "text": "lesson", "cache_control": {}},
                ],
                messages=[{"role": "user", "content": "say it"}],
                max_tokens=200,
            )
        ]
    assert "".join(parts) == "Why is it green?"
    body = json.loads(route.calls[0].request.content)
    assert body["stream"] is True and body["messages"][0] == {"role": "system", "content": "rules\n\nlesson"}
    assert "reasoning_effort" not in body


@respx.mock
async def test_structured_uses_strict_schema_on_gpt_oss() -> None:
    pack = photosynthesis_pack().model_dump_json()
    route = respx.post(URL).mock(return_value=completion(pack))
    async with httpx.AsyncClient() as http:
        result = await OpenAICompatLLM("k", http).structured(
            model="openai/gpt-oss-120b", system="s", user="u", schema=LessonPack, max_tokens=8000
        )
    assert result.terms[0].term == "chlorophyll"
    body = json.loads(route.calls[0].request.content)
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["reasoning_effort"] == "medium" and body["include_reasoning"] is False


@respx.mock
async def test_structured_falls_back_to_json_mode_when_strict_is_rejected() -> None:
    pack = photosynthesis_pack().model_dump_json()
    route = respx.post(URL).mock(
        side_effect=[
            httpx.Response(400, json={"error": {"message": "unsupported keyword"}}),
            completion(pack),
        ]
    )
    async with httpx.AsyncClient() as http:
        result = await OpenAICompatLLM("k", http).structured(
            model="openai/gpt-oss-120b", system="s", user="u", schema=LessonPack, max_tokens=8000
        )
    assert result.title == "Photosynthesis"
    second = json.loads(route.calls[1].request.content)
    assert second["response_format"] == {"type": "json_object"}
    assert "JSON schema" in second["messages"][0]["content"]


@respx.mock
async def test_json_mode_reply_that_breaks_the_schema_is_an_llm_error() -> None:
    respx.post(URL).mock(return_value=completion('{"title": 3}'))
    async with httpx.AsyncClient() as http:
        with pytest.raises(LLMError, match="schema validation failed"):
            await OpenAICompatLLM("k", http).structured(
                model="llama-3.3-70b-versatile", system="s", user="u", schema=LessonPack, max_tokens=500
            )


@respx.mock
async def test_rate_limit_and_missing_key_are_llm_errors() -> None:
    respx.post(URL).mock(return_value=httpx.Response(429, headers={"retry-after": "7"}))
    async with httpx.AsyncClient() as http:
        with pytest.raises(LLMError, match="rate limited"):
            await OpenAICompatLLM("k", http).complete_text(
                model="llama-3.3-70b-versatile", system="s", user="u", max_tokens=50
            )
        with pytest.raises(LLMError, match="GROQ_API_KEY"):
            await OpenAICompatLLM("", http).complete_text(
                model="llama-3.3-70b-versatile", system="s", user="u", max_tokens=50
            )
