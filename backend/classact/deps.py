"""Dependency container. Routes depend on these accessors so tests can swap any adapter."""

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request

from classact.config import Settings
from classact.engine.classroom import Classroom
from classact.engine.store import RehearsalStore
from classact.integrations.agora import AgoraConvoAI
from classact.integrations.llm import LLMClient
from classact.integrations.repository import Repository
from classact.integrations.speech import SpeechClient


@dataclass
class Container:
    settings: Settings
    llm: LLMClient
    agora: AgoraConvoAI
    speech: SpeechClient
    repo: Repository
    store: RehearsalStore
    classroom: Classroom
    # Builds a repository that reads as the signed-in user (anon key + their token, so Row Level
    # Security scopes every query). None when Supabase isn't configured.
    user_repo: Callable[[str], Repository] | None = None


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container
