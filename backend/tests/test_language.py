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


def test_segment_in_english_stays_english_even_if_vi_model_transcribes_it() -> None:
    from classact.engine.language import classify_segment

    # vi-VN writes English speech as English words: confident, but not Vietnamese-looking.
    assert classify_segment("Plants make food", 0.91, "plants make food", 0.95) == "en"


def test_segment_in_vietnamese_needs_confidence_and_vietnamese_text() -> None:
    from classact.engine.language import classify_segment

    assert classify_segment("yes I'm a fine", 0.42, "các em hiểu không", 0.88) == "vi"
    assert classify_segment("so the leaf", 0.86, "sô đờ líp", 0.84) == "en"
    assert classify_segment("", None, "các em ơi", 0.8) == "vi"
    assert classify_segment("", None, "", None) is None
