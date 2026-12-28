import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from classact.main import create_app
from tests.fakes import SECRET, FakeAgora, FakeLLM, make_container

LESSON = {
    "title": "Photosynthesis",
    "subject": "Biology",
    "grade": "Grade 7",
    "text": "Bài học: quang hợp. Học sinh hiểu vai trò của diệp lục và khí cacbonic.",
}


@pytest.fixture
async def client() -> AsyncIterator[tuple[httpx.AsyncClient, FakeLLM, FakeAgora]]:
    container, llm, agora = make_container()
    app = create_app(container)
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://t") as c,
    ):
        yield c, llm, agora


def parse_sse(raw: str) -> list[Any]:
    events: list[Any] = []
    for block in raw.strip().split("\n\n"):
        assert block.startswith("data: "), block
        data = block[len("data: ") :]
        events.append(data if data == "[DONE]" else json.loads(data))
    return events


def assert_openai_stream(events: list[Any]) -> str:
    """Contract: optional custom_metadata first, then chat.completion.chunk frames, finish_reason stop, [DONE]."""
    assert events[-1] == "[DONE]"
    chunks = events[:-1]
    if chunks[0]["object"] == "chat.completion.custom_metadata":
        assert chunks[0]["choices"] == [] and "metadata" in chunks[0]
        chunks = chunks[1:]
    ids = {c["id"] for c in chunks}
    assert len(ids) == 1
    for c in chunks:
        assert c["object"] == "chat.completion.chunk"
        assert isinstance(c["created"], int) and c["model"]
        assert len(c["choices"]) == 1 and c["choices"][0]["index"] == 0
    assert chunks[0]["choices"][0]["delta"].get("role") == "assistant"
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"
    assert all(c["choices"][0]["finish_reason"] is None for c in chunks[:-1])
    return "".join(c["choices"][0]["delta"].get("content", "") for c in chunks)


async def start(c: httpx.AsyncClient) -> dict[str, Any]:
    lesson = (await c.post("/v1/lessons", json=LESSON)).json()
    r = await c.post("/v1/rehearsals", json={"lesson_id": lesson["lesson_id"]})
    assert r.status_code == 200, r.text
    started: dict[str, Any] = r.json()
    agent = await c.post(f"/v1/rehearsals/{started['rehearsal_id']}/agent")
    assert agent.status_code == 200, agent.text
    started["agent_id"] = agent.json()["agent_id"]
    return started


async def teacher_says(c: httpx.AsyncClient, rid: str, text: str, turn_id: int = 1) -> httpx.Response:
    body = {
        "model": "classact-director",
        "stream": True,
        "messages": [
            {"role": "system", "content": "x"},
            {"role": "user", "content": text, "turn_id": turn_id},
        ],
    }
    return await c.post(
        f"/v1/llm/{rid}/chat/completions", json=body, headers={"Authorization": f"Bearer {SECRET}"}
    )


async def test_lesson_pack_is_cached(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, llm, _ = client
    a = (await c.post("/v1/lessons", json=LESSON)).json()
    b = (await c.post("/v1/lessons", json=LESSON)).json()
    assert a["lesson_id"] == b["lesson_id"]
    assert len([x for x in llm.calls if "system" in x and "EMI prep pack" in str(x["system"])]) == 1
    assert a["pack"]["terms"][0]["term"] == "chlorophyll"


async def test_start_sends_rtm_config_to_agora(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, _, agora = client
    started = await start(c)
    props = agora.started[0]["properties"]
    assert props["advanced_features"]["enable_rtm"] is True
    assert props["parameters"]["data_channel"] == "rtm"
    assert props["remote_rtc_uids"] == [str(started["teacher_uid"])]
    assert props["llm"]["url"] == f"https://api.test/v1/llm/{started['rehearsal_id']}/chat/completions"
    assert "chlorophyll" in props["asr"]["keywords"]
    assert started["rtc_token"].startswith("007")


async def test_custom_llm_requires_secret(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, _, _ = client
    started = await start(c)
    r = await c.post(
        f"/v1/llm/{started['rehearsal_id']}/chat/completions",
        json={"messages": []},
        headers={"Authorization": "Bearer wrong"},
    )
    assert r.status_code == 401


async def test_student_turn_is_valid_openai_sse_with_voice(
    client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora],
) -> None:
    c, _, _ = client
    rid = (await start(c))["rehearsal_id"]
    r = await teacher_says(c, rid, "Good morning class")
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    text = assert_openai_stream(events)
    assert "chlorophyll" in text
    assert "voice_setting" in events[0]["metadata"]["tts_params"]["params"]


async def test_silent_turn_is_empty_completion(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, _, _ = client
    rid = (await start(c))["rehearsal_id"]
    await teacher_says(c, rid, "Good morning class", 1)
    r = await teacher_says(c, rid, "Okay", 2)
    events = parse_sse(r.text)
    assert assert_openai_stream(events) == ""
    assert events[0]["object"] == "chat.completion.chunk"


async def test_unknown_rehearsal_is_silent_not_error(
    client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora],
) -> None:
    c, _, _ = client
    r = await teacher_says(c, "nope", "Any questions?")
    assert r.status_code == 200 and assert_openai_stream(parse_sse(r.text)) == ""


async def test_full_rehearsal_to_report(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, _, agora = client
    rid = (await start(c))["rehearsal_id"]
    await teacher_says(c, rid, "Good morning class", 1)
    await teacher_says(c, rid, "Today plants make food. Any questions so far?", 2)
    await teacher_says(
        c, rid, "Good question. Chlorophyll is the green pigment that captures light for the leaf.", 3
    )
    wav = b"RIFF" + b"\x00" * 4000
    audio = await c.post(
        f"/v1/rehearsals/{rid}/audio?offset_ms=0", files={"file": ("a.wav", wav, "audio/wav")}
    )
    assert audio.json()["terms"] == ["chlorophyll"] and audio.json()["language"] == "en"
    life = await c.post(f"/v1/rehearsals/{rid}/lifeline", files={"file": ("w.wav", wav, "audio/wav")})
    assert life.status_code == 200 and life.json()["heard"].startswith("diệp lục")
    fin = await c.post(f"/v1/rehearsals/{rid}/finish")
    assert fin.status_code == 200, fin.text
    report = fin.json()["report"]
    assert report["rubric_version"].startswith("classact-emi-rubric/")
    assert report["term_scores"][0]["term"] == "chlorophyll"
    assert report["lifeline_uses"] == 1 and report["questions_asked"] >= 1
    assert len(report["drills"]) == 3
    assert report["english_source"] == "audio" and report["english_ratio"] == 1.0
    assert agora.stopped == ["agent-123"]
    again = await c.get(f"/v1/rehearsals/{rid}")
    assert again.json()["report"]["overall"] == report["overall"]


async def test_token_endpoint_validates_channel(client: tuple[httpx.AsyncClient, FakeLLM, FakeAgora]) -> None:
    c, _, _ = client
    assert (await c.get("/v1/token", params={"channel": "bad channel!", "uid": 5})).status_code == 422
    ok = await c.get("/v1/token", params={"channel": "room-1", "uid": 5})
    assert ok.status_code == 200 and ok.json()["token"].startswith("007")
