"""Live rehearsal state and the per-rehearsal event bus feeding the browser engine panel.

Live state is in-process (one backend instance serves a rehearsal end to end); finished
rehearsals are persisted through the repository in integrations/supabase.py.
"""

import asyncio
from collections import defaultdict

from classact.engine.report import AudioSummary
from classact.models.rehearsal import EngineEvent, RehearsalState

_MAX_QUEUE = 256


class RehearsalStore:
    def __init__(self) -> None:
        self._states: dict[str, RehearsalState] = {}
        self._subscribers: dict[str, set[asyncio.Queue[EngineEvent]]] = defaultdict(set)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.audio: dict[str, AudioSummary] = defaultdict(AudioSummary)

    def put(self, state: RehearsalState) -> None:
        self._states[state.rehearsal_id] = state

    def get(self, rehearsal_id: str) -> RehearsalState | None:
        return self._states.get(rehearsal_id)

    def lock(self, rehearsal_id: str) -> asyncio.Lock:
        return self._locks[rehearsal_id]

    def drop(self, rehearsal_id: str) -> None:
        self._states.pop(rehearsal_id, None)
        self._locks.pop(rehearsal_id, None)
        self.audio.pop(rehearsal_id, None)

    def subscribe(self, rehearsal_id: str) -> asyncio.Queue[EngineEvent]:
        q: asyncio.Queue[EngineEvent] = asyncio.Queue(maxsize=_MAX_QUEUE)
        self._subscribers[rehearsal_id].add(q)
        return q

    def unsubscribe(self, rehearsal_id: str, q: asyncio.Queue[EngineEvent]) -> None:
        self._subscribers[rehearsal_id].discard(q)

    def publish(self, event: EngineEvent) -> None:
        for q in list(self._subscribers.get(event.rehearsal_id, ())):
            if q.full():
                q.get_nowait()
            q.put_nowait(event)
