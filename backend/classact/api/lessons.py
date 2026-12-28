import uuid
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile, status

from classact.api.auth import User, optional_user
from classact.api.limits import limiter
from classact.deps import Container, get_container
from classact.engine.lesson_pack import (
    MAX_UPLOAD_BYTES,
    UnsupportedFile,
    build_pack,
    extract_text,
    source_hash,
)
from classact.integrations.llm import LLMError
from classact.models.lesson import LessonInput, StoredPack

router = APIRouter(prefix="/v1/lessons", tags=["lessons"])
log = structlog.get_logger(__name__)

C = Annotated[Container, Depends(get_container)]
U = Annotated[User | None, Depends(optional_user)]


async def _pack_for(container: Container, lesson: LessonInput, user: User | None) -> StoredPack:
    digest = source_hash(lesson)
    cached = await container.repo.find_pack_by_hash(digest)
    if cached:
        log.info("pack.cache_hit", lesson_id=cached.lesson_id)
        return cached
    try:
        pack = await build_pack(container.llm, container.settings.pack_model, lesson)
    except LLMError as e:
        log.error("pack.failed", error=str(e))
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "could not build the lesson pack, please retry"
        ) from e
    stored = StoredPack(lesson_id=uuid.uuid4().hex[:16], pack=pack, source_hash=digest)
    await container.repo.save_pack(stored, user.id if user else None)
    return stored


@router.post("", response_model=StoredPack)
@limiter.limit("10/minute")
async def create_lesson(request: Request, lesson: LessonInput, container: C, user: U) -> StoredPack:
    return await _pack_for(container, lesson, user)


@router.post("/upload", response_model=StoredPack)
@limiter.limit("10/minute")
async def upload_lesson(
    request: Request,
    container: C,
    user: U,
    file: UploadFile,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    subject: Annotated[str, Form(max_length=80)] = "Science",
    grade: Annotated[str, Form(max_length=40)] = "Grade 7",
) -> StoredPack:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        text = extract_text(file.filename or "", data)
    except UnsupportedFile as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    lesson = LessonInput(title=title, subject=subject, grade=grade, text=text[:40_000])
    return await _pack_for(container, lesson, user)


@router.get("/{lesson_id}", response_model=StoredPack)
async def get_lesson(lesson_id: str, container: C) -> StoredPack:
    stored = await container.repo.get_pack(lesson_id)
    if not stored:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "lesson not found")
    return stored
