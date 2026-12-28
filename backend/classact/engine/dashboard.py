"""School dashboard aggregation. One pure function over plain rows, so the seeded demo school
and a real Supabase school go through exactly the same code."""

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean
from typing import Any

from pydantic import BaseModel

from classact.engine.rubric import Band, band_for

TREND_POINTS = 8
HARDEST_TERMS = 6
MIN_TEACHERS_PER_TERM = 3


class SchoolInfo(BaseModel):
    id: str
    name: str
    city: str


class DashboardTeacher(BaseModel):
    id: str
    name: str
    subject: str
    latest: float | None
    band: Band | None
    english_ratio: float | None
    rehearsals: int
    trend: list[float]


class WeekPoint(BaseModel):
    week: str  # ISO date of the Monday
    average: float
    rehearsals: int


class HardTerm(BaseModel):
    term: str
    accuracy: float
    teachers: int


class Dashboard(BaseModel):
    school: SchoolInfo
    demo: bool
    counts: dict[Band, int]
    teachers: list[DashboardTeacher]
    weekly: list[WeekPoint]
    hardest_terms: list[HardTerm]


def _monday(ts: str) -> str:
    d = datetime.fromisoformat(ts).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def build_dashboard(
    school: dict[str, Any],
    teachers: list[dict[str, Any]],
    rehearsals: list[dict[str, Any]],
    term_scores: list[dict[str, Any]],
    *,
    demo: bool,
) -> Dashboard:
    by_teacher: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in sorted(rehearsals, key=lambda r: r["started_at"]):
        if r.get("teacher_id") and r.get("overall") is not None:
            by_teacher[r["teacher_id"]].append(r)

    rows: list[DashboardTeacher] = []
    counts: dict[Band, int] = {"Ready": 0, "Nearly": 0, "Practise": 0}
    for t in teachers:
        if t.get("role") == "principal":
            continue
        history = by_teacher.get(t["id"], [])
        last = history[-1] if history else None
        band: Band | None = band_for(float(last["overall"])) if last else None
        if band:
            counts[band] += 1
        rows.append(
            DashboardTeacher(
                id=t["id"],
                name=t["full_name"],
                subject=t.get("subject") or "",
                latest=float(last["overall"]) if last else None,
                band=band,
                english_ratio=float(last["english_ratio"])
                if last and last.get("english_ratio") is not None
                else None,
                rehearsals=len(history),
                trend=[float(r["overall"]) for r in history[-TREND_POINTS:]],
            )
        )
    rows.sort(key=lambda r: (r.latest is None, r.latest if r.latest is not None else 0.0))

    weeks: dict[str, list[float]] = defaultdict(list)
    for r in rehearsals:
        if r.get("overall") is not None:
            weeks[_monday(r["started_at"])].append(float(r["overall"]))
    weekly = [
        WeekPoint(week=w, average=round(mean(v), 1), rehearsals=len(v)) for w, v in sorted(weeks.items())
    ]

    acc: dict[str, list[float]] = defaultdict(list)
    who: dict[str, set[str]] = defaultdict(set)
    for s in term_scores:
        acc[s["term"]].append(float(s["accuracy"]))
        if s.get("teacher_id"):
            who[s["term"]].add(s["teacher_id"])
    hardest = sorted(
        (
            HardTerm(term=term, accuracy=round(mean(v), 1), teachers=len(who[term]))
            for term, v in acc.items()
            if len(who[term]) >= MIN_TEACHERS_PER_TERM
        ),
        key=lambda h: h.accuracy,
    )[:HARDEST_TERMS]

    return Dashboard(
        school=SchoolInfo(id=school["id"], name=school["name"], city=school.get("city") or ""),
        demo=demo,
        counts=counts,
        teachers=rows,
        weekly=weekly,
        hardest_terms=hardest,
    )
