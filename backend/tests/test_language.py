import pytest

from classact.engine.language import count_fillers, english_ratio, is_vietnamese_word, language_counts


@pytest.mark.parametrize("word", ["diệp", "lục", "được", "không", "Đúng", "hợp"])
def test_vietnamese_words(word: str) -> None:
    assert is_vietnamese_word(word)


@pytest.mark.parametrize("word", ["quang", "leaf", "chlorophyll"])
def test_unmarked_words_are_not_flagged(word: str) -> None:
    assert not is_vietnamese_word(word)


def test_pure_english_ratio() -> None:
    assert english_ratio("Plants use chlorophyll to capture light.") == 1.0


def test_code_switch_ratio() -> None:
    en, vi = language_counts("Chlorophyll, tức là diệp lục, is green")
    assert vi == 4 and en == 3


def test_unaccented_vietnamese_needs_neighbour() -> None:
    assert language_counts("con số")[1] == 2
    assert language_counts("a con artist")[1] == 0


def test_empty_is_none() -> None:
    assert english_ratio("123 ...") is None


def test_fillers() -> None:
    assert count_fillers("Um, so, uh, you know, ờ the leaf") == 4
