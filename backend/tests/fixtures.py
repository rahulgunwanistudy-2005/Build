from datetime import timedelta

from classact.integrations.offline import photosynthesis_pack
from classact.models.rehearsal import RehearsalState, Speaker, Turn, utcnow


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
