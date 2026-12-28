from classact.engine.alignment import aggregate, find_term_attempts, long_pauses
from classact.integrations.speech import AssessedWord, Assessment, Phoneme


def w(word: str, acc: float, offset: int, dur: int = 300, err: str = "None") -> AssessedWord:
    return AssessedWord(
        word=word,
        accuracy=acc,
        error_type=err,
        offset_ms=offset,
        duration_ms=dur,
        phonemes=[Phoneme(phoneme="ɔ", accuracy=acc - 10), Phoneme(phoneme="l", accuracy=95)],
    )


def assessment(words: list[AssessedWord]) -> Assessment:
    return Assessment(
        text=" ".join(x.word for x in words),
        accuracy=80,
        fluency=80,
        prosody=80,
        words=words,
        duration_ms=10_000,
    )


def test_single_and_multi_word_terms() -> None:
    a = assessment(
        [
            w("Plants", 90, 0),
            w("take", 92, 400),
            w("in", 95, 700),
            w("carbon", 70, 900),
            w("dioxide", 60, 1300),
            w("and", 95, 1800),
            w("chlorophyll", 55, 2200),
        ]
    )
    attempts = find_term_attempts(a, ["chlorophyll", "carbon dioxide", "glucose"], chunk_offset_ms=5000)
    assert [x.term for x in attempts] == ["carbon dioxide", "chlorophyll"]
    assert attempts[0].accuracy == 65
    assert attempts[0].at_ms == 5900


def test_plural_and_punctuation_match() -> None:
    a = assessment([w("Leaves,", 88, 0)])
    assert find_term_attempts(a, ["leave"])[0].term == "leave"


def test_insertions_are_ignored() -> None:
    a = assessment([w("glucose", 40, 0, err="Insertion")])
    assert find_term_attempts(a, ["glucose"]) == []


def test_aggregate_orders_weakest_first() -> None:
    a = assessment([w("glucose", 90, 0), w("chlorophyll", 50, 500), w("chlorophyll", 70, 2000)])
    scores = aggregate(find_term_attempts(a, ["glucose", "chlorophyll"]))
    assert scores[0].term == "chlorophyll" and scores[0].attempts == 2 and scores[0].accuracy == 60
    assert scores[0].weak_phonemes[0].phoneme == "ɔ"


def test_long_pauses() -> None:
    a = assessment([w("so", 90, 0, dur=200), w("the", 90, 2500, dur=100), w("leaf", 90, 2700)])
    assert long_pauses(a) == 1
