"""Builds the Claude prompt that voices one student line for a Director decision."""

from typing import Any

from classact.engine.personas import PERSONAS
from classact.models.rehearsal import DirectorDecision, RehearsalState

_INTENT_GUIDE = {
    "why": "Ask one curious WHY/HOW question that pushes the idea one step further.",
    "clarify": "Say politely that you are lost and ask for a simpler explanation of the specific word or step.",
    "offtopic": "Ask a cheeky off-topic question loosely linked to what the teacher just said.",
    "vietnamese": (
        "Start in English then slip into a short Vietnamese phrase (e.g. 'thầy ơi', 'khó quá', 'là sao'), "
        "as a real Grade 7 student does, testing whether the teacher keeps the class in English."
    ),
    "answer": "Answer the teacher's question the way a Grade 7 student would: short, maybe half-right.",
    "ack": "React briefly and naturally (one short sentence). If greeted, greet back as the whole class would.",
    "follow_up": "Ask one short follow-up question that builds on the teacher's answer.",
}

RULES = """You voice ONE student in a rehearsal class for a Vietnamese subject teacher practising teaching in English (EMI).
Output only the words the student says aloud. Rules:
- One or two short sentences, at most 25 words. Spoken English of a 12-13 year old Vietnamese student.
- No name prefix, no quotes, no stage directions, no emojis, no markdown.
- Stay tied to THIS lesson's content unless the instruction says off-topic.
- Never correct the teacher's English and never mention being an AI or a rehearsal."""


def stable_system(state: RehearsalState) -> list[dict[str, Any]]:
    pack = state.pack
    personas = "\n".join(f"- {p.name}: {p.trait}. {p.style}" for p in PERSONAS.values())
    terms = "\n".join(f"- {t.term} ({t.vietnamese}): {t.definition}" for t in pack.terms)
    questions = "\n".join(f"- [{q.persona}/{q.stage}] {q.question}" for q in pack.likely_questions)
    misconceptions = "\n".join(f"- {m.misconception}" for m in pack.misconceptions)
    lesson = (
        f"LESSON: {pack.title} ({pack.subject}, {pack.grade})\n{pack.summary}\n\n"
        f"STUDENTS:\n{personas}\n\nKEY TERMS:\n{terms}\n\n"
        f"QUESTIONS STUDENTS TEND TO ASK:\n{questions}\n\nCOMMON MISCONCEPTIONS:\n{misconceptions}"
    )
    return [
        {"type": "text", "text": RULES},
        {"type": "text", "text": lesson, "cache_control": {"type": "ephemeral"}},
    ]


def turn_prompt(state: RehearsalState, decision: DirectorDecision) -> str:
    assert decision.persona and decision.intent
    persona = PERSONAS[decision.persona]
    recent = state.turns[-8:]
    transcript = "\n".join(
        f"{'Teacher' if t.speaker == 'teacher' else PERSONAS[t.speaker].name}: {t.text}" for t in recent
    )
    stage = (
        state.pack.stages[min(state.stage_index, len(state.pack.stages) - 1)].name
        if state.pack.stages
        else ""
    )
    focus = f"\nFocus on the term: {decision.target_term}." if decision.target_term else ""
    return (
        f"Current stage: {stage}.\nRecent class transcript:\n{transcript}\n\n"
        f"You are {persona.name}. Why you speak now: {decision.reason}.\n"
        f"Instruction: {_INTENT_GUIDE[decision.intent]}{focus}\n"
        f"Say {persona.name}'s line now."
    )
