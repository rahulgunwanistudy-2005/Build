from pydantic import SecretStr

from classact.config import Settings
from classact.deps import Container
from classact.engine.classroom import Classroom
from classact.engine.store import RehearsalStore
from classact.integrations.offline import OFFLINE_APP_ID as APP_ID
from classact.integrations.offline import OFFLINE_CERT as CERT
from classact.integrations.offline import OfflineAgora as FakeAgora
from classact.integrations.offline import OfflineLLM as FakeLLM
from classact.integrations.offline import OfflineSpeech as FakeSpeech
from classact.integrations.repository import InMemoryRepository

SECRET = "test-llm-secret"

__all__ = ["APP_ID", "CERT", "SECRET", "FakeAgora", "FakeLLM", "FakeSpeech", "make_container"]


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
