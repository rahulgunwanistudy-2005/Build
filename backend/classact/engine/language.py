"""Lightweight English vs Vietnamese word classification for code-switching metrics.

Vietnamese is written in Latin script with tone diacritics, so a word with Vietnamese-only
letters or tone marks is Vietnamese. Common unaccented Vietnamese function words are matched
from a small list. Everything else alphabetic counts as English.
"""

import re
import unicodedata

_VI_LETTERS = set("ăâđêôơưĂÂĐÊÔƠƯ")
_TONE_MARKS = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}
_VI_UNACCENTED = {
    "anh",
    "chi",
    "em",
    "thi",
    "ma",
    "nha",
    "nhe",
    "nhi",
    "roi",
    "vay",
    "con",
    "cac",
    "cho",
    "trong",
    "khong",
    "duoc",
    "la",
    "va",
    "co",
    "di",
    "oi",
    "ha",
    "u",
    "a",
    "o",
    "e",
}
_EN_SHORT_OK = {"a", "i", "o"}
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.UNICODE)

FILLERS_EN = {"um", "uh", "er", "erm", "ah", "hmm", "mm"}
FILLER_PHRASES_EN = ("you know", "i mean", "kind of", "sort of")
FILLERS_VI = {"ờ", "ừ", "ừm", "à", "ạ", "ơ"}


def is_vietnamese_word(word: str) -> bool:
    if any(ch in _VI_LETTERS for ch in word):
        return True
    decomposed = unicodedata.normalize("NFD", word)
    return any(ch in _TONE_MARKS for ch in decomposed)


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def language_counts(text: str) -> tuple[int, int]:
    """(english_words, vietnamese_words). Unaccented ambiguous words lean on their neighbours."""
    tokens = words(text)
    vi_flags = [is_vietnamese_word(t) for t in tokens]
    en = vi = 0
    for i, tok in enumerate(tokens):
        low = tok.lower()
        if vi_flags[i]:
            vi += 1
        elif low in _VI_UNACCENTED and low not in _EN_SHORT_OK:
            neighbours = vi_flags[max(0, i - 1) : i] + vi_flags[i + 1 : i + 2]
            if any(neighbours):
                vi += 1
            else:
                en += 1
        else:
            en += 1
    return en, vi


def english_ratio(text: str) -> float | None:
    en, vi = language_counts(text)
    total = en + vi
    return en / total if total else None


def count_fillers(text: str) -> int:
    lowered = text.lower()
    n = sum(1 for w in words(lowered) if w in FILLERS_EN or w in FILLERS_VI)
    n += sum(lowered.count(p) for p in FILLER_PHRASES_EN)
    return n


# A Vietnamese reading only wins when the vi-VN model is clearly more confident AND its transcript
# actually looks Vietnamese. The vi-VN model writes English speech as English words, so a
# confident but unaccented vi-VN transcript is evidence of English, not Vietnamese.
VI_CONFIDENCE_MARGIN = 0.05
VI_MIN_WORD_SHARE = 0.4


def classify_segment(
    en_text: str, en_confidence: float | None, vi_text: str, vi_confidence: float | None
) -> str | None:
    """'en', 'vi' or None (no speech) for one audio segment, from the same audio recognised
    by an en-US and a vi-VN model."""
    if not en_text.strip() and not vi_text.strip():
        return None
    if not vi_text.strip():
        return "en"
    en_words, vi_words = language_counts(vi_text)
    looks_vietnamese = vi_words / max(1, en_words + vi_words) >= VI_MIN_WORD_SHARE
    if not en_text.strip():
        return "vi" if looks_vietnamese else "en"
    more_confident = (vi_confidence or 0.0) > (en_confidence or 0.0) + VI_CONFIDENCE_MARGIN
    return "vi" if looks_vietnamese and more_confident else "en"


def classify_detected(text: str, detected: str | None) -> str | None:
    """'en', 'vi' or None for one segment from a recogniser that detects the language itself
    (Whisper). A transcript written mostly in Vietnamese counts as Vietnamese whatever the
    detected label, since Whisper labels a code-switched segment with one language."""
    if not text.strip():
        return None
    en_words, vi_words = language_counts(text)
    if vi_words / max(1, en_words + vi_words) >= VI_MIN_WORD_SHARE:
        return "vi"
    return detected if detected in ("en", "vi") else "en"
