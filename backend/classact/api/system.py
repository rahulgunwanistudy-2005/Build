import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel

from classact.api.limits import limiter
from classact.deps import Container, get_container

router = APIRouter(tags=["system"])

C = Annotated[Container, Depends(get_container)]
_CHANNEL = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


@router.get("/healthz")
async def healthz(container: C) -> dict[str, object]:
    s = container.settings
    return {
        "ok": True,
        "offline": s.offline_mode,
        "agora": bool(s.agora_app_id and s.agora_customer_id),
        "llm": {"provider": s.llm_provider, "configured": bool(s.llm_key)},
        "speech": {
            "provider": "azure" if s.use_azure_speech else "groq",
            "configured": container.speech.enabled,
        },
        "supabase": bool(s.supabase_url),
        "director_model": s.director_model,
    }


class TokenResponse(BaseModel):
    app_id: str
    channel: str
    uid: int
    token: str
    expires_in: int


@router.get("/v1/token", response_model=TokenResponse)
@limiter.limit("30/minute")
async def token(
    request: Request,
    container: C,
    channel: Annotated[str, Query()],
    uid: Annotated[int, Query(ge=1, le=2**31)],
) -> TokenResponse:
    """RTC + RTM token (AccessToken2) for a browser client."""
    if not _CHANNEL.match(channel):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid channel name")
    s = container.settings
    return TokenResponse(
        app_id=s.agora_app_id,
        channel=channel,
        uid=uid,
        token=container.agora.rtc_token(channel, uid),
        expires_in=s.agora_token_ttl_s,
    )
