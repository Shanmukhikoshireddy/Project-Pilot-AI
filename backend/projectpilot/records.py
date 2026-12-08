"""Provider-independent retrieval boundary. Future internal APIs can supply this schema."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol

from .config import ENCODER_ID
from .schemas import Developer, Evidence, Roster


def digest(value) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Passage:
    key: str
    person_id: str
    source_id: str
    text: str


@dataclass(frozen=True)
class Snapshot:
    version: str
    people: dict[str, Developer]
    keys: list[str]


@dataclass(frozen=True)
class Hit:
    person_id: str
    evidence: Evidence


class Repository(Protocol):
    def active(self) -> Snapshot: ...
    def search(self, snapshot: Snapshot, vector: list[float]) -> list[Hit]: ...


def passages(roster: Roster) -> list[Passage]:
    return [
        Passage(
            digest([ENCODER_ID, person.id, item.source_id, item.text]),
            person.id,
            item.source_id,
            item.text,
        )
        for person in roster.developers
        for item in person.experience
    ]


def snapshot_of(roster: Roster) -> Snapshot:
    return Snapshot(
        version=digest([ENCODER_ID, roster.model_dump(mode="json")]),
        people={p.id: p for p in roster.developers},
        keys=[p.key for p in passages(roster)],
    )
