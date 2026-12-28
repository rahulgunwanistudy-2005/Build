"""Deterministic synthetic history for the demo school dashboard.

All people and the school are fictional. Output:
  seed/demo_school.json   used by the backend's /v1/school/demo endpoint
  supabase/seed.sql       loaded into Supabase (teachers are linked to auth users by email where present)

Run: python3 seed/generate.py
"""

import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rng = random.Random(2371)
NS = uuid.UUID("6f1c2a6e-2371-4c1a-9a3e-0c1a55ac7a00")


def uid(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


SCHOOL = {"id": uid("school"), "name": "Trường Song ngữ Hoa Phượng (demo)", "city": "Thành phố Hồ Chí Minh",
          "kind": "private_bilingual"}

FAMILY = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương"]
MIDDLE = ["Thị", "Văn", "Minh", "Thanh", "Ngọc", "Quốc", "Hoài", "Thu", "Gia", "Anh"]
GIVEN = ["Hương", "Tuấn", "Lan", "Dũng", "Mai", "Hải", "Trang", "Phúc", "Linh", "Khánh", "Hạnh", "Sơn", "Thảo",
         "Nam", "Vy", "Long", "Yến", "Bình", "Ngân", "Quân", "Hà", "Tâm", "Nhung", "Đức", "Uyên", "Hiếu", "Loan",
         "Thịnh", "My", "Tùng"]

TERMS = {
    "Mathematics": [("hypotenuse", "pɑt"), ("coefficient", "ʃ"), ("perpendicular", "r"), ("parallelogram", "r"),
                    ("theorem", "θ"), ("denominator", "eɪ"), ("isosceles", "s"), ("quadratic", "kw")],
    "Physics": [("acceleration", "ʃ"), ("friction", "kʃ"), ("velocity", "v"), ("momentum", "m"),
                ("thermal", "θ"), ("circuit", "ɝ"), ("resistance", "z"), ("wavelength", "θ")],
    "Chemistry": [("molecule", "l"), ("oxidation", "ʃ"), ("catalyst", "st"), ("electrolysis", "s"),
                  ("compound", "nd"), ("hydrogen", "dʒ"), ("neutral", "tr"), ("solution", "ʃ")],
    "Biology": [("photosynthesis", "θ"), ("chlorophyll", "r"), ("mitochondria", "kən"), ("organism", "z"),
                ("digestion", "dʒ"), ("ecosystem", "s"), ("chromosome", "kr"), ("respiration", "ʃ")],
    "Geography": [("latitude", "tuːd"), ("erosion", "ʒ"), ("climate", "kl"), ("population", "ʃ"),
                  ("monsoon", "uː"), ("delta", "lt"), ("sediment", "nt"), ("tributary", "tr")],
    "Information Technology": [("algorithm", "ð"), ("variable", "v"), ("database", "θ"), ("function", "ŋkʃ"),
                               ("network", "rk"), ("encryption", "pʃ"), ("loop", "uː"), ("iteration", "ʃ")],
}
SUBJECT_SPLIT = ["Mathematics"] * 7 + ["Physics"] * 5 + ["Chemistry"] * 4 + ["Biology"] * 5 + ["Geography"] * 4 + \
    ["Information Technology"] * 5
LESSONS = {
    "Mathematics": ["Pythagoras' theorem", "Quadratic equations", "Area of a parallelogram"],
    "Physics": ["Newton's second law", "Electric circuits", "Heat transfer"],
    "Chemistry": ["Acids and bases", "Electrolysis", "Chemical bonds"],
    "Biology": ["Photosynthesis", "Cell structure", "Human digestion"],
    "Geography": ["Climate zones of Vietnam", "The Mekong Delta", "Population change"],
    "Information Technology": ["Algorithms and loops", "Databases", "Computer networks"],
}

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=UTC)
WEEKS = 8


def band(score: float) -> str:
    shown = round(score)
    return "Ready" if shown >= 80 else "Nearly" if shown >= 60 else "Practise"


# Sounds Vietnamese speakers commonly find hard in English: dental fricatives, final clusters,
# /ʃ/ and /ʒ/, and the English /r/. Terms built on them score lower across the whole school.
HARD = {"θ": 20, "ð": 20, "kʃ": 14, "pʃ": 14, "ŋkʃ": 14, "r": 12, "ʒ": 12, "ʃ": 9, "kr": 9, "tr": 9,
        "st": 8, "z": 7, "dʒ": 6, "rk": 6, "nd": 5, "nt": 5, "lt": 5}
NOT_YET = {11, 23, 28}


def build() -> dict:
    teachers, rehearsals, term_scores = [], [], []
    for i in range(30):
        subject = SUBJECT_SPLIT[i]
        name = f"{FAMILY[i % len(FAMILY)]} {MIDDLE[(i * 7) % len(MIDDLE)]} {GIVEN[i]}"
        tid = uid("teacher", str(i))
        teachers.append({"id": tid, "school_id": SCHOOL["id"], "full_name": name, "subject": subject,
                         "role": "teacher", "email": f"teacher{i + 1:02d}@demo.classact.app"})
        start = rng.uniform(38, 72)
        growth = rng.uniform(0.6, 3.4)
        sessions = 0 if i in NOT_YET else rng.randint(3, 11)
        weak_terms = rng.sample(TERMS[subject], 3)
        for k in range(sessions):
            week = int(k * (WEEKS - 1) / max(sessions - 1, 1))
            at = NOW - timedelta(weeks=WEEKS - 1 - week, days=rng.randint(0, 4), hours=rng.randint(0, 10))
            overall = max(25.0, min(96.0, start + growth * week * 1.6 + rng.gauss(0, 4)))
            english = max(0.45, min(0.99, 0.55 + overall / 250 + rng.gauss(0, 0.04)))
            asked = rng.randint(3, 7)
            answered = round(min(asked, asked * (overall / 100) + rng.uniform(-0.6, 0.6)) * 2) / 2
            rid = uid("rehearsal", str(i), str(k))
            rehearsals.append({
                "id": rid, "teacher_id": tid, "school_id": SCHOOL["id"], "subject": subject,
                "lesson_title": rng.choice(LESSONS[subject]), "started_at": at.isoformat(),
                "ended_at": (at + timedelta(minutes=rng.randint(6, 14))).isoformat(),
                "overall": round(overall, 1), "band": band(overall), "english_ratio": round(english, 3),
                "wpm": round(rng.uniform(95, 165), 1), "questions_asked": asked,
                "questions_answered": max(0.0, answered), "lifeline_uses": max(0, int(rng.gauss(2.2 - week * 0.25, 1))),
            })
            for term, phoneme in TERMS[subject]:
                if rng.random() < 0.55:
                    continue
                penalty = HARD.get(phoneme, 0) + (10 if (term, phoneme) in weak_terms else 0)
                acc = max(30.0, min(99.0, overall + rng.gauss(8 - penalty, 6)))
                term_scores.append({"rehearsal_id": rid, "teacher_id": tid, "school_id": SCHOOL["id"], "term": term,
                                    "attempts": rng.randint(1, 4), "accuracy": round(acc, 1),
                                    "weak_phonemes": [{"phoneme": phoneme, "accuracy": round(max(20.0, acc - 18), 1)}]})
    principal = {"id": uid("principal"), "school_id": SCHOOL["id"], "full_name": "Lê Thị Phượng",
                 "subject": "Principal", "role": "principal", "email": "principal@demo.classact.app"}
    return {"school": SCHOOL, "principal": principal, "teachers": teachers, "rehearsals": rehearsals,
            "term_scores": term_scores}


def sql_literal(v: object) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, dict)):
        return "'" + json.dumps(v, ensure_ascii=False).replace("'", "''") + "'::jsonb"
    return "'" + str(v).replace("'", "''") + "'"


def inserts(table: str, rows: list[dict], cols: list[str]) -> str:
    values = ",\n".join("(" + ", ".join(sql_literal(r.get(c)) for c in cols) + ")" for r in rows)
    return f"insert into public.{table} ({', '.join(cols)}) values\n{values}\non conflict do nothing;\n"


def main() -> None:
    data = build()
    (ROOT / "seed" / "demo_school.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    s = data["school"]
    sql = ["-- Generated by seed/generate.py. Fictional demo data.\n",
           inserts("schools", [s], ["id", "name", "city", "kind"]),
           inserts("teachers", [data["principal"], *data["teachers"]],
                   ["id", "school_id", "full_name", "subject", "role", "email"]),
           inserts("rehearsals", data["rehearsals"],
                   ["id", "teacher_id", "school_id", "subject", "lesson_title", "started_at", "ended_at", "overall",
                    "band", "english_ratio", "wpm", "questions_asked", "questions_answered", "lifeline_uses"]),
           inserts("term_scores", data["term_scores"],
                   ["rehearsal_id", "teacher_id", "school_id", "term", "attempts", "accuracy", "weak_phonemes"])]
    (ROOT / "supabase" / "seed.sql").write_text("\n".join(sql))
    print(f"{len(data['teachers'])} teachers, {len(data['rehearsals'])} rehearsals, "
          f"{len(data['term_scores'])} term scores")


if __name__ == "__main__":
    main()
