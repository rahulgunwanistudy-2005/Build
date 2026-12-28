"""Azure AI Speech REST adapter: short-audio STT, pronunciation assessment and neural TTS.

Audio in is 16 kHz mono 16-bit PCM WAV (the browser encodes it), max 60 s per request.
"""

import base64
import json
from typing import Any, Literal, Protocol
from xml.sax.saxutils import escape

import httpx
import structlog
from pydantic import BaseModel

log = structlog.get_logger(__name__)

WAV_CONTENT_TYPE = "audio/wav; codecs=audio/pcm; samplerate=16000"
MAX_AUDIO_BYTES = 16000 * 2 * 60 + 44


class SpeechError(RuntimeError):
    pass


class Phoneme(BaseModel):
    phoneme: str
    accuracy: float


class AssessedWord(BaseModel):
    word: str
    accuracy: float
    error_type: str
    offset_ms: int
    duration_ms: int
    phonemes: list[Phoneme]


class Assessment(BaseModel):
    text: str
    confidence: float | None = None
    accuracy: float | None
    fluency: float | None
    prosody: float | None
    words: list[AssessedWord]
    duration_ms: int
    # "pronunciation": per-word and per-sound scores (Azure). "transcript": words and timings only
    # (Whisper), so terms are scored by how closely the transcript matches them.
    kind: Literal["pronunciation", "transcript"] = "pronunciation"
    # Spoken language ("en" or "vi") when the engine detects it.
    language: str | None = None


class Recognition(BaseModel):
    text: str
    confidence: float | None
    duration_ms: int = 0


class SpeechClient(Protocol):
    @property
    def enabled(self) -> bool: ...

    @property
    def detects_language(self) -> bool:
        """True when assess() reports the spoken language, so no separate vi-VN pass is needed."""
        ...

    @property
    def synthesizes(self) -> bool:
        """True when synthesize() returns audio; otherwise the browser speaks the lifeline."""
        ...

    async def recognize(self, wav: bytes, language: str) -> Recognition: ...

    async def assess(self, wav: bytes, reference_text: str = "") -> Assessment: ...

    async def synthesize(self, text: str, voice: str, rate: str = "-5%") -> bytes: ...


_TICKS_PER_MS = 10_000


def parse_assessment(payload: dict[str, Any]) -> Assessment:
    if payload.get("RecognitionStatus") != "Success" or not payload.get("NBest"):
        return Assessment(
            text="",
            confidence=None,
            accuracy=None,
            fluency=None,
            prosody=None,
            words=[],
            duration_ms=int(payload.get("Duration", 0)) // _TICKS_PER_MS,
        )
    best = payload["NBest"][0]
    pa = best.get("PronunciationAssessment", {})
    words: list[AssessedWord] = []
    for w in best.get("Words", []):
        wpa = w.get("PronunciationAssessment", {})
        words.append(
            AssessedWord(
                word=w.get("Word", ""),
                accuracy=float(wpa.get("AccuracyScore", 0.0)),
                error_type=str(wpa.get("ErrorType", "None")),
                offset_ms=int(w.get("Offset", 0)) // _TICKS_PER_MS,
                duration_ms=int(w.get("Duration", 0)) // _TICKS_PER_MS,
                phonemes=[
                    Phoneme(
                        phoneme=p.get("Phoneme", ""),
                        accuracy=float(p.get("PronunciationAssessment", {}).get("AccuracyScore", 0.0)),
                    )
                    for p in w.get("Phonemes", [])
                ],
            )
        )
    return Assessment(
        text=best.get("Display") or payload.get("DisplayText", ""),
        confidence=best.get("Confidence"),
        accuracy=pa.get("AccuracyScore"),
        fluency=pa.get("FluencyScore"),
        prosody=pa.get("ProsodyScore"),
        words=words,
        duration_ms=int(payload.get("Duration", 0)) // _TICKS_PER_MS,
    )


class AzureSpeech:
    def __init__(self, key: str, region: str, http: httpx.AsyncClient) -> None:
        self._key = key
        self._region = region
        self._http = http

    @property
    def enabled(self) -> bool:
        return bool(self._key)

    @property
    def detects_language(self) -> bool:
        return False

    @property
    def synthesizes(self) -> bool:
        return bool(self._key)

    def _stt_url(self) -> str:
        return (
            f"https://{self._region}.stt.speech.microsoft.com/speech/recognition/conversation/"
            "cognitiveservices/v1"
        )

    def _check(self, wav: bytes) -> None:
        if not self._key:
            raise SpeechError("Azure Speech is not configured")
        if len(wav) < 1000:
            raise SpeechError("audio too short")
        if len(wav) > MAX_AUDIO_BYTES:
            raise SpeechError("audio longer than 60 s")

    async def _post_stt(self, wav: bytes, params: dict[str, str], extra: dict[str, str]) -> dict[str, Any]:
        headers = {
            "Ocp-Apim-Subscription-Key": self._key,
            "Content-Type": WAV_CONTENT_TYPE,
            "Accept": "application/json",
            **extra,
        }
        try:
            r = await self._http.post(self._stt_url(), params=params, headers=headers, content=wav)
        except httpx.HTTPError as e:
            raise SpeechError(f"stt request failed: {e}") from e
        if r.status_code != 200:
            raise SpeechError(f"stt failed: {r.status_code} {r.text[:200]}")
        data: dict[str, Any] = r.json()
        return data

    async def recognize(self, wav: bytes, language: str) -> Recognition:
        self._check(wav)
        data = await self._post_stt(wav, {"language": language, "format": "detailed"}, {})
        if data.get("RecognitionStatus") != "Success":
            return Recognition(text="", confidence=None)
        best = (data.get("NBest") or [{}])[0]
        return Recognition(
            text=data.get("DisplayText", ""),
            confidence=best.get("Confidence"),
            duration_ms=int(data.get("Duration", 0)) // _TICKS_PER_MS,
        )

    async def assess(self, wav: bytes, reference_text: str = "") -> Assessment:
        self._check(wav)
        config = {
            "ReferenceText": reference_text,
            "GradingSystem": "HundredMark",
            "Granularity": "Phoneme",
            "Dimension": "Comprehensive",
            "PhonemeAlphabet": "IPA",
            "EnableMiscue": bool(reference_text),
            "EnableProsodyAssessment": True,
        }
        header = base64.b64encode(json.dumps(config).encode()).decode()
        data = await self._post_stt(
            wav, {"language": "en-US", "format": "detailed"}, {"Pronunciation-Assessment": header}
        )
        return parse_assessment(data)

    async def synthesize(self, text: str, voice: str, rate: str = "-5%") -> bytes:
        if not self._key:
            raise SpeechError("Azure Speech is not configured")
        lang = "-".join(voice.split("-")[:2])
        ssml = (
            f"<speak version='1.0' xml:lang='{lang}'><voice name='{voice}'>"
            f"<prosody rate='{rate}'>{escape(text)}</prosody></voice></speak>"
        )
        headers = {
            "Ocp-Apim-Subscription-Key": self._key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
            "User-Agent": "classact",
        }
        url = f"https://{self._region}.tts.speech.microsoft.com/cognitiveservices/v1"
        try:
            r = await self._http.post(url, headers=headers, content=ssml.encode())
        except httpx.HTTPError as e:
            raise SpeechError(f"tts request failed: {e}") from e
        if r.status_code != 200:
            raise SpeechError(f"tts failed: {r.status_code} {r.text[:200]}")
        return r.content
