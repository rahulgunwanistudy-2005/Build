from classact.engine.director import decide
from tests.fixtures import make_state


def test_greeting_first_turn_gets_class_reply() -> None:
    s = make_state([("teacher", "Good morning class", 0)], started_s_ago=5)
    d = decide(s, "Good morning class")
    assert d.speak and d.persona == "minh" and d.intent == "ack"


def test_named_student_answers() -> None:
    s = make_state([("teacher", "Khoa, what do plants need?", 0)])
    d = decide(s, "Khoa, what do plants need?")
    assert d.speak and d.persona == "khoa" and d.trigger == "named_student" and d.intent == "answer"


def test_invite_picks_least_used_student() -> None:
    s = make_state([("minh", "Why?", 120), ("teacher", "Any questions so far?", 0)])
    d = decide(s, "Any questions so far?")
    assert d.speak and d.persona in {"lan", "khoa"} and d.trigger == "invited_questions"


def test_invite_skips_khoa_on_cooldown() -> None:
    s = make_state([("khoa", "Teacher, is FIFA on tonight?", 30), ("teacher", "Any questions?", 0)])
    d = decide(s, "Any questions?")
    assert d.persona in {"minh", "lan"}


def test_new_key_term_triggers_question() -> None:
    text = "Plants use chlorophyll to capture the energy of sunlight in their leaves"
    s = make_state([("teacher", text, 0)])
    d = decide(s, text)
    assert d.speak and d.trigger == "new_term" and d.target_term == "chlorophyll"


def test_already_raised_term_does_not_retrigger() -> None:
    text = "Again, chlorophyll is in the chloroplasts of every leaf cell here"
    s = make_state([("minh", "Why?", 30), ("teacher", "Good question.", 20), ("teacher", text, 0)])
    s.terms_raised.append("chlorophyll")
    d = decide(s, text)
    assert not d.speak


def test_stays_silent_right_after_student() -> None:
    text = "and the plant also needs water from the soil to make glucose today"
    s = make_state([("minh", "Why?", 4), ("teacher", "ok", 2), ("teacher", text, 0)])
    d = decide(s, text)
    assert not d.speak


def test_short_filler_is_silent() -> None:
    s = make_state([("teacher", "Okay so", 0)])
    assert not decide(s, "Okay so").speak


def test_lan_confirms_after_teacher_answers_her() -> None:
    answer = "Sure Lan, chlorophyll is just the green colour in the leaf that catches sunlight for food"
    s = make_state([("lan", "Sorry, what is chlorophyll?", 6), ("teacher", answer, 0)])
    d = decide(s, answer)
    assert d.speak and d.persona == "lan"


def test_silence_gap_brings_in_khoa() -> None:
    text = "So the light energy is converted into chemical energy and stored for later use"
    s = make_state([("teacher", text, 0)], started_s_ago=120)
    d = decide(s, text)
    assert d.speak and d.persona == "khoa" and d.trigger == "silence_gap"


def test_mid_explanation_is_silent() -> None:
    text = "The light energy is converted into chemical energy and stored"
    s = make_state([("minh", "Why?", 25), ("teacher", "Great question, Minh.", 15), ("teacher", text, 0)])
    assert not decide(s, text).speak


def test_common_invitations_are_recognised() -> None:
    for line in (
        "Does anyone have a question?",
        "Does anybody have any questions?",
        "Any other questions?",
        "Do you understand?",
    ):
        s = make_state([("minh", "Why?", 5), ("teacher", line, 0)])
        d = decide(s, line)
        assert d.speak and d.trigger == "invited_questions", line


def test_misheard_student_names_still_count_as_naming() -> None:
    for line, who in (("Koa. What do you think plants need?", "khoa"), ("Ming, why is that?", "minh")):
        s = make_state([("teacher", line, 0)])
        d = decide(s, line)
        assert d.speak and d.persona == who and d.trigger == "named_student", line
