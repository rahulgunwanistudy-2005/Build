import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from classact.api import lessons, llm, rehearsals, school, system
from classact.api.limits import limiter
from classact.config import Settings, get_settings
from classact.deps import Container
from classact.engine.classroom import Classroom
from classact.engine.store import RehearsalStore
from classact.integrations.agora import AgoraClient
from classact.integrations.llm import AnthropicLLM, LLMClient
from classact.integrations.openai_compat import OpenAICompatLLM
from classact.integrations.repository import InMemoryRepository, Repository
from classact.integrations.speech import AzureSpeech, SpeechClient
from classact.integrations.whisper import WhisperSpeech


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
    )


def build_offline_container(settings: Settings) -> Container:
    from classact.integrations.offline import OfflineAgora, OfflineLLM, OfflineSpeech

    llm, store = OfflineLLM(), RehearsalStore()
    return Container(
        settings=settings,
        llm=llm,
        agora=OfflineAgora(),
        speech=OfflineSpeech(),
        repo=InMemoryRepository(),
        store=store,
        classroom=Classroom(store, llm, settings.director_model),
    )


def build_container(settings: Settings, http: httpx.AsyncClient, repo: Repository | None = None) -> Container:
    if settings.offline_mode:
        return build_offline_container(settings)
    speech: SpeechClient
    if settings.use_azure_speech:
        speech = AzureSpeech(settings.azure_speech_key.get_secret_value(), settings.azure_speech_region, http)
    else:
        speech = WhisperSpeech(settings.groq_api_key.get_secret_value(), http)
    llm_client: LLMClient
    if settings.llm_provider == "anthropic":
        llm_client = AnthropicLLM(settings.llm_key, timeout_s=settings.external_timeout_s)
    else:
        llm_client = OpenAICompatLLM(settings.llm_key, http)
    store = RehearsalStore()
    if repo is None:
        repo = InMemoryRepository()
        if settings.supabase_url and settings.supabase_service_role_key.get_secret_value():
            from classact.integrations.supabase import SupabaseRepository

            repo = SupabaseRepository(
                settings.supabase_url, settings.supabase_service_role_key.get_secret_value(), http
            )
    user_repo = None
    anon_key = settings.supabase_anon_key.get_secret_value()
    if settings.supabase_url and anon_key:
        from classact.integrations.supabase import SupabaseRepository

        url = settings.supabase_url

        def user_repo(token: str) -> Repository:
            return SupabaseRepository(url, anon_key, http, bearer=token)

    return Container(
        settings=settings,
        llm=llm_client,
        agora=AgoraClient(
            app_id=settings.agora_app_id,
            app_certificate=settings.agora_app_certificate.get_secret_value(),
            customer_id=settings.agora_customer_id,
            customer_secret=settings.agora_customer_secret.get_secret_value(),
            api_base=settings.agora_api_base,
            token_ttl_s=settings.agora_token_ttl_s,
            http=http,
        ),
        speech=speech,
        repo=repo,
        user_repo=user_repo,
        store=store,
        classroom=Classroom(store, llm_client, settings.director_model),
    )


def create_app(container: Container | None = None) -> FastAPI:
    settings = container.settings if container else get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            app.state.container = container
            yield
            return
        async with httpx.AsyncClient(timeout=httpx.Timeout(settings.external_timeout_s, connect=5.0)) as http:
            app.state.container = build_container(settings, http)
            yield

    app = FastAPI(title="ClassAct API", version="0.1.0", lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"https://classact[a-z0-9\-]*\.(vercel\.app|onrender\.com)",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (system, lessons, rehearsals, llm, school):
        app.include_router(module.router)
    return app


app = create_app()
