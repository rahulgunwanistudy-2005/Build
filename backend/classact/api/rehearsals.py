import asyncio
import json
import secrets
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from classact.api.auth import User, optional_user
from classact.api.limits import limiter
from classact.deps import Container, get_container
from classact.engine.alignment import find_term_attempts, long_pauses
from classact.engine.language import classify_detected, classify_segment
from classact.engine.lifeline import LifelineResult, run_lifeline
from classact.engine.personas import PERSONAS
from classact.engine.report import build_report
from classact.engine.rubric import ReadinessReport
from classact.integrations.agora import AgentSpec, AgoraError
from classact.integrations.speech import MAX_AUDIO_BYTES, Assessment, Recognition, SpeechError
from classact.models.rehearsal import EngineEvent, RehearsalCreate, RehearsalStarted, RehearsalState, utcnow

router = APIRouter(prefix="/v1/rehearsals", tags=["rehearsals"])
log = structlog.get_logger(__name__)

C = Annotated[Container, Depends(get_container)]
U = Annotated[User | None, Depends(optional_user)]

TEACHER_UID = 1001
AGENT_UID = 2001


def _state_or_404(container: Container, rehearsal_id: str) -> RehearsalState:
    state = container.store.get(rehearsal_id)
    if not state:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "rehearsal not found or already finished")
    return state


def tts_config(container: Container) -> tuple[str, dict[str, Any]]:
    s = container.settings
    default = PERSONAS["minh"]
    key = s.azure_speech_key.get_secret_value()
    if key:
        return "microsoft", {
            "vendor": "microsoft",
            "params": {
                "key": key,
                "region": s.azure_speech_region,
                "voice_name": default.azure_voice,
                "speed": 1.0,
                "volume": 80,
                "sample_rate": 24000,
            },
        }
    return "minimax", {
        "vendor": "minimax",
        "credential_mode": "managed",
        "params": {
            "url": "wss://api.minimax.io/ws/v1/t2a_v2",
            "model": "speech-2.6-turbo",
            "voice_setting": {"voice_id": default.minimax_voice},
        },
    }


@router.post("", response_model=RehearsalStarted)
@limiter.limit("6/minute")
async def start_rehearsal(request: Request, body: RehearsalCreate, container: C, user: U) -> RehearsalStarted:
    stored = await container.repo.get_pack(body.lesson_id)
    if not stored:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "lesson not found")
    rehearsal_id = uuid.uuid4().hex[:16]
    channel = f"classact-{rehearsal_id}-{secrets.token_hex(3)}"
    vendor, _ = tts_config(container)
    state = RehearsalState(
        rehearsal_id=rehearsal_id,
        lesson_id=stored.lesson_id,
        pack=stored.pack,
        channel=channel,
        teacher_uid=TEACHER_UID,
        agent_uid=AGENT_UID,
        tts_vendor=vendor,
        owner_id=user.id if user else None,
    )
    container.store.put(state)

    s = container.settings
    return RehearsalStarted(
        rehearsal_id=rehearsal_id,
        channel=channel,
        app_id=s.agora_app_id,
        teacher_uid=TEACHER_UID,
        agent_uid=AGENT_UID,
        rtc_token=container.agora.rtc_token(channel, TEACHER_UID),
        agent_id=None,
        voice_mode=f"{s.voice_mode}:{vendor}",
    )


class AgentStarted(BaseModel):
    agent_id: str


@router.post("/{rehearsal_id}/agent", response_model=AgentStarted)
@limiter.limit("6/minute")
async def start_agent(request: Request, rehearsal_id: str, container: C) -> AgentStarted:
    """Called by the browser after it has joined RTC and subscribed to RTM, so no agent event is missed."""
    state = _state_or_404(container, rehearsal_id)
    if state.agent_id:
        return AgentStarted(agent_id=state.agent_id)
    s = container.settings
    _, tts = tts_config(container)
    spec = AgentSpec(
        name=f"classact-{rehearsal_id}",
        channel=state.channel,
        agent_uid=state.agent_uid,
        teacher_uid=state.teacher_uid,
        llm_url=f"{s.public_api_base_url.rstrip('/')}/v1/llm/{rehearsal_id}/chat/completions",
        llm_api_key=s.llm_shared_secret.get_secret_value(),
        tts=tts,
        asr_keywords=[t.term for t in state.pack.terms] + [p.name for p in PERSONAS.values()],
    )
    try:
        state.agent_id = await container.agora.start_agent(spec)
    except AgoraError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"could not start the AI class: {e}") from e
    state.started_at = utcnow()
    return AgentStarted(agent_id=state.agent_id)


class StageUpdate(BaseModel):
    index: int = Field(ge=0, le=20)


@router.post("/{rehearsal_id}/stage")
async def set_stage(rehearsal_id: str, body: StageUpdate, container: C) -> dict[str, int]:
    state = _state_or_404(container, rehearsal_id)
    state.stage_index = min(body.index, max(len(state.pack.stages) - 1, 0))
    container.store.publish(
        EngineEvent(type="stage", rehearsal_id=rehearsal_id, stage_index=state.stage_index)
    )
    return {"stage_index": state.stage_index}


@router.get("/{rehearsal_id}/events")
async def events(rehearsal_id: str, request: Request, container: C) -> StreamingResponse:
    _state_or_404(container, rehearsal_id)
    queue = container.store.subscribe(rehearsal_id)

    async def gen() -> AsyncIterator[str]:
        try:
            yield ": connected\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"event: {event.type}\ndata: {event.model_dump_json()}\n\n"
        finally:
            container.store.unsubscribe(rehearsal_id, queue)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{rehearsal_id}/audio")
@limiter.limit("60/minute")
async def upload_audio(
    request: Request,
    rehearsal_id: str,
    container: C,
    file: UploadFile,
    offset_ms: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    state = _state_or_404(container, rehearsal_id)
    if not container.speech.enabled:
        return {"assessed": False, "reason": "speech assessment not configured"}
    wav = await file.read(MAX_AUDIO_BYTES + 1)
    speech = container.speech
    no_vi = Recognition(text="", confidence=None)
    if speech.detects_language:
        assess_result: Assessment | BaseException
        try:
            assess_result = await speech.assess(wav)
        except SpeechError as e:
            assess_result = e
        vi_result: Recognition | BaseException = no_vi
    else:
        assess_result, vi_result = await asyncio.gather(
            speech.assess(wav), speech.recognize(wav, "vi-VN"), return_exceptions=True
        )
    if isinstance(assess_result, BaseException):
        log.warning("audio.assess_failed", rehearsal=rehearsal_id, error=str(assess_result))
        return {"assessed": False, "reason": str(assess_result)}
    assessed = assess_result
    if isinstance(vi_result, BaseException):
        log.warning("audio.vi_recognize_failed", rehearsal=rehearsal_id, error=str(vi_result))
        vi_result = no_vi
    vi = vi_result
    attempts = find_term_attempts(assessed, [t.term for t in state.pack.terms], chunk_offset_ms=offset_ms)
    if speech.detects_language:
        language = classify_detected(assessed.text, assessed.language)
    else:
        language = classify_segment(assessed.text, assessed.confidence, vi.text, vi.confidence)
    spoken_ms = sum(w.duration_ms for w in assessed.words) or vi.duration_ms
    summary = container.store.audio[rehearsal_id]
    if assessed.kind == "transcript":
        summary.term_source = "clarity"
    summary.attempts.extend(attempts)
    summary.speaking_ms += sum(w.duration_ms for w in assessed.words)
    summary.long_pauses += long_pauses(assessed)
    if language == "en":
        summary.english_ms += spoken_ms
    elif language == "vi":
        summary.vietnamese_ms += spoken_ms
    return {
        "assessed": True,
        "words": len(assessed.words),
        "terms": [a.term for a in attempts],
        "language": language,
    }


@router.post("/{rehearsal_id}/lifeline", response_model=LifelineResult)
@limiter.limit("30/minute")
async def lifeline(
    request: Request,
    rehearsal_id: str,
    container: C,
    file: UploadFile | None = None,
    text: Annotated[str | None, Form(max_length=400)] = None,
) -> LifelineResult:
    state = _state_or_404(container, rehearsal_id)
    wav = await file.read(MAX_AUDIO_BYTES + 1) if file else None
    if not wav and not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "send audio or text")
    try:
        result = await run_lifeline(
            speech=container.speech,
            llm=container.llm,
            model=container.settings.fast_model,
            pack=state.pack,
            wav=wav,
            text=text,
        )
    except SpeechError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    state.lifeline_uses += 1
    return result


class FinishResponse(BaseModel):
    rehearsal_id: str
    report: ReadinessReport


@router.post("/{rehearsal_id}/finish", response_model=FinishResponse)
async def finish(rehearsal_id: str, container: C) -> FinishResponse:
    state = _state_or_404(container, rehearsal_id)
    if state.agent_id:
        try:
            await container.agora.stop_agent(state.agent_id)
        except AgoraError as e:
            log.warning("agora.stop_failed", rehearsal=rehearsal_id, error=str(e))
    state.ended_at = utcnow()
    report = await build_report(
        state, container.store.audio[rehearsal_id], container.llm, container.settings.fast_model
    )
    record = {
        "id": rehearsal_id,
        "lesson_id": state.lesson_id,
        "owner_id": state.owner_id,
        "started_at": state.started_at.isoformat(),
        "ended_at": state.ended_at.isoformat(),
        "turns": json.loads(json.dumps([t.model_dump(mode="json") for t in state.turns])),
        "metrics": [m.model_dump(mode="json") for m in state.metrics],
        "report": report.model_dump(mode="json"),
        "pack_title": state.pack.title,
        "subject": state.pack.subject,
    }
    await container.repo.save_rehearsal(record)
    container.store.drop(rehearsal_id)
    return FinishResponse(rehearsal_id=rehearsal_id, report=report)


@router.get("/{rehearsal_id}", response_model=FinishResponse)
async def get_rehearsal(rehearsal_id: str, container: C) -> FinishResponse:
    record = await container.repo.get_rehearsal(rehearsal_id)
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "rehearsal not found")
    return FinishResponse(rehearsal_id=rehearsal_id, report=ReadinessReport.model_validate(record["report"]))
