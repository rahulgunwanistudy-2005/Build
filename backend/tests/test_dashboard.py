import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import jwt
import pytest
import respx
from pydantic import SecretStr

from classact.deps import Container
from classact.engine.dashboard import build_dashboard
from classact.integrations.repository import InMemoryRepository, SchoolSnapshot
from classact.main import create_app
from tests.fakes import make_container

JWT_SECRET = "test-jwt-secret-with-enough-length-0123456789"
SCHOOL = {"id": "s1", "name": "Demo School (demo)", "city": "HCMC"}
TEACHERS = [
    {"id": "p", "full_name": "Principal", "subject": "Principal", "role": "principal"},
    {"id": "a", "full_name": "Teacher A", "subject": "Biology", "role": "teacher"},
    {"id": "b", "full_name": "Teacher B", "subject": "Physics", "role": "teacher"},
    {"id": "c", "full_name": "Teacher C", "subject": "Maths", "role": "teacher"},
]
REHEARSALS = [
    {"teacher_id": "a", "started_at": "2026-12-01T09:00:00+00:00", "overall": 50.0, "english_ratio": 0.7},
    {"teacher_id": "a", "started_at": "2026-12-15T09:00:00+00:00", "overall": 82.0, "english_ratio": 0.9},
    {"teacher_id": "b", "started_at": "2026-12-02T09:00:00+00:00", "overall": 65.0, "english_ratio": 0.8},
]
TERMS = [
    {"term": "chlorophyll", "accuracy": 40.0, "teacher_id": "a"},
    {"term": "chlorophyll", "accuracy": 60.0, "teacher_id": "b"},
    {"term": "velocity", "accuracy": 90.0, "teacher_id": "a"},
    {"term": "velocity", "accuracy": 80.0, "teacher_id": "b"},
    {"term": "velocity", "accuracy": 85.0, "teacher_id": "c"},
    {"term": "chlorophyll", "accuracy": 50.0, "teacher_id": "c"},
    {"term": "theorem", "accuracy": 10.0, "teacher_id": "a"},
]


def test_dashboard_uses_latest_rehearsal_and_skips_principal() -> None:
    d = build_dashboard(SCHOOL, TEACHERS, REHEARSALS, TERMS, demo=False)
    by_id = {t.id: t for t in d.teachers}
    assert "p" not in by_id
    assert by_id["a"].latest == 82.0 and by_id["a"].band == "Ready" and by_id["a"].trend == [50.0, 82.0]
    assert by_id["c"].latest is None and by_id["c"].band is None and by_id["c"].rehearsals == 0
    assert d.counts == {"Ready": 1, "Nearly": 1, "Practise": 0}


def test_dashboard_orders_weakest_first_and_unrehearsed_last() -> None:
    d = build_dashboard(SCHOOL, TEACHERS, REHEARSALS, TERMS, demo=False)
    assert [t.id for t in d.teachers] == ["b", "a", "c"]


def test_weekly_buckets_start_on_monday() -> None:
    d = build_dashboard(SCHOOL, TEACHERS, REHEARSALS, TERMS, demo=False)
    assert [(w.week, w.rehearsals) for w in d.weekly] == [("2026-11-30", 2), ("2026-12-14", 1)]
    assert d.weekly[0].average == 57.5


def test_hardest_terms_need_three_teachers() -> None:
    d = build_dashboard(SCHOOL, TEACHERS, REHEARSALS, TERMS, demo=False)
    assert [h.term for h in d.hardest_terms] == ["chlorophyll", "velocity"]
    assert d.hardest_terms[0].accuracy == 50.0 and d.hardest_terms[0].teachers == 3


def test_empty_school() -> None:
    d = build_dashboard(SCHOOL, [], [], [], demo=True)
    assert d.teachers == [] and d.weekly == [] and d.hardest_terms == []


class SchoolRepo(InMemoryRepository):
    async def teacher(self, user_id: str) -> dict[str, Any] | None:
        return {"id": user_id, "school_id": "s1"} if user_id == "p" else None

    async def school_snapshot(self, school_id: str) -> SchoolSnapshot | None:
        return SchoolSnapshot(SCHOOL, TEACHERS, REHEARSALS, TERMS) if school_id == "s1" else None


def token(sub: str, role: str) -> str:
    claims = {
        "sub": sub,
        "aud": "authenticated",
        "exp": int(time.time()) + 600,
        "app_metadata": {"role": role},
    }
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


@pytest.fixture
async def client() -> AsyncIterator[tuple[httpx.AsyncClient, Container]]:
    container, _, _ = make_container()
    container.settings.supabase_jwt_secret = SecretStr(JWT_SECRET)
    container.repo = SchoolRepo()
    app = create_app(container)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        yield c, container


async def test_dashboard_requires_principal(client: tuple[httpx.AsyncClient, Container]) -> None:
    c, _ = client
    assert (await c.get("/v1/school/dashboard")).status_code == 401
    teacher = {"Authorization": f"Bearer {token('a', 'teacher')}"}
    assert (await c.get("/v1/school/dashboard", headers=teacher)).status_code == 403
    principal = {"Authorization": f"Bearer {token('p', 'principal')}"}
    r = await c.get("/v1/school/dashboard", headers=principal)
    assert r.status_code == 200 and r.json()["demo"] is False and len(r.json()["teachers"]) == 3


async def test_demo_dashboard_is_labelled_and_seeded(client: tuple[httpx.AsyncClient, Container]) -> None:
    c, _ = client
    r = await c.get("/v1/school/demo")
    assert r.status_code == 200
    body = r.json()
    assert body["demo"] is True and "(demo)" in body["school"]["name"]
    assert len(body["teachers"]) == 30
    assert sum(body["counts"].values()) == 27  # three seeded teachers have not rehearsed yet


async def test_demo_merges_this_devices_rehearsals(client: tuple[httpx.AsyncClient, Container]) -> None:
    c, container = client
    repo = InMemoryRepository()
    await repo.save_rehearsal(
        {
            "id": "r1",
            "started_at": "2026-12-28T10:00:00+00:00",
            "report": {
                "overall": 71.0,
                "english_ratio": 0.88,
                "term_scores": [{"term": "chlorophyll", "accuracy": 55.0}],
            },
        }
    )
    container.repo = repo
    body = (await c.get("/v1/school/demo?mine=r1,unknown")).json()
    guest = [t for t in body["teachers"] if t["id"] == "guest"]
    assert guest and guest[0]["latest"] == 71.0 and guest[0]["band"] == "Nearly"
    assert body["teachers"][0]["id"] == "guest"
    assert sum(body["counts"].values()) == 27  # school-wide numbers exclude the guest


async def test_asymmetric_supabase_tokens_are_verified_with_jwks(
    client: tuple[httpx.AsyncClient, Container], monkeypatch: pytest.MonkeyPatch
) -> None:
    from cryptography.hazmat.primitives.asymmetric import ec

    from classact.api import auth

    c, container = client
    container.settings.supabase_url = "https://proj.supabase.co"
    private = ec.generate_private_key(ec.SECP256R1())

    class Key:
        key = private.public_key()

    class FakeJWKS:
        def get_signing_key_from_jwt(self, _token: str) -> Key:
            return Key()

    monkeypatch.setattr(auth, "jwks_client", lambda _url: FakeJWKS())
    claims = {
        "sub": "p",
        "aud": "authenticated",
        "exp": int(time.time()) + 600,
        "app_metadata": {"role": "principal"},
    }
    good = jwt.encode(claims, private, algorithm="ES256", headers={"kid": "k1"})
    r = await c.get("/v1/school/dashboard", headers={"Authorization": f"Bearer {good}"})
    assert r.status_code == 200
    forged = jwt.encode(claims, ec.generate_private_key(ec.SECP256R1()), algorithm="ES256")
    r = await c.get("/v1/school/dashboard", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_settings_accept_render_style_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    from classact.config import Settings

    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://classact-api.onrender.com")
    monkeypatch.setenv("CORS_ORIGINS", "classact-web.onrender.com, http://localhost:3000/")
    s = Settings(_env_file=None)
    assert s.public_api_base_url == "https://classact-api.onrender.com"
    assert s.cors_origin_list == ["https://classact-web.onrender.com", "http://localhost:3000"]
    assert s.director_model == "qwen/qwen3.8-27b" and s.pack_model == "openai/gpt-oss-120b"


@respx.mock
async def test_user_scoped_supabase_reads_send_the_users_token() -> None:
    from classact.integrations.supabase import SupabaseRepository

    route = respx.get("https://db.test/rest/v1/teachers").mock(
        return_value=httpx.Response(200, json=[{"id": "t1", "school_id": "s1"}])
    )
    async with httpx.AsyncClient() as http:
        repo = SupabaseRepository("https://db.test", "anon-key", http, bearer="user-jwt")
        me = await repo.teacher("u1")
    assert me == {"id": "t1", "school_id": "s1"}
    sent = route.calls[0].request.headers
    assert sent["apikey"] == "anon-key" and sent["authorization"] == "Bearer user-jwt"
