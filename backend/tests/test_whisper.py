from typing import Any

import httpx
import pytest
import respx

from classact.engine.alignment import aggregate, clarity, find_term_attempts
from classact.engine.language import classify_detected
from classact.integrations.openai_compat import GROQ_BASE_URL
from classact.integrations.speech import SpeechError
from classact.integrations.whisper import CHUNK_MODEL, LIFELINE_MODEL, WhisperSpeech, parse_transcription

URL = f"{GROQ_BASE_URL}/audio/transcriptions"
WAV = b"RIFF" + b"\0" * 4000


def payload(
    text: str, language: str = "english", words: list[tuple[str, float, float]] | None = None
) -> dict[str, Any]:
    words = words or []
    return {
        "text": text,
        "language": language,
        "duration": 3.2,
        "segments": [{"start": 0.0, "end": 3.0, "text": text, "avg_logprob": -0.1, "no_speech_prob": 0.01}],
        "words": [{"word": w, "start": s, "end": e} for w, s, e in words],
    }


def test_parse_transcription_reads_words_language_and_confidence() -> None:
    a = parse_transcription(
        payload(
            "Plants use chlorofil.", words=[("Plants", 0.0, 0.4), ("use", 0.5, 0.7), ("chlorofil.", 0.8, 1.6)]
        )
    )
    assert a.kind == "transcript" and a.language == "en"
    assert [w.word for w in a.words] == ["Plants", "use", "chlorofil."]
    assert a.words[2].offset_ms == 800 and a.words[2].duration_ms == 800
    assert a.confidence == pytest.approx(0.905, abs=0.001)
    assert a.duration_ms == 3200


def test_parse_transcription_without_word_timings_spreads_segment_words() -> None:
    raw = payload("light energy")
    raw.pop("words")
    a = parse_transcription(raw)
    assert [w.offset_ms for w in a.words] == [0, 1500]


def test_silence_gives_an_empty_transcript() -> None:
    raw = payload("Thank you.")
    raw["segments"][0]["no_speech_prob"] = 0.95
    assert parse_transcription(raw).text == "" and parse_transcription(raw).words == []


def test_clarity_scores_exact_plural_and_near_misses() -> None:
    assert clarity(["chlorophyll"], ("chlorophyll",)) == 100
    assert clarity(["stomata"], ("stomata",)) == 100
    assert clarity(["glucoses"], ("glucose",)) == 100
    assert 72 <= clarity(["chlorofil"], ("chlorophyll",)) < 100
    assert clarity(["night"], ("light",)) < 100
    assert clarity(["photosintesis"], ("photosynthesis",)) < 100
    assert clarity(["carbon", "dioxide"], ("carbon", "dioxide")) == 100
    assert clarity(["carbondioxide"], ("carbon", "dioxide")) == 100


def test_transcript_terms_are_scored_by_clarity_and_short_words_need_exact_match() -> None:
    a = parse_transcription(
        payload(
            "the night chlorofil makes carbon dioxide",
            words=[
                ("the", 0, 0.1),
                ("night", 0.2, 0.5),
                ("chlorofil", 0.6, 1.2),
                ("makes", 1.3, 1.5),
                ("carbon", 1.6, 1.9),
                ("dioxide", 2.0, 2.5),
            ],
        )
    )
    attempts = find_term_attempts(a, ["light", "chlorophyll", "carbon dioxide"], chunk_offset_ms=1000)
    by_term = {x.term: x for x in attempts}
    assert "light" not in by_term
    assert by_term["carbon dioxide"].accuracy == 100 and by_term["carbon dioxide"].at_ms == 2600
    assert 72 <= by_term["chlorophyll"].accuracy < 100
    scores = {s.term: s for s in aggregate(attempts)}
    assert scores["chlorophyll"].heard == ["chlorofil"] and scores["chlorophyll"].weak_phonemes == []
    assert scores["carbon dioxide"].heard == []


def test_classify_detected_trusts_vietnamese_words_over_the_label() -> None:
    assert classify_detected("", "en") is None
    assert classify_detected("Plants make food from light", "en") == "en"
    assert classify_detected("các em hiểu không", "en") == "vi"
    assert classify_detected("ok", "vi") == "vi"


@respx.mock
async def test_assess_detects_language_and_recognize_pins_vietnamese() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            httpx.Response(200, json=payload("hello class")),
            httpx.Response(200, json=payload("diệp lục", "vietnamese")),
        ]
    )
    async with httpx.AsyncClient() as http:
        speech = WhisperSpeech("k", http)
        assert speech.detects_language and not speech.synthesizes
        assessed = await speech.assess(WAV)
        heard = await speech.recognize(WAV, "vi-VN")
    assert assessed.language == "en" and heard.text == "diệp lục"
    first, second = (c.request.content for c in route.calls)
    assert CHUNK_MODEL.encode() in first and b'name="language"' not in first
    assert LIFELINE_MODEL.encode() in second and b'name="language"\r\n\r\nvi' in second


@respx.mock
async def test_errors_are_speech_errors() -> None:
    respx.post(URL).mock(return_value=httpx.Response(429, headers={"retry-after": "3"}))
    async with httpx.AsyncClient() as http:
        with pytest.raises(SpeechError, match="rate limited"):
            await WhisperSpeech("k", http).assess(WAV)
        with pytest.raises(SpeechError, match="GROQ_API_KEY"):
            await WhisperSpeech("", http).assess(WAV)
        with pytest.raises(SpeechError):
            await WhisperSpeech("k", http).synthesize("hi", "v")
