"""Assembles a Readiness Report from a finished rehearsal: audio assessments + transcript + LLM relevance judge."""

import asyncio
import json

import structlog
from pydantic import BaseModel, Field

from classact.engine.alignment import TermAttempt, aggregate
from classact.engine.language import english_ratio
from classact.engine.rubric import QuestionOutcome, ReadinessReport, TermSource, question_pairs, score
from classact.integrations.llm import LLMClient, LLMError
from classact.models.rehearsal import RehearsalState

log = structlog.get_logger(__name__)

JUDGE_SYSTEM = """You grade whether a teacher's spoken answer addresses a Grade 6-9 student's question in a lesson.
Return relevance 2 if it answers the question correctly and clearly, 1 if partly or vaguely, 0 if it ignores or misses it."""


class Judgement(BaseModel):
    relevance: int = Field(ge=0, le=2)
    reason: str


class AudioSummary(BaseModel):
    speaking_ms: int = 0
    long_pauses: int = 0
    english_ms: int = 0
    vietnamese_ms: int = 0
    attempts: list[TermAttempt] = Field(default_factory=list)
    term_source: TermSource = "pronunciation"


async def judge(llm: LLMClient, model: str, question: str, answer: str) -> int | None:
    user = json.dumps({"student_question": question, "teacher_answer": answer}, ensure_ascii=False)
    try:
        result = await llm.structured(
            model=model, system=JUDGE_SYSTEM, user=user, schema=Judgement, max_tokens=300
        )
    except LLMError as e:
        log.warning("judge.failed", error=str(e))
        return None
    return result.relevance


async def build_report(
    state: RehearsalState, audio: AudioSummary, llm: LLMClient, judge_model: str
) -> ReadinessReport:
    pairs = question_pairs(state.turns)
    relevances = await asyncio.gather(
        *(judge(llm, judge_model, q.text, a.text) if a else asyncio.sleep(0, result=None) for q, a in pairs)
    )
    outcomes = [
        QuestionOutcome(
            persona=q.speaker,
            question=q.text,
            answer=a.text if a else None,
            english_ratio=english_ratio(a.text) if a else None,
            relevance=rel,
        )
        for (q, a), rel in zip(pairs, relevances, strict=True)
    ]
    return score(
        pack=state.pack,
        turns=state.turns,
        term_scores=aggregate(audio.attempts),
        outcomes=outcomes,
        speaking_ms=audio.speaking_ms,
        long_pause_count=audio.long_pauses,
        audio_english_ratio=(
            audio.english_ms / (audio.english_ms + audio.vietnamese_ms)
            if audio.english_ms + audio.vietnamese_ms
            else None
        ),
        lifeline_uses=state.lifeline_uses,
        term_source=audio.term_source,
    )
