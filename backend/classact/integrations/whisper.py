"""Speech adapter on Groq's free Whisper endpoint (OpenAI-compatible transcription API).

Whisper gives a transcript, the spoken language and word timings, but no pronunciation scores.
So `assess` returns a transcript-kind Assessment: key terms are scored by how closely Whisper's
transcript matches them (engine/alignment.py), and there are no per-sound scores. There is no
server-side text-to-speech here: the lifeline phrase is spoken by the browser.
"""

import math
from typing import Any

import httpx
import structlog

from classact.integrations.openai_compat import GROQ_BASE_URL
from classact.integrations.speech import MAX_AUDIO_BYTES, AssessedWord, Assessment, Recognition, SpeechError

log = structlog.get_logger(__name__)

# Turbo for the many short lesson chunks; full large-v3 for the lifeline whisper, where Vietnamese
# accuracy matters most and there is one call per use.
CHUNK_MODEL = "whisper-large-v3-turbo"
LIFELINE_MODEL = "whisper-large-v3"

LANGUAGE_NAMES = {"english": "en", "en": "en", "vietnamese": "vi", "vi": "vi"}


def _confidence(segments: list[dict[str, Any]]) -> float | None:
    """Mean per-token probability, exp(avg_logprob), weighted by segment length."""
    total = weight = 0.0
    for s in segments:
        if "avg_logprob" not in s:
            continue
        span = max(float(s.get("end", 0)) - float(s.get("start", 0)), 0.01)
        total += math.exp(float(s["avg_logprob"])) * span
        weight += span
    return round(total / weight, 3) if weight else None


def _words(payload: dict[str, Any]) -> list[AssessedWord]:
    raw = payload.get("words")
    if not raw:
        # No word timings: spread each segment's words evenly over the segment.
        raw = []
        for s in payload.get("segments") or []:
            tokens = str(s.get("text", "")).split()
            start, end = float(s.get("start", 0)), float(s.get("end", 0))
            step = (end - start) / max(len(tokens), 1)
            raw += [
                {"word": t, "start": start + i * step, "end": start + (i + 1) * step}
                for i, t in enumerate(tokens)
            ]
    return [
        AssessedWord(
            word=str(w.get("word", "")).strip(),
            accuracy=0.0,
            error_type="None",
            offset_ms=int(float(w.get("start", 0)) * 1000),
            duration_ms=max(int((float(w.get("end", 0)) - float(w.get("start", 0))) * 1000), 0),
            phonemes=[],
        )
        for w in raw
        if str(w.get("word", "")).strip()
    ]


def parse_transcription(payload: dict[str, Any]) -> Assessment:
    segments = [s for s in payload.get("segments") or [] if float(s.get("no_speech_prob", 0)) < 0.8]
    text = " ".join(str(s.get("text", "")).strip() for s in segments).strip() if segments else ""
    if not segments and not payload.get("segments"):
        text = str(payload.get("text", "")).strip()
    return Assessment(
        text=text,
        confidence=_confidence(segments),
        accuracy=None,
        fluency=None,
        prosody=None,
        words=_words(payload) if text else [],
        duration_ms=int(float(payload.get("duration", 0)) * 1000),
        kind="transcript",
        language=LANGUAGE_NAMES.get(str(payload.get("language", "")).lower()),
    )


class WhisperSpeech:
    def __init__(self, api_key: str, http: httpx.AsyncClient, base_url: str = GROQ_BASE_URL) -> None:
        self._key = api_key
        self._http = http
        self._url = f"{base_url.rstrip('/')}/audio/transcriptions"

    @property
    def enabled(self) -> bool:
        return bool(self._key)

    @property
    def detects_language(self) -> bool:
        return True

    @property
    def synthesizes(self) -> bool:
        return False

    async def _transcribe(self, wav: bytes, model: str, language: str | None) -> dict[str, Any]:
        if not self._key:
            raise SpeechError("speech is not configured (set GROQ_API_KEY)")
        if len(wav) < 1000:
            raise SpeechError("audio too short")
        if len(wav) > MAX_AUDIO_BYTES:
            raise SpeechError("audio longer than 60 s")
        data: dict[str, Any] = {
            "model": model,
            "response_format": "verbose_json",
            "temperature": "0",
            "timestamp_granularities[]": ["word", "segment"],
        }
        if language:
            data["language"] = language
        try:
            r = await self._http.post(
                self._url,
                headers={"Authorization": f"Bearer {self._key}"},
                data=data,
                files={"file": ("chunk.wav", wav, "audio/wav")},
            )
        except httpx.HTTPError as e:
            raise SpeechError(f"transcription request failed: {e}") from e
        if r.status_code == 429:
            raise SpeechError(f"rate limited (retry after {r.headers.get('retry-after', '?')}s)")
        if r.status_code != 200:
            raise SpeechError(f"transcription failed: {r.status_code} {r.text[:200]}")
        payload: dict[str, Any] = r.json()
        return payload

    async def recognize(self, wav: bytes, language: str) -> Recognition:
        lang = language.split("-")[0].lower()
        result = parse_transcription(await self._transcribe(wav, LIFELINE_MODEL, lang))
        return Recognition(text=result.text, confidence=result.confidence, duration_ms=result.duration_ms)

    async def assess(self, wav: bytes, reference_text: str = "") -> Assessment:
        # No language hint: Whisper detects it, which is how English vs Vietnamese is measured.
        return parse_transcription(await self._transcribe(wav, CHUNK_MODEL, None))

    async def synthesize(self, text: str, voice: str, rate: str = "-5%") -> bytes:
        raise SpeechError("no server-side speech synthesis; the browser speaks the phrase")
