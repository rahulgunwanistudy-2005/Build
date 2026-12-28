"""OpenAI Chat Completions SSE framing, as Agora's Conversational AI Engine expects from a custom LLM."""

import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

DONE = "data: [DONE]\n\n"


def _frame(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


class CompletionStream:
    """Builds the chunks of one streamed chat completion."""

    def __init__(self, model: str) -> None:
        self.id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
        self.created = int(time.time())
        self.model = model

    def _chunk(self, delta: dict[str, Any], finish_reason: str | None = None) -> str:
        return _frame(
            {
                "id": self.id,
                "object": "chat.completion.chunk",
                "created": self.created,
                "model": self.model,
                "choices": [{"index": 0, "delta": delta, "logprobs": None, "finish_reason": finish_reason}],
            }
        )

    def metadata(self, metadata: dict[str, Any]) -> str:
        """Agora-specific first packet: controls interruptability and per-response TTS params."""
        return _frame(
            {"id": self.id, "object": "chat.completion.custom_metadata", "choices": [], "metadata": metadata}
        )

    def role(self) -> str:
        return self._chunk({"role": "assistant", "content": ""})

    def content(self, text: str) -> str:
        return self._chunk({"content": text})

    def stop(self) -> str:
        return self._chunk({}, finish_reason="stop")


async def stream_text(
    model: str, pieces: AsyncIterator[str], metadata: dict[str, Any] | None = None
) -> AsyncIterator[str]:
    s = CompletionStream(model)
    if metadata:
        yield s.metadata(metadata)
    yield s.role()
    async for piece in pieces:
        if piece:
            yield s.content(piece)
    yield s.stop()
    yield DONE


async def empty_completion(model: str) -> AsyncIterator[str]:
    """A valid completion with no content: the agent stays silent this turn."""
    s = CompletionStream(model)
    yield s.role()
    yield s.stop()
    yield DONE
