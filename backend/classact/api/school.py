"""Principal dashboard. /dashboard serves the signed-in principal's own school; /demo serves the
fictional seeded school, optionally with this device's own guest rehearsals merged in."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from classact.api.auth import User, require_principal
from classact.api.limits import limiter
from classact.deps import Container, get_container
from classact.engine.dashboard import Dashboard, build_dashboard

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/v1/school", tags=["school"])
C = Annotated[Container, Depends(get_container)]

GUEST_ID = "guest"
MAX_GUEST_REHEARSALS = 12


@lru_cache(maxsize=2)
def _load_demo(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@router.get("/dashboard", response_model=Dashboard)
async def dashboard(container: C, user: Annotated[User, Depends(require_principal)]) -> Dashboard:
    # Read as the principal when possible: Row Level Security then limits every query to their school.
    repo = container.user_repo(user.token) if container.user_repo and user.token else container.repo
    me = await repo.teacher(user.id)
    if not me or not me.get("school_id"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no school linked to this account")
    snap = await repo.school_snapshot(me["school_id"])
    if snap is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "school not found")
    return build_dashboard(snap.school, snap.teachers, snap.rehearsals, snap.term_scores, demo=False)


@router.get("/demo", response_model=Dashboard)
@limiter.limit("60/minute")
async def demo(
    request: Request,
    container: C,
    mine: Annotated[
        str, Query(max_length=600, description="comma-separated rehearsal ids from this device")
    ] = "",
) -> Dashboard:
    try:
        data = _load_demo(container.settings.demo_school_path)
    except (OSError, json.JSONDecodeError) as e:
        log.error("demo.load_failed", path=str(container.settings.demo_school_path), error=str(e))
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "demo data unavailable") from e

    dashboard = build_dashboard(
        data["school"], data["teachers"], data["rehearsals"], data["term_scores"], demo=True
    )

    # This device's own rehearsals appear as one highlighted row in the teacher table, but stay
    # out of the school-wide counts, weekly trend and hardest terms, which describe the seeded school.
    ids = [i.strip() for i in mine.split(",") if i.strip()][:MAX_GUEST_REHEARSALS]
    guest_rows: list[dict[str, Any]] = []
    for rid in ids:
        record = await container.repo.get_rehearsal(rid)
        if not record or not record.get("started_at"):
            continue
        report = record["report"]
        guest_rows.append(
            {
                "id": rid,
                "teacher_id": GUEST_ID,
                "started_at": record["started_at"],
                "overall": report["overall"],
                "english_ratio": report.get("english_ratio"),
            }
        )
    if guest_rows:
        guest = {"id": GUEST_ID, "full_name": "", "subject": "", "role": "teacher"}
        mine_only = build_dashboard(data["school"], [guest], guest_rows, [], demo=True)
        dashboard.teachers.insert(0, mine_only.teachers[0])
    return dashboard
