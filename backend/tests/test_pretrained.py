"""Opt-in real MiniLM tests. Exact dot products here isolate model behavior from MongoDB."""

import os
import unittest
from fastapi.testclient import TestClient

from projectpilot.api import create_app
from projectpilot.embedding import LocalEncoder
from projectpilot.seed import seed
from tests.support import FixtureRepository, candidate, person, roster, story


@unittest.skipUnless(
    os.getenv("PP_MODEL_TEST") == "1", "Set PP_MODEL_TEST=1 after downloading the real model."
)
class PretrainedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo, cls.model = FixtureRepository(), LocalEncoder()
        seed(cls.repo, cls.model, roster())
        cls.client = TestClient(create_app(cls.repo, cls.model))
        cls.addClassCleanup(cls.client.close)

    def assess(self, payload):
        answer = self.client.post("/api/recommendations", json=payload)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def test_three_domains_have_distinct_leading_owners(self):
        first = []
        for domain in ("reporting", "accessibility", "release"):
            result = self.assess(story(domain))
            self.assertEqual(len({p["id"] for p in result["recommendations"]}), 3)
            first.append(result["recommendations"][0]["id"])
        self.assertEqual(first, ["dev-priya", "dev-leena", "dev-jon"])

    def test_paraphrase_returns_source_and_capacity_change_preserves_model_score(self):
        payload = story(
            title="Explain why the two totals differ",
            description="The amount on the dashboard does not equal the sum in the download for the same dates.",
            acceptance_criteria="Locate the difference and verify both figures agree for a single month.",
        )
        before = candidate(self.assess(payload), "priya")
        self.assertEqual((before["status"], before["balance_hours"]), ("feasible", 2))
        self.assertIn("FIN-104", [e["source_id"] for e in before["evidence"]])
        data = roster()
        for d, h in zip(person(data, "priya").capacity, [1, 0, 1, 0, 1], strict=True):
            d.net_hours = h
        try:
            self.assertEqual(seed(self.repo, self.model, data)["new_embeddings"], 0)
            after = candidate(self.assess(payload), "priya")
            self.assertEqual((after["status"], after["balance_hours"]), ("constrained", -3))
            self.assertEqual(before["evidence"], after["evidence"])
        finally:
            seed(self.repo, self.model, roster())
