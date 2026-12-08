"""MongoDB Vector Search retrieval and atomic publication of small demo rosters."""

from __future__ import annotations

import json
import time

from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError, CollectionInvalid, OperationFailure
from pymongo.operations import SearchIndexModel

from .config import DIMENSIONS, ENCODER_ID, INDEX_DEFINITION, Settings, ServiceUnavailable
from .records import Hit, Passage, Snapshot
from .schemas import Evidence, Roster


class MongoRepository:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = MongoClient(
            settings.uri,
            serverSelectionTimeoutMS=6000,
            connectTimeoutMS=6000,
            socketTimeoutMS=30000,
            appname="ProjectPilotAI",
            tz_aware=True,
        )
        self.db = self.client[settings.db]
        self.collection = self.db["experience"]
        self.rosters = self.db["rosters"]

    def close(self):
        self.client.close()

    def active(self) -> Snapshot:
        record = self.rosters.find_one({"_id": "active"})
        if not record:
            raise ServiceUnavailable("The developer roster is empty. Run python -m projectpilot.seed.")
        if record["encoder"] != ENCODER_ID:
            raise ServiceUnavailable("The active roster uses another encoder. Rerun the seed command.")
        roster = Roster.model_validate(record["roster"])
        return Snapshot(record["version"], {p.id: p for p in roster.developers}, record["keys"])

    def _query(self, keys: list[str], vector: list[float]):
        # Exhaustive search over the active demo passages prevents one prolific
        # developer from crowding other feasible people out of a truncated top-k.
        return list(
            self.collection.aggregate(
                [
                    {
                        "$vectorSearch": {
                            "index": self.settings.index,
                            "path": "vector",
                            "queryVector": vector,
                            "exact": True,
                            "limit": len(keys),
                            "filter": {"evidence_key": {"$in": keys}},
                        }
                    },
                    {
                        "$project": {
                            "person_id": 1,
                            "source_id": 1,
                            "text": 1,
                            "score": {"$meta": "vectorSearchScore"},
                        }
                    },
                ],
                maxTimeMS=25000,
            )
        )

    def search(self, snapshot: Snapshot, vector: list[float]) -> list[Hit]:
        rows = self._query(snapshot.keys, vector)
        if {r["_id"] for r in rows} != set(snapshot.keys):
            raise ServiceUnavailable("The search index is still loading evidence. Retry after seeding.")
        # Atlas normalizes cosine to [0,1]. Convert back before applying a cosine cutoff.
        return [
            Hit(
                r["person_id"],
                Evidence(
                    source_id=r["source_id"], text=r["text"], cosine=max(-1, min(1, 2 * r["score"] - 1))
                ),
            )
            for r in rows
        ]

    def ensure_index(self):
        try:
            self.db.create_collection("experience")
        except (CollectionInvalid, OperationFailure) as exc:
            if isinstance(exc, OperationFailure) and exc.code != 48:
                raise
        if self.settings.index_mode == "manual":
            return
        definition = json.loads(INDEX_DEFINITION.read_text(encoding="utf-8"))
        existing = list(self.collection.list_search_indexes(self.settings.index))
        if not existing:
            model = SearchIndexModel(
                name=self.settings.index, type="vectorSearch", definition=definition
            )
            try:
                self.collection.create_search_index(model)
            except OperationFailure:
                # Another seed process may have created the same index.
                if not list(self.collection.list_search_indexes(self.settings.index)):
                    raise
        end = time.monotonic() + self.settings.wait_seconds
        while time.monotonic() < end:
            indexes = list(self.collection.list_search_indexes(self.settings.index))
            if indexes:
                index = indexes[0]
                if index.get("status") == "FAILED":
                    raise ServiceUnavailable("Vector index build failed. Inspect the index in Atlas.")
                # Local deployments can return abbreviated management metadata.
                # The real filtered search below is the final readiness check.
                if index.get("status") in {None, "READY"} and index.get("queryable", True):
                    fields = index.get("latestDefinition", {}).get("fields")
                    if fields is not None:
                        for field in definition["fields"]:
                            if not any(
                                all(actual.get(k) == v for k, v in field.items()) for actual in fields
                            ):
                                raise ServiceUnavailable(
                                    "Index definition differs. Use infra/vector-index.json with a new index name."
                                )
                    return
            time.sleep(1)
        raise ServiceUnavailable(
            "Timed out waiting for a READY vector index. Check Atlas and rerun seed."
        )

    def existing(self, keys: list[str]) -> set[str]:
        return {r["_id"] for r in self.collection.find({"_id": {"$in": keys}}, {"_id": 1})}

    def cache_vectors(self, batch: list[tuple[Passage, list[float]]]):
        ops = []
        for p, vector in batch:
            row = {
                "evidence_key": p.key,
                "person_id": p.person_id,
                "source_id": p.source_id,
                "text": p.text,
                "encoder": ENCODER_ID,
                "dimensions": DIMENSIONS,
                "vector": vector,
            }
            ops.append(UpdateOne({"_id": p.key}, {"$setOnInsert": row}, upsert=True))
        try:
            self.collection.bulk_write(ops, ordered=False)
        except BulkWriteError as exc:
            details = exc.details
            errors = details.get("writeErrors", [])
            if (
                details.get("writeConcernErrors")
                or not errors
                or any(e["code"] != 11000 for e in errors)
            ):
                raise
            if self.existing([p.key for p, _ in batch]) != {p.key for p, _ in batch}:
                raise

    def verify_indexed(self, keys: list[str]):
        # A READY index can still lag recent inserts. Verify visibility, including
        # manually created indexes, before publishing the snapshot.
        stored = {
            doc["_id"]: doc["vector"]
            for doc in self.collection.find({"_id": {"$in": keys}}, {"vector": 1})
        }
        vector = stored[keys[0]]
        end = time.monotonic() + self.settings.wait_seconds
        while time.monotonic() < end:
            rows = self._query(keys, vector)
            if {r["_id"] for r in rows} == set(keys):
                # Diagnostic only: confirm that this index uses the expected cosine scale.
                for row in rows:
                    dot = sum(a * b for a, b in zip(vector, stored[row["_id"]], strict=True))
                    if abs(2 * row["score"] - 1 - dot) > 0.002:
                        raise ServiceUnavailable(
                            "Vector scores differ from the configured cosine index. Check its definition."
                        )
                return
            time.sleep(1)
        raise ServiceUnavailable(
            "Index did not return all seeded passages. Check the index name and definition."
        )

    def publish(self, roster: Roster, snapshot: Snapshot):
        self.rosters.replace_one(
            {"_id": "active"},
            {
                "_id": "active",
                "version": snapshot.version,
                "encoder": ENCODER_ID,
                "keys": snapshot.keys,
                "roster": roster.model_dump(mode="json"),
            },
            upsert=True,
        )
