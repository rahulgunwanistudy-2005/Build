"""Persistence boundary. InMemoryRepository backs tests and keyless local runs; SupabaseRepository backs production."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from classact.models.lesson import StoredPack


@dataclass
class SchoolSnapshot:
    school: dict[str, Any]
    teachers: list[dict[str, Any]] = field(default_factory=list)
    rehearsals: list[dict[str, Any]] = field(default_factory=list)
    term_scores: list[dict[str, Any]] = field(default_factory=list)


class Repository(Protocol):
    async def save_pack(self, stored: StoredPack, owner_id: str | None) -> None: ...

    async def get_pack(self, lesson_id: str) -> StoredPack | None: ...

    async def find_pack_by_hash(self, source_hash: str) -> StoredPack | None: ...

    async def save_rehearsal(self, record: dict[str, Any]) -> None: ...

    async def get_rehearsal(self, rehearsal_id: str) -> dict[str, Any] | None: ...

    async def teacher(self, user_id: str) -> dict[str, Any] | None: ...

    async def school_snapshot(self, school_id: str) -> SchoolSnapshot | None: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self.packs: dict[str, StoredPack] = {}
        self.rehearsals: dict[str, dict[str, Any]] = {}

    async def save_pack(self, stored: StoredPack, owner_id: str | None) -> None:
        self.packs[stored.lesson_id] = stored

    async def get_pack(self, lesson_id: str) -> StoredPack | None:
        return self.packs.get(lesson_id)

    async def find_pack_by_hash(self, source_hash: str) -> StoredPack | None:
        return next((p for p in self.packs.values() if p.source_hash == source_hash), None)

    async def save_rehearsal(self, record: dict[str, Any]) -> None:
        self.rehearsals[record["id"]] = record

    async def get_rehearsal(self, rehearsal_id: str) -> dict[str, Any] | None:
        return self.rehearsals.get(rehearsal_id)

    async def teacher(self, user_id: str) -> dict[str, Any] | None:
        return None

    async def school_snapshot(self, school_id: str) -> SchoolSnapshot | None:
        return None
