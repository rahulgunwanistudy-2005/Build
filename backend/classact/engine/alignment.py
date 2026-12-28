"""Find lesson terms inside pronunciation-assessed audio and aggregate per-term scores."""

import re
from dataclasses import dataclass

from pydantic import BaseModel

from classact.integrations.speech import AssessedWord, Assessment, Phoneme


def _norm(word: str) -> str:
    return re.sub(r"[^a-z']", "", word.lower())


class TermAttempt(BaseModel):
    term: str
    accuracy: float
    at_ms: int
    words: list[AssessedWord]

    @property
    def weakest_phonemes(self) -> list[Phoneme]:
        phonemes = [p for w in self.words for p in w.phonemes]
        return sorted(phonemes, key=lambda p: p.accuracy)[:3]


class TermScore(BaseModel):
    term: str
    attempts: int
    accuracy: float
    best: float
    worst: float
    weak_phonemes: list[Phoneme]


@dataclass(frozen=True)
class _Target:
    term: str
    tokens: tuple[str, ...]


def _variants(token: str) -> set[str]:
    return {token, token + "s", token + "es"}


def find_term_attempts(
    assessment: Assessment, terms: list[str], chunk_offset_ms: int = 0
) -> list[TermAttempt]:
    targets = [_Target(t, tuple(_norm(x) for x in t.split())) for t in terms if t.strip()]
    targets.sort(key=lambda t: -len(t.tokens))
    words = [w for w in assessment.words if w.error_type != "Insertion"]
    norm = [_norm(w.word) for w in words]
    used: set[int] = set()
    attempts: list[TermAttempt] = []
    for target in targets:
        n = len(target.tokens)
        for i in range(len(words) - n + 1):
            if any(j in used for j in range(i, i + n)):
                continue
            if all(norm[i + k] in _variants(target.tokens[k]) for k in range(n)):
                span = words[i : i + n]
                attempts.append(
                    TermAttempt(
                        term=target.term,
                        accuracy=sum(w.accuracy for w in span) / n,
                        at_ms=chunk_offset_ms + span[0].offset_ms,
                        words=span,
                    )
                )
                used.update(range(i, i + n))
    attempts.sort(key=lambda a: a.at_ms)
    return attempts


def aggregate(attempts: list[TermAttempt]) -> list[TermScore]:
    by_term: dict[str, list[TermAttempt]] = {}
    for a in attempts:
        by_term.setdefault(a.term, []).append(a)
    scores = []
    for term, items in by_term.items():
        accs = [a.accuracy for a in items]
        phonemes = sorted((p for a in items for p in a.weakest_phonemes), key=lambda p: p.accuracy)
        seen: set[str] = set()
        weak: list[Phoneme] = []
        for p in phonemes:
            if p.phoneme not in seen and p.accuracy < 80:
                weak.append(p)
                seen.add(p.phoneme)
        scores.append(
            TermScore(
                term=term,
                attempts=len(items),
                accuracy=sum(accs) / len(accs),
                best=max(accs),
                worst=min(accs),
                weak_phonemes=weak[:3],
            )
        )
    return sorted(scores, key=lambda s: s.accuracy)


def long_pauses(assessment: Assessment, threshold_ms: int = 2000) -> int:
    count = 0
    for prev, cur in zip(assessment.words, assessment.words[1:], strict=False):
        if cur.offset_ms - (prev.offset_ms + prev.duration_ms) >= threshold_ms:
            count += 1
    return count
