"""Agora Conversational AI Engine REST adapter (v2 Engine: /join, /leave, /query)."""

import base64
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import structlog

from classact.integrations.agora_token import build_rtc_rtm_token

log = structlog.get_logger(__name__)


class AgoraError(RuntimeError):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class AgentSpec:
    name: str
    channel: str
    agent_uid: int
    teacher_uid: int
    llm_url: str
    llm_api_key: str
    tts: dict[str, Any]
    asr_keywords: list[str]
    idle_timeout_s: int = 120


def build_join_body(spec: AgentSpec, token: str) -> dict[str, Any]:
    """The /join request. enable_rtm + data_channel=rtm are required for transcripts and agent state."""
    return {
        "name": spec.name,
        "properties": {
            "channel": spec.channel,
            "token": token,
            "agent_rtc_uid": str(spec.agent_uid),
            "remote_rtc_uids": [str(spec.teacher_uid)],
            "enable_string_uid": False,
            "idle_timeout": spec.idle_timeout_s,
            "advanced_features": {"enable_rtm": True},
            "parameters": {
                "data_channel": "rtm",
                "enable_metrics": True,
                "enable_error_message": True,
            },
            "asr": {
                "vendor": "ares",
                "language": "en-US",
                "keywords": spec.asr_keywords[:128],
            },
            "turn_detection": {
                "mode": "default",
                "config": {
                    "start_of_speech": {
                        "mode": "vad",
                        "vad_config": {"interrupt_duration_ms": 200, "prefix_padding_ms": 600},
                    },
                    "end_of_speech": {
                        "mode": "semantic",
                        "semantic_config": {
                            "silence_duration_ms": 400,
                            "max_wait_ms": 2500,
                            "pause_state_enabled": True,
                        },
                    },
                },
            },
            "llm": {
                "vendor": "custom",
                "style": "openai",
                "url": spec.llm_url,
                "api_key": spec.llm_api_key,
                "system_messages": [{"role": "system", "content": "ClassAct classroom director"}],
                "max_history": 16,
                "params": {"model": "classact-director"},
            },
            "tts": spec.tts,
        },
    }


class AgoraConvoAI(Protocol):
    def rtc_token(self, channel: str, uid: int) -> str: ...

    async def start_agent(self, spec: AgentSpec) -> str: ...

    async def stop_agent(self, agent_id: str) -> None: ...


class AgoraClient:
    def __init__(
        self,
        app_id: str,
        app_certificate: str,
        customer_id: str,
        customer_secret: str,
        api_base: str,
        token_ttl_s: int,
        http: httpx.AsyncClient,
    ) -> None:
        self._app_id = app_id
        self._cert = app_certificate
        self._ttl = token_ttl_s
        self._base = f"{api_base.rstrip('/')}/projects/{app_id}"
        creds = base64.b64encode(f"{customer_id}:{customer_secret}".encode()).decode()
        self._headers = {"Authorization": f"Basic {creds}", "Content-Type": "application/json"}
        self._http = http

    def rtc_token(self, channel: str, uid: int) -> str:
        return build_rtc_rtm_token(self._app_id, self._cert, channel, uid, self._ttl)

    async def start_agent(self, spec: AgentSpec) -> str:
        body = build_join_body(spec, self.rtc_token(spec.channel, spec.agent_uid))
        try:
            r = await self._http.post(f"{self._base}/join", json=body, headers=self._headers)
        except httpx.HTTPError as e:
            raise AgoraError(f"join request failed: {e}") from e
        if r.status_code != 200:
            log.error("agora.join_failed", status=r.status_code, body=r.text[:500])
            raise AgoraError(f"join failed: {r.status_code} {r.text[:300]}", r.status_code)
        agent_id = r.json().get("agent_id")
        if not agent_id:
            raise AgoraError("join returned no agent_id")
        log.info("agora.agent_started", agent_id=agent_id, channel=spec.channel)
        return str(agent_id)

    async def stop_agent(self, agent_id: str) -> None:
        try:
            r = await self._http.post(f"{self._base}/agents/{agent_id}/leave", headers=self._headers)
        except httpx.HTTPError as e:
            raise AgoraError(f"leave request failed: {e}") from e
        if r.status_code not in (200, 404):
            raise AgoraError(f"leave failed: {r.status_code} {r.text[:300]}", r.status_code)
        log.info("agora.agent_stopped", agent_id=agent_id, status=r.status_code)
