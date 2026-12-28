"""ClassAct EMI Readiness Rubric.

This is ClassAct's own rubric, inspired by the goals of Vietnam's Decision 2371/QĐ-TTg.
It is NOT an official MoET standard: MoET has not yet defined "capable of teaching in English".

Version history
- 1.0 (2026-12-29): four weighted dimensions, three bands.

Dimensions (weights sum to 100)
1. Subject terms (35): mean per-term score (Azure pronunciation accuracy, or Whisper clarity)
   over lesson terms the teacher said,
   scaled by coverage (terms said / terms in pack, capped at 60% coverage = full credit).
2. Student questions (25): share of student questions answered in mostly-English (>= 70% English words)
   with an LLM-judged relevance of 1 (partial) or 2 (good); partial answers count half.
3. English use (20): share of the teacher's words that are English (code-switching lowers it).
4. Delivery (20): pace in the 100-150 wpm comfort band for learners, filler rate, and long (>2 s) pauses.

Bands: Ready >= 80, Nearly 60-79, Practise < 60.
"""

from typing import Literal

from pydantic import BaseModel

from classact.engine.alignment import TermScore
from classact.engine.language import count_fillers, language_counts
from classact.models.lesson import LessonPack
from classact.models.rehearsal import Turn

RUBRIC_VERSION = "classact-emi-rubric/1.0"
Band = Literal["Ready", "Nearly", "Practise"]
EnglishSource = Literal["audio", "transcript"]
# "pronunciation": Azure per-word scores. "clarity": how closely Whisper's transcript matched the term.
TermSource = Literal["pronunciation", "clarity"]

WEIGHTS = {"terms": 35.0, "questions": 25.0, "english": 20.0, "delivery": 20.0}
QUESTION_INTENTS = {"why", "clarify", "offtopic", "vietnamese", "follow_up"}
ENGLISH_ANSWER_THRESHOLD = 0.7
FULL_COVERAGE = 0.6


class QuestionOutcome(BaseModel):
    persona: str
    question: str
    answer: str | None
    english_ratio: float | None
    relevance: int | None  # 0 off, 1 partial, 2 good (LLM judge)

    @property
    def credit(self) -> float:
        if self.answer is None or self.english_ratio is None or self.english_ratio < ENGLISH_ANSWER_THRESHOLD:
            return 0.0
        return {2: 1.0, 1: 0.5}.get(self.relevance or 0, 0.0)


class DimensionScore(BaseModel):
    key: str
    label: str
    score: float  # 0-100 within the dimension
    weight: float
    detail: str
    neutral: bool = False  # scored at the midpoint because there was nothing to measure


class Drill(BaseModel):
    title: str
    body: str
    kind: Literal["pronunciation", "question", "english", "delivery"]


class ReadinessReport(BaseModel):
    rubric_version: str = RUBRIC_VERSION
    overall: float
    band: Band
    dimensions: list[DimensionScore]
    term_scores: list[TermScore]
    terms_clear: int
    terms_total: int
    questions_asked: int
    questions_answered_in_english: float
    english_ratio: float | None
    english_source: EnglishSource = "transcript"
    term_source: TermSource = "pronunciation"
    wpm: float | None
    fillers_per_100: float | None
    long_pauses: int
    lifeline_uses: int
    question_outcomes: list[QuestionOutcome]
    drills: list[Drill]


def band_for(score: float) -> Band:
    """Bands use the whole-number score people see, so a shown 80 is never 'Nearly'."""
    shown = round(score)
    if shown >= 80:
        return "Ready"
    if shown >= 60:
        return "Nearly"
    return "Practise"


def question_pairs(turns: list[Turn]) -> list[tuple[Turn, Turn | None]]:
    """Each student question with the teacher's next turn (the answer), if any."""
    pairs: list[tuple[Turn, Turn | None]] = []
    for i, t in enumerate(turns):
        if t.speaker == "teacher" or t.intent not in QUESTION_INTENTS:
            continue
        answer = next((x for x in turns[i + 1 :] if x.speaker == "teacher" and x.text.strip()), None)
        pairs.append((t, answer))
    return pairs


def _delivery_score(wpm: float | None, fillers_per_100: float | None, pauses: int, minutes: float) -> float:
    if wpm is None:
        pace = 70.0
    elif 100 <= wpm <= 150:
        pace = 100.0
    else:
        distance = 100 - wpm if wpm < 100 else wpm - 150
        pace = max(0.0, 100.0 - distance * 2)
    filler = 100.0 if fillers_per_100 is None else max(0.0, 100.0 - fillers_per_100 * 12)
    pause_rate = pauses / minutes if minutes > 0 else 0.0
    pause = max(0.0, 100.0 - pause_rate * 15)
    return round(0.4 * pace + 0.35 * filler + 0.25 * pause, 1)


def score(
    pack: LessonPack,
    turns: list[Turn],
    term_scores: list[TermScore],
    outcomes: list[QuestionOutcome],
    speaking_ms: int,
    long_pause_count: int,
    lifeline_uses: int,
    audio_english_ratio: float | None = None,
    term_source: TermSource = "pronunciation",
) -> ReadinessReport:
    """English use comes from the audio when it was assessed: each segment is recognised by an
    en-US and a vi-VN model and attributed to the more plausible language. The live transcript
    alone can't measure it, because the realtime ASR is English-only and never writes Vietnamese."""
    teacher_text = " ".join(t.text for t in turns if t.speaker == "teacher")
    en, vi = language_counts(teacher_text)
    total_words = en + vi
    english_source: EnglishSource = "audio" if audio_english_ratio is not None else "transcript"
    english_ratio = (
        audio_english_ratio
        if audio_english_ratio is not None
        else (en / total_words if total_words else None)
    )
    minutes = speaking_ms / 60_000
    wpm = total_words / minutes if minutes >= 0.25 else None
    fillers = count_fillers(teacher_text)
    fillers_per_100 = fillers / total_words * 100 if total_words else None

    terms_total = len(pack.terms)
    if term_scores:
        mean_acc = sum(s.accuracy for s in term_scores) / len(term_scores)
        coverage = min(1.0, (len(term_scores) / max(terms_total, 1)) / FULL_COVERAGE)
        terms_dim = mean_acc * coverage
    else:
        mean_acc, coverage, terms_dim = 0.0, 0.0, 0.0
    terms_clear = sum(1 for s in term_scores if s.accuracy >= 75)

    asked = len(outcomes)
    answered = sum(o.credit for o in outcomes)
    questions_dim = 100.0 * answered / asked if asked else 50.0
    english_dim = 100.0 * english_ratio if english_ratio is not None else 0.0
    delivery_dim = _delivery_score(wpm, fillers_per_100, long_pause_count, minutes)

    dims = [
        DimensionScore(
            key="terms",
            label="Subject terms",
            score=round(terms_dim, 1),
            weight=WEIGHTS["terms"],
            detail=f"{terms_clear} of {terms_total} terms clear. Average "
            f"{'clarity' if term_source == 'clarity' else 'accuracy'} {mean_acc:.0f}, "
            f"{coverage * 100:.0f}% of your terms attempted",
        ),
        DimensionScore(
            key="questions",
            label="Student questions",
            score=round(questions_dim, 1),
            neutral=not asked,
            weight=WEIGHTS["questions"],
            detail=f"{answered:g} of {asked} answered in English"
            if asked
            else "No student questions this time, so this counts as neutral",
        ),
        DimensionScore(
            key="english",
            label="English use",
            score=round(english_dim, 1),
            weight=WEIGHTS["english"],
            detail=(
                f"{(english_ratio or 0) * 100:.0f}% of your speaking time was in English"
                if english_source == "audio"
                else f"{(english_ratio or 0) * 100:.0f}% of transcribed words were English (no audio assessed)"
            ),
        ),
        DimensionScore(
            key="delivery",
            label="Delivery",
            score=delivery_dim,
            weight=WEIGHTS["delivery"],
            detail=(f"{wpm:.0f} words a minute" if wpm else "Pace not measured")
            + (f", {fillers_per_100:.1f} fillers per 100 words" if fillers_per_100 is not None else "")
            + f", {long_pause_count} long {'pause' if long_pause_count == 1 else 'pauses'}",
        ),
    ]
    overall = round(sum(d.score * d.weight for d in dims) / 100.0, 1)
    return ReadinessReport(
        overall=overall,
        band=band_for(overall),
        dimensions=dims,
        term_scores=term_scores,
        terms_clear=terms_clear,
        terms_total=terms_total,
        questions_asked=asked,
        questions_answered_in_english=answered,
        english_ratio=english_ratio,
        english_source=english_source,
        term_source=term_source,
        wpm=round(wpm, 1) if wpm else None,
        fillers_per_100=round(fillers_per_100, 2) if fillers_per_100 is not None else None,
        long_pauses=long_pause_count,
        lifeline_uses=lifeline_uses,
        question_outcomes=outcomes,
        drills=build_drills(pack, term_scores, outcomes, english_ratio, wpm, fillers_per_100),
    )


def build_drills(
    pack: LessonPack,
    term_scores: list[TermScore],
    outcomes: list[QuestionOutcome],
    english_ratio: float | None,
    wpm: float | None,
    fillers_per_100: float | None,
) -> list[Drill]:
    drills: list[Drill] = []
    ipa = {t.term.lower(): t.ipa for t in pack.terms}
    for s in term_scores:
        if s.accuracy < 80 and len(drills) < 2:
            if s.weak_phonemes:
                focus = "Your weakest sounds: " + ", ".join(f"/{p.phoneme}/" for p in s.weak_phonemes) + ". "
            elif s.heard:
                focus = f"It was heard as “{s.heard[0]}”, so stress each syllable clearly. "
            else:
                focus = "Focus on the stressed syllable. "
            drills.append(
                Drill(
                    kind="pronunciation",
                    title=f"Say “{s.term}” 5 times, slowly then at speed",
                    body=f"Target {ipa.get(s.term.lower(), '')}. {focus}"
                    f"Record it in a full sentence from tomorrow's lesson.",
                )
            )
    missed = next((o for o in outcomes if o.credit < 1.0), None)
    if missed:
        hint = next(
            (
                q.answer_hint
                for q in pack.likely_questions
                if q.question.lower()[:20] in missed.question.lower()
            ),
            None,
        )
        drills.append(
            Drill(
                kind="question",
                title="Rehearse your answer to this question out loud",
                body=f"“{missed.question}”"
                + (
                    f" Aim for: {hint}"
                    if hint
                    else " Answer in two short English sentences, then check understanding."
                ),
            )
        )
    if english_ratio is not None and english_ratio < 0.9 and len(drills) < 3:
        phrase = (
            pack.stages[0].phrases[0]
            if pack.stages and pack.stages[0].phrases
            else "Let's continue in English."
        )
        drills.append(
            Drill(
                kind="english",
                title="Replace your Vietnamese moments with a classroom phrase",
                body=f"When you feel stuck, use a ready phrase such as “{phrase}” instead of switching.",
            )
        )
    if len(drills) < 3 and wpm and wpm > 150:
        drills.append(
            Drill(
                kind="delivery",
                title="Slow down for learners",
                body=f"You spoke at {wpm:.0f} wpm. Aim for 110-140 and pause after each new term.",
            )
        )
    if len(drills) < 3 and fillers_per_100 and fillers_per_100 > 4:
        drills.append(
            Drill(
                kind="delivery",
                title="Swap fillers for a silent pause",
                body="Replace “um/uh” with a one-second pause; it sounds more confident.",
            )
        )
    for term in pack.terms:
        if len(drills) >= 3:
            break
        if any(term.term.lower() in d.title.lower() for d in drills):
            continue
        target = f"Target {term.ipa}. " if term.ipa else ""
        example = (
            f"For example: “{term.example}”"
            if term.example
            else "Use it in a sentence from tomorrow's lesson."
        )
        drills.append(
            Drill(kind="pronunciation", title=f"Warm up with “{term.term}”", body=f"{target}{example}")
        )
    return drills[:3]
