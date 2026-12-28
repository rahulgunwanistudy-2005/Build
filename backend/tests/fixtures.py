from datetime import timedelta

from classact.models.lesson import LessonPack, LikelyQuestion, Misconception, Stage, Term
from classact.models.rehearsal import RehearsalState, Speaker, Turn, utcnow


def photosynthesis_pack() -> LessonPack:
    return LessonPack(
        title="Photosynthesis",
        subject="Biology",
        grade="Grade 7",
        summary="Plants make glucose from light, water and carbon dioxide. Chlorophyll captures the light.",
        stages=[
            Stage(name="Warm-up", minutes=5, goal="Activate prior knowledge", phrases=["Let's start."]),
            Stage(name="Presentation", minutes=15, goal="Explain the equation", phrases=["Look at this."]),
        ],
        terms=[
            Term(
                term="chlorophyll",
                ipa="/ˈklɔːrəfɪl/",
                vietnamese="diệp lục",
                definition="The green pigment that absorbs light.",
                example="Chlorophyll is green.",
            ),
            Term(
                term="glucose",
                ipa="/ˈɡluːkoʊs/",
                vietnamese="glucôzơ",
                definition="A sugar plants make.",
                example="Plants store glucose.",
            ),
            Term(
                term="carbon dioxide",
                ipa="/ˌkɑːrbən daɪˈɑːksaɪd/",
                vietnamese="khí cacbonic",
                definition="A gas plants take in.",
                example="Leaves take in carbon dioxide.",
            ),
        ],
        likely_questions=[
            LikelyQuestion(
                persona="minh",
                stage="Presentation",
                question="Why are leaves green?",
                answer_hint="Chlorophyll reflects green light.",
            ),
        ],
        misconceptions=[Misconception(misconception="Plants eat soil", correction="They make food.")],
    )


def make_state(
    turns: list[tuple[Speaker, str, float]] | None = None, started_s_ago: float = 300
) -> RehearsalState:
    """turns: (speaker, text, seconds_ago)."""
    now = utcnow()
    state = RehearsalState(
        rehearsal_id="r1",
        lesson_id="l1",
        pack=photosynthesis_pack(),
        channel="c",
        teacher_uid=1,
        agent_uid=2,
        started_at=now - timedelta(seconds=started_s_ago),
    )
    for speaker, text, ago in turns or []:
        state.turns.append(Turn(speaker=speaker, text=text, at=now - timedelta(seconds=ago)))
        if speaker != "teacher":
            state.persona_turns[speaker] += 1
    return state
