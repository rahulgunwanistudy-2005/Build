"""Supabase (PostgREST) repository.

Two modes: with the service-role key it writes rehearsals and reads anything (every school-scoped
query is filtered by school_id); with the anon key plus a signed-in user's token it reads only
what Row Level Security lets that user see, which is how the principal dashboard reads."""

import asyncio
from typing import Any

import httpx
import structlog

from classact.integrations.repository import SchoolSnapshot
from classact.models.lesson import StoredPack

log = structlog.get_logger(__name__)


class SupabaseError(RuntimeError):
    pass


class SupabaseRepository:
    def __init__(self, url: str, api_key: str, http: httpx.AsyncClient, bearer: str | None = None) -> None:
        self._rest = f"{url.rstrip('/')}/rest/v1"
        self._headers = {
            "apikey": api_key,
            "Authorization": f"Bearer {bearer or api_key}",
            "Content-Type": "application/json",
        }
        self._http = http

    async def _req(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = dict(self._headers)
        if prefer:
            headers["Prefer"] = prefer
        try:
            r = await self._http.request(
                method, f"{self._rest}/{path}", params=params, json=json, headers=headers
            )
        except httpx.HTTPError as e:
            raise SupabaseError(f"{method} {path} failed: {e}") from e
        if r.status_code >= 400:
            log.error("supabase.error", path=path, status=r.status_code, body=r.text[:300])
            raise SupabaseError(f"{method} {path}: {r.status_code} {r.text[:200]}")
        return r.json() if r.content else None

    async def save_pack(self, stored: StoredPack, owner_id: str | None) -> None:
        await self._req(
            "POST",
            "lessons",
            prefer="resolution=merge-duplicates",
            json={
                "id": stored.lesson_id,
                "owner_id": owner_id,
                "source_hash": stored.source_hash,
                "title": stored.pack.title,
                "subject": stored.pack.subject,
                "grade": stored.pack.grade,
                "pack": stored.pack.model_dump(mode="json"),
            },
        )

    async def get_pack(self, lesson_id: str) -> StoredPack | None:
        rows = await self._req(
            "GET", "lessons", params={"id": f"eq.{lesson_id}", "select": "id,source_hash,pack"}
        )
        if not rows:
            return None
        return StoredPack(lesson_id=rows[0]["id"], source_hash=rows[0]["source_hash"], pack=rows[0]["pack"])

    async def find_pack_by_hash(self, source_hash: str) -> StoredPack | None:
        rows = await self._req(
            "GET", "lessons", params={"source_hash": f"eq.{source_hash}", "select": "id,source_hash,pack"}
        )
        if not rows:
            return None
        return StoredPack(lesson_id=rows[0]["id"], source_hash=rows[0]["source_hash"], pack=rows[0]["pack"])

    async def teacher(self, user_id: str) -> dict[str, Any] | None:
        rows = await self._req("GET", "teachers", params={"user_id": f"eq.{user_id}", "select": "*"})
        return rows[0] if rows else None

    async def save_rehearsal(self, record: dict[str, Any]) -> None:
        report = record["report"]
        teacher = await self.teacher(record["owner_id"]) if record.get("owner_id") else None
        school_id = teacher["school_id"] if teacher else None
        await self._req(
            "POST",
            "rehearsals",
            json={
                "id": record["id"],
                "lesson_id": record["lesson_id"],
                "teacher_id": teacher["id"] if teacher else None,
                "school_id": school_id,
                "started_at": record["started_at"],
                "ended_at": record["ended_at"],
                "subject": record.get("subject"),
                "lesson_title": record.get("pack_title"),
                "overall": report["overall"],
                "band": report["band"],
                "english_ratio": report["english_ratio"],
                "wpm": report["wpm"],
                "questions_asked": report["questions_asked"],
                "questions_answered": report["questions_answered_in_english"],
                "lifeline_uses": report["lifeline_uses"],
                "metrics": record["metrics"],
            },
        )
        await self._req(
            "POST",
            "reports",
            json={
                "rehearsal_id": record["id"],
                "rubric_version": report["rubric_version"],
                "overall": report["overall"],
                "band": report["band"],
                "report": report,
            },
        )
        turns = [
            {
                "rehearsal_id": record["id"],
                "idx": i,
                "speaker": t["speaker"],
                "text": t["text"],
                "intent": t.get("intent"),
                "at": t["at"],
            }
            for i, t in enumerate(record["turns"])
        ]
        if turns:
            await self._req("POST", "turns", json=turns)
        terms = [
            {
                "rehearsal_id": record["id"],
                "teacher_id": teacher["id"] if teacher else None,
                "school_id": school_id,
                "term": s["term"],
                "attempts": s["attempts"],
                "accuracy": s["accuracy"],
                "weak_phonemes": s["weak_phonemes"],
            }
            for s in report["term_scores"]
        ]
        if terms:
            await self._req("POST", "term_scores", json=terms)

    async def get_rehearsal(self, rehearsal_id: str) -> dict[str, Any] | None:
        rows = await self._req(
            "GET",
            "reports",
            params={"rehearsal_id": f"eq.{rehearsal_id}", "select": "report,rehearsals(started_at)"},
        )
        if not rows:
            return None
        started = (rows[0].get("rehearsals") or {}).get("started_at")
        return {"id": rehearsal_id, "report": rows[0]["report"], "started_at": started}

    async def school_rehearsals(self, school_id: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = await self._req(
            "GET",
            "rehearsals",
            params={
                "school_id": f"eq.{school_id}",
                "select": "id,teacher_id,started_at,overall,band,english_ratio,wpm,questions_asked,"
                "questions_answered,lifeline_uses,subject,lesson_title",
                "order": "started_at.asc",
            },
        )
        return rows

    async def school_teachers(self, school_id: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = await self._req(
            "GET", "teachers", params={"school_id": f"eq.{school_id}", "select": "id,full_name,subject,role"}
        )
        return rows

    async def school_term_scores(self, school_id: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = await self._req(
            "GET",
            "term_scores",
            params={"school_id": f"eq.{school_id}", "select": "term,accuracy,teacher_id", "limit": "5000"},
        )
        return rows

    async def school(self, school_id: str) -> dict[str, Any] | None:
        rows = await self._req("GET", "schools", params={"id": f"eq.{school_id}", "select": "*"})
        return rows[0] if rows else None

    async def school_snapshot(self, school_id: str) -> SchoolSnapshot | None:
        school = await self.school(school_id)
        if school is None:
            return None
        teachers, rehearsals, terms = await asyncio.gather(
            self.school_teachers(school_id),
            self.school_rehearsals(school_id),
            self.school_term_scores(school_id),
        )
        return SchoolSnapshot(school=school, teachers=teachers, rehearsals=rehearsals, term_scores=terms)
