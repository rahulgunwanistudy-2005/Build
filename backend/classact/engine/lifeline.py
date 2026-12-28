"""Whisper lifeline: teacher whispers in Vietnamese, hears an English classroom phrase back privately."""

import base64
import time

import structlog
from pydantic import BaseModel

from classact.integrations.llm import LLMClient
from classact.integrations.speech import SpeechClient, SpeechError
from classact.models.lesson import LessonPack

log = structlog.get_logger(__name__)

LIFELINE_VOICE = "en-US-AvaMultilingualNeural"

SYSTEM = """A Vietnamese teacher is teaching a lesson in English and is stuck mid-sentence. She whispered in Vietnamese what she wants to say.
Reply with ONLY the English she should say next to the class: one natural classroom sentence, at most 16 words, simple enough for Grade 6-9 learners.
If she asked how to say a term, give the term inside a short sentence she can use. No quotes, no explanations, no Vietnamese."""


class LifelineResult(BaseModel):
    heard: str
    phrase: str
    audio_mp3_b64: str | None
    stt_ms: float
    llm_ms: float
    tts_ms: float
    total_ms: float


def _context(pack: LessonPack | None) -> str:
    if not pack:
        return ""
    terms = "; ".join(f"{t.vietnamese} = {t.term}" for t in pack.terms)
    return f"Lesson: {pack.title} ({pack.subject}). Glossary: {terms}\n"


async def run_lifeline(
    *,
    speech: SpeechClient,
    llm: LLMClient,
    model: str,
    pack: LessonPack | None,
    wav: bytes | None,
    text: str | None,
) -> LifelineResult:
    t0 = time.perf_counter()
    heard = (text or "").strip()
    if not heard and wav:
        heard = (await speech.recognize(wav, "vi-VN")).text.strip()
    t_stt = time.perf_counter()
    if not heard:
        raise SpeechError("could not hear the whisper; try again a little louder")

    phrase = await llm.complete_text(
        model=model,
        system=SYSTEM,
        user=f"{_context(pack)}She whispered: {heard}",
        max_tokens=120,
        effort="low",
    )
    phrase = phrase.strip().strip('"“”')
    t_llm = time.perf_counter()

    audio_b64: str | None = None
    if speech.synthesizes:
        try:
            audio_b64 = base64.b64encode(await speech.synthesize(phrase, LIFELINE_VOICE)).decode()
        except SpeechError as e:
            log.warning("lifeline.tts_failed", error=str(e))
    t_end = time.perf_counter()
    result = LifelineResult(
        heard=heard,
        phrase=phrase,
        audio_mp3_b64=audio_b64,
        stt_ms=(t_stt - t0) * 1000,
        llm_ms=(t_llm - t_stt) * 1000,
        tts_ms=(t_end - t_llm) * 1000,
        total_ms=(t_end - t0) * 1000,
    )
    log.info(
        "lifeline.done",
        stt_ms=round(result.stt_ms),
        llm_ms=round(result.llm_ms),
        tts_ms=round(result.tts_ms),
        total_ms=round(result.total_ms),
    )
    return result
