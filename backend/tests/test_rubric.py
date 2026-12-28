from classact.engine.alignment import TermScore
from classact.engine.rubric import QuestionOutcome, band_for, question_pairs, score
from classact.integrations.offline import photosynthesis_pack
from classact.integrations.speech import Phoneme
from classact.models.rehearsal import Turn


def ts(term: str, acc: float) -> TermScore:
    return TermScore(
        term=term,
        attempts=1,
        accuracy=acc,
        best=acc,
        worst=acc,
        weak_phonemes=[Phoneme(phoneme="r", accuracy=40)] if acc < 80 else [],
    )


def test_bands() -> None:
    assert band_for(80) == "Ready" and band_for(79.4) == "Nearly" and band_for(59) == "Practise"


def test_question_pairs_link_answers() -> None:
    turns = [
        Turn(speaker="teacher", text="Plants make food."),
        Turn(speaker="lan", text="Sorry, what is glucose?", intent="clarify"),
        Turn(speaker="teacher", text="Glucose is a kind of sugar."),
        Turn(speaker="khoa", text="Can we eat it?", intent="offtopic"),
    ]
    pairs = question_pairs(turns)
    assert len(pairs) == 2
    assert pairs[0][1] is not None and pairs[0][1].text.startswith("Glucose")
    assert pairs[1][1] is None


def test_vietnamese_answer_gets_no_credit() -> None:
    o = QuestionOutcome(
        persona="lan", question="?", answer="diệp lục là màu xanh", english_ratio=0.0, relevance=2
    )
    assert o.credit == 0


def test_strong_rehearsal_is_ready() -> None:
    pack = photosynthesis_pack()
    turns = [Turn(speaker="teacher", text=" ".join(["Plants use chlorophyll to make glucose"] * 20))]
    outcomes = [
        QuestionOutcome(
            persona="minh", question="Why green?", answer="Because", english_ratio=1.0, relevance=2
        )
    ]
    report = score(
        pack,
        turns,
        [ts("chlorophyll", 92), ts("glucose", 95)],
        outcomes,
        speaking_ms=60_000,
        long_pause_count=0,
        lifeline_uses=0,
    )
    assert report.band == "Ready", report.dimensions
    assert report.terms_clear == 2 and report.wpm == 120.0
    assert len(report.drills) == 3


def test_weak_rehearsal_gets_targeted_drills() -> None:
    pack = photosynthesis_pack()
    turns = [Turn(speaker="teacher", text="Um, uh, chlorophyll là diệp lục, um, you know, glucose")]
    outcomes = [
        QuestionOutcome(
            persona="lan", question="What is chlorophyll?", answer=None, english_ratio=None, relevance=None
        )
    ]
    report = score(
        pack,
        turns,
        [ts("chlorophyll", 48)],
        outcomes,
        speaking_ms=20_000,
        long_pause_count=3,
        lifeline_uses=2,
    )
    assert report.band == "Practise"
    assert report.drills[0].kind == "pronunciation" and "chlorophyll" in report.drills[0].title
    assert any(d.kind == "question" for d in report.drills)
    assert report.english_ratio is not None and report.english_ratio < 0.8


def test_band_uses_the_whole_number_shown() -> None:
    from classact.engine.rubric import band_for

    assert band_for(79.96) == "Ready"
    assert band_for(79.4) == "Nearly"
    assert band_for(59.5) == "Nearly"


def test_report_records_how_terms_were_scored() -> None:
    pack = photosynthesis_pack()
    report = score(
        pack, [], [], [], speaking_ms=0, long_pause_count=0, lifeline_uses=0, term_source="clarity"
    )
    assert report.term_source == "clarity"
    assert (
        score(pack, [], [], [], speaking_ms=0, long_pause_count=0, lifeline_uses=0).term_source
        == "pronunciation"
    )


def test_pack_typography_is_normalised() -> None:
    from classact.engine.lesson_pack import normalize_typography

    pack = photosynthesis_pack()
    pack.terms[0].term = "light\u2011dependent\u00a0reactions"
    assert normalize_typography(pack).terms[0].term == "light-dependent reactions"
