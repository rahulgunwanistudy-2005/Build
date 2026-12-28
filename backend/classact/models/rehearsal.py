from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from classact.models.lesson import LessonPack, PersonaId

Speaker = Literal["teacher", "minh", "lan", "khoa"]
Intent = Literal["why", "clarify", "offtopic", "vietnamese", "answer", "ack", "follow_up"]
Trigger = Literal[
    "invited_questions",
    "named_student",
    "new_term",
    "silence_gap",
    "answered_student",
    "teacher_question",
    "vietnamese_detected",
    "none",
]


def utcnow() -> datetime:
    return datetime.now(UTC)


class Turn(BaseModel):
    speaker: Speaker
    text: str
    at: datetime = Field(default_factory=utcnow)
    agora_turn_id: int | None = None
    intent: Intent | None = None


class DirectorDecision(BaseModel):
    speak: bool
    persona: PersonaId | None = None
    intent: Intent | None = None
    trigger: Trigger = "none"
    reason: str
    target_term: str | None = None


class TurnMetrics(BaseModel):
    agora_turn_id: int | None = None
    decided_ms: float
    first_token_ms: float | None = None
    total_ms: float | None = None
    model: str | None = None


class EngineEvent(BaseModel):
    """Pushed to the browser over SSE for the engine panel and avatar lighting."""

    type: Literal["decision", "utterance", "metrics", "stage", "error"]
    rehearsal_id: str
    at: datetime = Field(default_factory=utcnow)
    decision: DirectorDecision | None = None
    persona: PersonaId | None = None
    text: str | None = None
    metrics: TurnMetrics | None = None
    stage_index: int | None = None
    message: str | None = None


class RehearsalCreate(BaseModel):
    lesson_id: str
    teacher_name: str = Field(default="Teacher", max_length=80)


class RehearsalStarted(BaseModel):
    rehearsal_id: str
    channel: str
    app_id: str
    teacher_uid: int
    agent_uid: int
    rtc_token: str
    agent_id: str | None
    voice_mode: str


class RehearsalState(BaseModel):
    rehearsal_id: str
    lesson_id: str
    pack: LessonPack
    channel: str
    teacher_uid: int
    agent_uid: int
    agent_id: str | None = None
    owner_id: str | None = None
    tts_vendor: str = "minimax"
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    stage_index: int = 0
    turns: list[Turn] = Field(default_factory=list)
    terms_raised: list[str] = Field(default_factory=list)
    persona_turns: dict[str, int] = Field(default_factory=lambda: {"minh": 0, "lan": 0, "khoa": 0})
    metrics: list[TurnMetrics] = Field(default_factory=list)
    lifeline_uses: int = 0

    def elapsed_s(self, now: datetime | None = None) -> float:
        return ((now or utcnow()) - self.started_at).total_seconds()

    def last_student_turn(self) -> Turn | None:
        for t in reversed(self.turns):
            if t.speaker != "teacher":
                return t
        return None
