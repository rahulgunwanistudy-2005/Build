"""Offline adapters: deterministic stand-ins for the LLM, Agora and Azure.

Used by the test suite, by the Playwright end-to-end run in CI, and when OFFLINE_MODE=1 for
working on the UI without any keys. They never touch the network."""

from collections.abc import AsyncIterator
from typing import Any, TypeVar

from pydantic import BaseModel

from classact.integrations.agora import AgentSpec, build_join_body
from classact.integrations.agora_token import build_rtc_rtm_token
from classact.integrations.speech import AssessedWord, Assessment, Phoneme, Recognition
from classact.models.lesson import LessonPack, LikelyQuestion, Misconception, Stage, Term

T = TypeVar("T", bound=BaseModel)

# Format-valid placeholder credentials so tokens can be minted offline. Not a real Agora project.
OFFLINE_APP_ID = "970CA35de60c44645bbae8a215061b33"
OFFLINE_CERT = "5CFd2fd1755d40ecb72977518be15d3b"


def photosynthesis_pack() -> LessonPack:
    return LessonPack(
        title="Photosynthesis",
        subject="Biology",
        grade="Grade 7",
        summary="Plants make glucose from light, water and carbon dioxide. Chlorophyll captures the light.",
        stages=[
            Stage(name="Warm-up", minutes=5, goal="Activate prior knowledge", phrases=["Let's start."]),
            Stage(name="Presentation", minutes=15, goal="Explain the equation", phrases=["Look at this."]),
        ],
        terms=[
            Term(
                term="chlorophyll",
                ipa="/ˈklɔːrəfɪl/",
                vietnamese="diệp lục",
                definition="The green pigment that absorbs light.",
                example="Chlorophyll is green.",
            ),
            Term(
                term="glucose",
                ipa="/ˈɡluːkoʊs/",
                vietnamese="glucôzơ",
                definition="A sugar plants make.",
                example="Plants store glucose.",
            ),
            Term(
                term="carbon dioxide",
                ipa="/ˌkɑːrbən daɪˈɑːksaɪd/",
                vietnamese="khí cacbonic",
                definition="A gas plants take in.",
                example="Leaves take in carbon dioxide.",
            ),
        ],
        likely_questions=[
            LikelyQuestion(
                persona="minh",
                stage="Presentation",
                question="Why are leaves green?",
                answer_hint="Chlorophyll reflects green light.",
            ),
        ],
        misconceptions=[Misconception(misconception="Plants eat soil", correction="They make food.")],
    )


class OfflineLLM:
    def __init__(self, line: str = "Teacher, why is chlorophyll green and not blue?") -> None:
        self.line = line
        self.calls: list[dict[str, Any]] = []

    async def stream_text(self, **kwargs: Any) -> AsyncIterator[str]:
        self.calls.append(kwargs)
        for word in self.line.split(" "):
            yield word + " "

    async def complete_text(self, **kwargs: Any) -> str:
        self.calls.append(kwargs)
        return "Chlorophyll is the green pigment in leaves."

    async def structured(self, *, schema: type[T], **kwargs: Any) -> T:
        self.calls.append(kwargs)
        if schema.__name__ == "LessonPack":
            return schema.model_validate(photosynthesis_pack().model_dump())
        return schema.model_validate({"relevance": 2, "reason": "answers it"})


class OfflineAgora:
    def __init__(self) -> None:
        self.started: list[dict[str, Any]] = []
        self.stopped: list[str] = []

    def rtc_token(self, channel: str, uid: int) -> str:
        return build_rtc_rtm_token(OFFLINE_APP_ID, OFFLINE_CERT, channel, uid, 600)

    async def start_agent(self, spec: AgentSpec) -> str:
        self.started.append(build_join_body(spec, "tok"))
        return "agent-123"

    async def stop_agent(self, agent_id: str) -> None:
        self.stopped.append(agent_id)


class OfflineSpeech:
    enabled = True
    detects_language = False
    synthesizes = True

    async def recognize(self, wav: bytes, language: str) -> Recognition:
        return Recognition(text="diệp lục nói thế nào", confidence=0.9)

    async def assess(self, wav: bytes, reference_text: str = "") -> Assessment:
        words = [
            AssessedWord(
                word="Plants", accuracy=95, error_type="None", offset_ms=0, duration_ms=400, phonemes=[]
            ),
            AssessedWord(
                word="chlorophyll",
                accuracy=58,
                error_type="Mispronunciation",
                offset_ms=500,
                duration_ms=700,
                phonemes=[Phoneme(phoneme="r", accuracy=30), Phoneme(phoneme="f", accuracy=90)],
            ),
        ]
        return Assessment(
            text="Plants chlorophyll",
            confidence=0.95,
            accuracy=76,
            fluency=80,
            prosody=70,
            words=words,
            duration_ms=1300,
        )

    async def synthesize(self, text: str, voice: str, rate: str = "-5%") -> bytes:
        return b"ID3fake-mp3"
