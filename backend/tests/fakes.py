from collections.abc import AsyncIterator
from typing import Any, TypeVar

from pydantic import BaseModel, SecretStr

from classact.config import Settings
from classact.deps import Container
from classact.engine.classroom import Classroom
from classact.engine.store import RehearsalStore
from classact.integrations.agora import AgentSpec, build_join_body
from classact.integrations.agora_token import build_rtc_rtm_token
from classact.integrations.repository import InMemoryRepository
from classact.integrations.speech import AssessedWord, Assessment, Phoneme, Recognition
from tests.fixtures import photosynthesis_pack

T = TypeVar("T", bound=BaseModel)

APP_ID = "970CA35de60c44645bbae8a215061b33"
CERT = "5CFd2fd1755d40ecb72977518be15d3b"
SECRET = "test-llm-secret"


class FakeLLM:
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


class FakeAgora:
    def __init__(self) -> None:
        self.started: list[dict[str, Any]] = []
        self.stopped: list[str] = []

    def rtc_token(self, channel: str, uid: int) -> str:
        return build_rtc_rtm_token(APP_ID, CERT, channel, uid, 600)

    async def start_agent(self, spec: AgentSpec) -> str:
        self.started.append(build_join_body(spec, "tok"))
        return "agent-123"

    async def stop_agent(self, agent_id: str) -> None:
        self.stopped.append(agent_id)


class FakeSpeech:
    enabled = True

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


def make_container() -> tuple[Container, FakeLLM, FakeAgora]:
    settings = Settings(
        _env_file=None,
        agora_app_id=APP_ID,
        agora_app_certificate=SecretStr(CERT),
        llm_shared_secret=SecretStr(SECRET),
        public_api_base_url="https://api.test",
        anthropic_api_key=SecretStr("x"),
    )
    llm, agora = FakeLLM(), FakeAgora()
    store = RehearsalStore()
    container = Container(
        settings=settings,
        llm=llm,
        agora=agora,
        speech=FakeSpeech(),
        repo=InMemoryRepository(),
        store=store,
        classroom=Classroom(store, llm, settings.director_model),
    )
    return container, llm, agora
