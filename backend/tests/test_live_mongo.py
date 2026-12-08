"""Opt-in production path. Uses an explicitly isolated test database, real weights and $vectorSearch."""

import os
import unittest
from dataclasses import replace

from fastapi.testclient import TestClient

from projectpilot.api import create_app
from projectpilot.config import DIMENSIONS, ENCODER_ID, Settings
from projectpilot.embedding import LocalEncoder
from projectpilot.records import passages
from projectpilot.seed import seed
from tests.support import candidate, person, roster, story


@unittest.skipUnless(
    os.getenv("PP_LIVE_TEST") == "1",
    "Set PP_LIVE_TEST=1 with MongoDB Vector Search and downloaded MiniLM.",
)
class LiveMongoTests(unittest.TestCase):
    def test_real_seed_index_embedding_query_through_api_and_capacity_change(self):
        from projectpilot.mongo import MongoRepository

        settings = Settings.read()
        testdb = os.getenv("MONGODB_TEST_DB", "projectpilot_demo_test")
        if not testdb.endswith("_test") or testdb == settings.db:
            self.fail("Choose a separate dedicated database ending in _test for MONGODB_TEST_DB.")
        repo = MongoRepository(replace(settings, db=testdb))
        self.addCleanup(repo.close)
        model = LocalEncoder()
        data = roster()
        first = seed(repo, model, data)
        second = seed(repo, model, data)
        keys = [p.key for p in passages(data)]
        self.assertEqual(first["snapshot"], second["snapshot"])
        self.assertEqual(second["new_embeddings"], 0)
        manual = MongoRepository(replace(settings, db=testdb, index_mode="manual"))
        self.addCleanup(manual.close)
        self.assertEqual(seed(manual, model, data)["new_embeddings"], 0)
        self.assertEqual(repo.collection.count_documents({"_id": {"$in": keys}}), len(keys))
        stored = repo.collection.find_one({"_id": keys[0]})
        self.assertEqual((stored["encoder"], len(stored["vector"])), (ENCODER_ID, DIMENSIONS))
        # Queryability is verified by a real exact search, also on Atlas tiers with manually managed indexes.
        repo.verify_indexed(keys)
        client = TestClient(create_app(repo, model))
        self.addCleanup(client.close)

        def query(payload):
            res = client.post("/api/recommendations", json=payload)
            self.assertEqual(res.status_code, 200, res.text)
            return res.json()

        before = query(story())
        short = {c["id"] for c in before["recommendations"]}
        self.assertIn("dev-priya", short)
        self.assertEqual(len(short), len(before["recommendations"]))
        p = candidate(before, "priya")
        self.assertEqual((p["available_hours"], p["balance_hours"]), (8, 2))
        self.assertIn("FIN-104", [e["source_id"] for e in p["evidence"]])
        other = query(story("accessibility"))
        self.assertIn("dev-leena", {c["id"] for c in other["recommendations"]})
        self.assertNotEqual(short, {c["id"] for c in other["recommendations"]})
        changed = data.model_copy(deep=True)
        for entry, h in zip(person(changed, "priya").capacity, [1, 0, 1, 0, 1], strict=True):
            entry.net_hours = h
        try:
            self.assertEqual(seed(repo, model, changed)["new_embeddings"], 0)
            after = candidate(query(story()), "priya")
            self.assertEqual((after["status"], after["balance_hours"]), ("constrained", -3))
            self.assertEqual(p["evidence"], after["evidence"])
        finally:
            seed(repo, model, data)
