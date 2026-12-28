"""Find lesson terms inside assessed audio and aggregate per-term scores.

With a pronunciation assessment (Azure), a term's score is its words' pronunciation accuracy.
With a plain transcript (Whisper), a term's score is its clarity: how closely what the speech
recogniser heard matches the term (100 when it heard it exactly). A badly mispronounced term
usually comes back as a near-miss spelling, which still counts as an attempt with a lower score.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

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
    # Transcript scoring only: how the recogniser spelled the term when it didn't hear it exactly.
    heard: list[str] = []


@dataclass(frozen=True)
class _Target:
    term: str
    tokens: tuple[str, ...]


def _variants(token: str) -> set[str]:
    return {token, token + "s", token + "es"}


# A near miss must be this similar to count, and short terms must match exactly: otherwise
# everyday words ("light" vs "night") would be mistaken for attempts.
FUZZY_MIN_SIMILARITY = 0.72
FUZZY_MIN_LETTERS = 6


def clarity(heard: list[str], target: tuple[str, ...]) -> float:
    """0-100 similarity between heard tokens and a term's tokens, plural endings forgiven."""
    if len(heard) == len(target) and all(h in _variants(t) for h, t in zip(heard, target, strict=True)):
        return 100.0
    a, b = "".join(heard), "".join(target)
    for suffix in ("es", "s"):
        if a.endswith(suffix) and not b.endswith(suffix) and len(a) - len(suffix) >= len(b) - 1:
            a = a[: -len(suffix)]
            break
    if a == b:
        return 100.0
    # Compare by sound-alike spelling (ph/f, y/i, doubled letters), and keep 100 for exact hearing.
    return min(95.0, round(SequenceMatcher(None, _sound(a), _sound(b)).ratio() * 100, 1))


def _sound(word: str) -> str:
    for spelled, said in (("ph", "f"), ("ck", "k"), ("y", "i")):
        word = word.replace(spelled, said)
    return re.sub(r"(.)\1+", r"\1", word)


def _fuzzy_attempts(
    words: list[AssessedWord], targets: list[_Target], chunk_offset_ms: int
) -> list[TermAttempt]:
    norm = [_norm(w.word) for w in words]
    used: set[int] = set()
    attempts: list[TermAttempt] = []
    for target in targets:
        n = len(target.tokens)
        letters = sum(len(t) for t in target.tokens)
        candidates: list[tuple[float, int, int]] = []
        for size in {max(1, n - 1), n, n + 1}:
            for i in range(len(words) - size + 1):
                span = range(i, i + size)
                if any(j in used for j in span) or not all(norm[j] for j in span):
                    continue
                score = clarity(norm[i : i + size], target.tokens)
                exact = score == 100.0
                if exact or (letters >= FUZZY_MIN_LETTERS and score >= FUZZY_MIN_SIMILARITY * 100):
                    candidates.append((score, i, size))
        # Best matches first, each word used by at most one attempt.
        for score, i, size in sorted(candidates, key=lambda c: (-c[0], c[1])):
            span = range(i, i + size)
            if any(j in used for j in span):
                continue
            used.update(span)
            attempts.append(
                TermAttempt(
                    term=target.term,
                    accuracy=score,
                    at_ms=chunk_offset_ms + words[i].offset_ms,
                    words=[w.model_copy(update={"accuracy": score}) for w in words[i : i + size]],
                )
            )
    return attempts


def find_term_attempts(
    assessment: Assessment, terms: list[str], chunk_offset_ms: int = 0
) -> list[TermAttempt]:
    targets = [_Target(t, tuple(_norm(x) for x in t.split())) for t in terms if t.strip()]
    targets.sort(key=lambda t: -len(t.tokens))
    words = [w for w in assessment.words if w.error_type != "Insertion"]
    if assessment.kind == "transcript":
        fuzzy = _fuzzy_attempts(words, targets, chunk_offset_ms)
        return sorted(fuzzy, key=lambda a: a.at_ms)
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
        heard: list[str] = []
        for a in items:
            spelling = " ".join(w.word.strip(".,!?;:") for w in a.words)
            if a.accuracy < 100 and spelling.lower() not in (h.lower() for h in heard):
                heard.append(spelling)
        scores.append(
            TermScore(
                term=term,
                attempts=len(items),
                accuracy=sum(accs) / len(accs),
                best=max(accs),
                worst=min(accs),
                weak_phonemes=weak[:3],
                heard=heard[:2],
            )
        )
    return sorted(scores, key=lambda s: s.accuracy)


def long_pauses(assessment: Assessment, threshold_ms: int = 2000) -> int:
    count = 0
    for prev, cur in zip(assessment.words, assessment.words[1:], strict=False):
        if cur.offset_ms - (prev.offset_ms + prev.duration_ms) >= threshold_ms:
            count += 1
    return count
