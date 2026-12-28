"""The custom LLM endpoint Agora's Conversational AI Engine calls on every teacher turn."""

import hmac
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from classact.deps import Container, get_container
from classact.engine import sse
from classact.engine.classroom import MODEL_NAME

router = APIRouter(prefix="/v1/llm", tags=["agora-custom-llm"])

C = Annotated[Container, Depends(get_container)]


def _check_secret(container: Container, authorization: str | None) -> None:
    expected = container.settings.llm_shared_secret.get_secret_value()
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(given, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad llm credentials")


@router.post("/{rehearsal_id}/chat/completions")
async def chat_completions(
    rehearsal_id: str,
    request: Request,
    container: C,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    _check_secret(container, authorization)
    try:
        body: dict[str, Any] = json.loads(await request.body())
    except json.JSONDecodeError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid JSON") from e
    if body.get("stream") is False:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "chat completions require streaming")

    state = container.store.get(rehearsal_id)
    stream = (
        container.classroom.respond(state, body) if state is not None else sse.empty_completion(MODEL_NAME)
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
