"""Load the fictional demo school (seed/demo_school.json) into Supabase over the REST API.

Idempotent: rows are upserted by primary key, and the demo school's term scores are replaced.
Run after the migrations: python3 seed/load_seed.py
"""

import json

from supabase_admin import ROOT, call

TEACHER_COLS = ["id", "school_id", "full_name", "subject", "role", "email"]
REHEARSAL_COLS = [
    "id", "teacher_id", "school_id", "subject", "lesson_title", "started_at", "ended_at", "overall",
    "band", "english_ratio", "wpm", "questions_asked", "questions_answered", "lifeline_uses",
]
TERM_COLS = ["rehearsal_id", "teacher_id", "school_id", "term", "attempts", "accuracy", "weak_phonemes"]


def pick(rows: list[dict], cols: list[str]) -> list[dict]:
    return [{c: r.get(c) for c in cols} for r in rows]


def upsert(table: str, rows: list[dict], chunk: int = 200) -> None:
    for i in range(0, len(rows), chunk):
        call("POST", f"/rest/v1/{table}", rows[i : i + chunk], prefer="resolution=merge-duplicates")
    print(f"ok {table}: {len(rows)}")


def main() -> None:
    data = json.loads((ROOT / "seed" / "demo_school.json").read_text(encoding="utf-8"))
    school = data["school"]
    upsert("schools", [school])
    upsert("teachers", pick([data["principal"], *data["teachers"]], TEACHER_COLS))
    upsert("rehearsals", pick(data["rehearsals"], REHEARSAL_COLS))
    call("DELETE", f"/rest/v1/term_scores?school_id=eq.{school['id']}")
    upsert("term_scores", pick(data["term_scores"], TERM_COLS), chunk=400)


if __name__ == "__main__":
    main()
