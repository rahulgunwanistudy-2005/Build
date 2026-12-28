"""Glue for one custom-LLM call from Agora: teacher turn in, (maybe) one student line out as OpenAI SSE."""

import time
from collections.abc import AsyncIterator
from typing import Any

import structlog

from classact.engine import sse
from classact.engine.director import decide, new_terms_in
from classact.engine.personas import PERSONAS, tts_params_for
from classact.engine.store import RehearsalStore
from classact.engine.student_lines import stable_system, turn_prompt
from classact.integrations.llm import LLMClient, LLMError
from classact.models.rehearsal import EngineEvent, RehearsalState, Turn, TurnMetrics

log = structlog.get_logger(__name__)

MODEL_NAME = "classact-director"


def extract_teacher_text(body: dict[str, Any]) -> tuple[str, int | None]:
    """Latest user message text from an OpenAI-style request, plus Agora's turn_id when present."""
    for msg in reversed(body.get("messages") or []):
        if msg.get("role") != "user":
            continue
        content = msg.get("content")
        turn_id = msg.get("turn_id")
        if isinstance(content, str):
            return content.strip(), turn_id
        if isinstance(content, list):
            text = " ".join(
                p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
            )
            return text.strip(), turn_id
    return "", None


class Classroom:
    def __init__(self, store: RehearsalStore, llm: LLMClient, model: str) -> None:
        self._store = store
        self._llm = llm
        self._model = model

    async def respond(self, state: RehearsalState, body: dict[str, Any]) -> AsyncIterator[str]:
        t0 = time.perf_counter()
        teacher_text, turn_id = extract_teacher_text(body)

        async with self._store.lock(state.rehearsal_id):
            state.turns.append(Turn(speaker="teacher", text=teacher_text, agora_turn_id=turn_id))
            decision = decide(state, teacher_text)
            for term in new_terms_in(teacher_text, state):
                state.terms_raised.append(term)

        decided_ms = (time.perf_counter() - t0) * 1000
        self._store.publish(EngineEvent(type="decision", rehearsal_id=state.rehearsal_id, decision=decision))
        log.info(
            "director.decision",
            rehearsal=state.rehearsal_id,
            speak=decision.speak,
            persona=decision.persona,
            trigger=decision.trigger,
            decided_ms=round(decided_ms, 2),
        )

        if not decision.speak or not decision.persona:
            metrics = TurnMetrics(agora_turn_id=turn_id, decided_ms=decided_ms)
            state.metrics.append(metrics)
            self._store.publish(EngineEvent(type="metrics", rehearsal_id=state.rehearsal_id, metrics=metrics))
            async for chunk in sse.empty_completion(MODEL_NAME):
                yield chunk
            return

        persona = PERSONAS[decision.persona]
        stream = sse.CompletionStream(MODEL_NAME)
        yield stream.metadata({"tts_params": {"params": tts_params_for(persona, state.tts_vendor)}})
        yield stream.role()

        first_token_ms: float | None = None
        parts: list[str] = []
        try:
            async for piece in self._llm.stream_text(
                model=self._model,
                system=stable_system(state),
                messages=[{"role": "user", "content": turn_prompt(state, decision)}],
                max_tokens=200,
                effort="low",
            ):
                if not piece:
                    continue
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - t0) * 1000
                parts.append(piece)
                yield stream.content(piece)
        except LLMError as e:
            log.error("director.llm_failed", rehearsal=state.rehearsal_id, error=str(e))
            self._store.publish(EngineEvent(type="error", rehearsal_id=state.rehearsal_id, message=str(e)))

        yield stream.stop()
        yield sse.DONE

        line = "".join(parts).strip()
        total_ms = (time.perf_counter() - t0) * 1000
        metrics = TurnMetrics(
            agora_turn_id=turn_id,
            decided_ms=decided_ms,
            first_token_ms=first_token_ms,
            total_ms=total_ms,
            model=self._model,
        )
        state.metrics.append(metrics)
        if line:
            state.turns.append(
                Turn(speaker=persona.id, text=line, agora_turn_id=turn_id, intent=decision.intent)
            )
            state.persona_turns[persona.id] = state.persona_turns.get(persona.id, 0) + 1
            self._store.publish(
                EngineEvent(type="utterance", rehearsal_id=state.rehearsal_id, persona=persona.id, text=line)
            )
        self._store.publish(EngineEvent(type="metrics", rehearsal_id=state.rehearsal_id, metrics=metrics))
