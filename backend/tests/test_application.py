import copy
import unittest
from datetime import date
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from pydantic import ValidationError

from projectpilot.analysis import analyze
from projectpilot.api import create_app
from projectpilot.config import DIMENSIONS, MIN_COSINE, START, ServiceUnavailable
from projectpilot.embedding import sentence_vector
from projectpilot.ranking import strongest_evidence
from projectpilot.records import Hit, passages
from projectpilot.schemas import Evidence, Roster, Story, free_hours
from projectpilot.seed import seed
from tests.support import (
    FixtureEncoder,
    FixtureRepository,
    candidate,
    fixture_workspace,
    person,
    roster,
    story,
)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.repo, self.encoder, app = fixture_workspace()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def assess(self, request=None, **changes):
        response = self.client.post("/api/recommendations", json=(request or story()) | changes)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_workspace_includes_fixed_dates_and_three_valid_samples(self):
        data = self.client.get("/api/workspace").json()
        self.assertEqual(data["start"], START.isoformat())
        self.assertEqual(len(data["samples"]), 3)
        for s in data["samples"]:
            Story.model_validate({k: v for k, v in s.items() if k not in {"key", "label", "domain"}})

    def test_analysis_preserves_facts_and_marks_skill_inferences(self):
        a = self.assess()["analysis"]
        self.assertEqual(a["work_type"], "Investigation")
        self.assertEqual(a["expected_outcome"], story()["acceptance_criteria"])
        for sig in a["signals"]:
            self.assertIn(sig["phrase"], " ".join(map(str, story().values())))
        self.assertTrue(any("cause during investigation" in q for q in a["clarifications"]))
        self.assertNotIn("SQL", a["summary"])

    def test_reporting_shortlist_distinct_feasible_and_evidence_traceable(self):
        report = self.assess()
        ids = [c["id"] for c in report["recommendations"]]
        self.assertEqual(set(ids), {"dev-priya", "dev-rhea", "dev-mira"})
        self.assertEqual(len(ids), len(set(ids)))
        for c in report["recommendations"]:
            self.assertEqual(c["status"], "feasible")
            original = {e.source_id: e.text for e in self.repo.active().people[c["id"]].experience}
            for item in c["evidence"]:
                self.assertEqual(original[item["source_id"]], item["text"])

    def test_semantic_fixture_maps_paraphrase_to_evidence(self):
        report = self.assess(
            story(
                title="Check divergent amounts",
                description="The dashboard and the downloaded statement show different amounts for June.",
                acceptance_criteria="Identify which figures diverge in the export totals.",
            )
        )
        self.assertIn("FIN-104", [e["source_id"] for e in candidate(report, "priya")["evidence"]])

    def test_priya_capacity_and_changed_snapshot_keep_same_evidence(self):
        before = candidate(self.assess(), "priya")
        self.assertEqual(
            (before["available_hours"], before["required_hours"], before["balance_hours"]), (8, 6, 2)
        )
        data = roster()
        for row, n in zip(person(data, "priya").capacity, [1, 0, 1, 0, 1], strict=True):
            row.net_hours = n
        self.assertEqual(seed(self.repo, self.encoder, data)["new_embeddings"], 0)
        after = candidate(self.assess(), "priya")
        self.assertEqual(
            (after["available_hours"], after["balance_hours"], after["status"]), (3, -3, "constrained")
        )
        self.assertEqual(before["evidence"], after["evidence"])

    def test_supported_growth_uses_current_skills_and_separate_goal_and_mentor(self):
        mira = candidate(self.assess(), "mira")
        self.assertEqual(
            (mira["fit"], mira["aligned_goals"], mira["skill_gaps"]),
            ("Supported growth", ["Reporting"], ["Reporting"]),
        )
        self.assertEqual((mira["ramp_hours"], mira["required_hours"]), (2, 8))
        self.assertIn("Arjun Bose", mira["mentor_note"])
        self.assertNotIn("Reporting", mira["matched_skills"])

    def test_overloaded_specialist_in_constrained_section(self):
        c = candidate(self.assess(), "arjun")
        self.assertEqual((c["fit"], c["status"], c["balance_hours"]), ("Direct fit", "constrained", -3))

    def test_unconfirmed_and_unknown_inputs_stay_outside_shortlist(self):
        report = self.assess()
        self.assertEqual(candidate(report, "ira")["status"], "conditional")
        self.assertEqual(candidate(report, "noor")["status"], "conditional")
        self.assertIsNone(candidate(report, "noor")["available_hours"])

    def test_exact_fit_and_one_eligible_owner(self):
        report = self.assess(effort_hours=10)
        self.assertEqual([c["id"] for c in report["recommendations"]], ["dev-rhea"])
        self.assertEqual(report["recommendations"][0]["balance_hours"], 0)

    def test_missing_effort_asks_for_confirmation(self):
        report = self.assess(effort_hours=None)
        self.assertEqual(report["recommendations"], [])
        self.assertIsNone(candidate(report, "priya")["required_hours"])
        self.assertEqual(candidate(report, "priya")["status"], "conditional")

    def test_nobody_fits_deadline(self):
        report = self.assess(effort_hours=199.75)
        self.assertFalse(report["recommendations"])
        self.assertLess(candidate(report, "priya")["balance_hours"], 0)

    def test_irrelevant_story_never_pads_shortlist(self):
        report = self.assess(
            story(
                title="Ceramic glaze chemistry",
                description="Investigate glaze vitrification in a pottery kiln.",
                acceptance_criteria="Record the kiln temperature at vitrification.",
            )
        )
        self.assertEqual(report["relevant_people"], 0)
        self.assertIn("threshold", report["message"])

    def test_three_domains_change_the_shortlist(self):
        lists = [
            set(c["id"] for c in self.assess(story(k))["recommendations"])
            for k in ["reporting", "accessibility", "release"]
        ]
        self.assertTrue(all(len(v) == 3 for v in lists))
        self.assertTrue(
            lists[0].isdisjoint(lists[1])
            and lists[1].isdisjoint(lists[2])
            and lists[0].isdisjoint(lists[2])
        )

    def test_invalid_story_fields(self):
        invalid = [
            ("title", " "),
            ("title", "a" * 161),
            ("description", "   "),
            ("description", "x" * 3001),
            ("acceptance_criteria", ""),
            ("acceptance_criteria", "x" * 1801),
            ("deadline", "2026-02-30"),
            ("deadline", "2026-12-12"),
            ("deadline", "20261211"),
            ("deadline", 0),
            ("deadline", "2026-12-01T00:00:00Z"),
            ("effort_hours", 0),
            ("effort_hours", -1),
            ("effort_hours", 201),
            ("effort_hours", 0.1),
            ("effort_hours", "6"),
            ("effort_hours", True),
        ]
        for key, value in invalid:
            with self.subTest(key=key, example=str(value)[:20]):
                r = self.client.post("/api/recommendations", json=story(**{key: value}))
                self.assertEqual(r.status_code, 422)
                self.assertIn(key, [e["field"] for e in r.json()["errors"]])

    def test_dependency_failure_returns_retryable_error_and_recovers(self):
        with patch.object(self.repo, "active", side_effect=ServiceUnavailable("Roster unavailable.")):
            r = self.client.post("/api/recommendations", json=story())
            self.assertEqual((r.status_code, r.json()["detail"]), (503, "Roster unavailable."))
        self.assertEqual(len(self.assess()["recommendations"]), 3)

    def test_cutoff_sums_only_selected_working_days(self):
        c = candidate(self.assess(deadline="2026-12-08"), "priya")
        self.assertEqual((c["available_hours"], c["balance_hours"], len(c["capacity_days"])), (4, -2, 2))

    def test_review_after_deadline_or_without_time_blocks_growth(self):
        self.assertIn(
            "after the QA cutoff",
            " ".join(candidate(self.assess(deadline="2026-12-10"), "mira")["checks"]),
        )
        data = roster()
        person(data, "arjun").capacity[-1].net_hours = 0
        seed(self.repo, self.encoder, data)
        m = candidate(self.assess(), "mira")
        self.assertEqual(m["status"], "constrained")
        self.assertIn("insufficient time", " ".join(m["checks"]))

    def test_unconfirmed_unqualified_or_missing_mentor_requires_confirmation(self):
        for mode in ("unconfirmed", "unqualified", "missing", "unknown-slot"):
            with self.subTest(mode=mode):
                data = roster()
                m = person(data, "mira")
                if mode == "unconfirmed":
                    m.support.confirmed = False
                if mode == "unqualified":
                    m.support.mentor_id = "dev-kiara"
                if mode == "missing":
                    m.support = None
                if mode == "unknown-slot":
                    person(data, "arjun").capacity[-1].net_hours = None
                seed(self.repo, self.encoder, data)
                self.assertEqual(candidate(self.assess(), "mira")["status"], "conditional")

    def test_known_gap_without_matching_goal_requires_confirmation(self):
        data = roster()
        person(data, "mira").learning_goals = []
        seed(self.repo, self.encoder, data)
        self.assertEqual(candidate(self.assess(), "mira")["status"], "conditional")

    def test_repeat_request_order_is_stable(self):
        self.assertEqual(self.assess(), self.assess())


class DataTests(unittest.TestCase):
    def test_missing_day_unknown_zero_known(self):
        d = person(roster(), "priya")
        d.capacity.pop()
        self.assertIsNone(free_hours(d, date(2026, 12, 11)))
        d.capacity[0].net_hours = 0
        self.assertEqual(free_hours(d, START), 0)

    def test_no_database_access_needed_for_story_validation(self):
        client = TestClient(create_app())
        self.addCleanup(client.close)
        self.assertEqual(client.post("/api/recommendations", json={}).status_code, 422)

    def test_duplicate_evidence_day_and_bad_mentor_rejected(self):
        for error in ("source", "day", "person", "self", "missing", "review-date"):
            d = roster().model_dump(mode="json")
            p = d["developers"][3]
            if error == "source":
                p["experience"].append(copy.deepcopy(p["experience"][0]))
            if error == "day":
                p["capacity"].append(copy.deepcopy(p["capacity"][0]))
            if error == "person":
                d["developers"].append(copy.deepcopy(p))
            if error == "self":
                p["support"]["mentor_id"] = p["id"]
            if error == "missing":
                p["support"]["mentor_id"] = "missing-id"
            if error == "review-date":
                p["support"]["review_date"] = "2026-12-01"
            with self.subTest(error=error), self.assertRaises(ValidationError):
                Roster.model_validate(d)

    def test_idempotent_seed_incremental_update_old_records_unreferenced(self):
        data = roster()
        repo, encoder = FixtureRepository(), FixtureEncoder()
        r1 = seed(repo, encoder, data)
        r2 = seed(repo, encoder, data)
        self.assertEqual(r1["new_embeddings"], len(passages(data)))
        self.assertEqual((r2["new_embeddings"], r1["snapshot"]), (0, r2["snapshot"]))
        old_key = repo.active().keys[0]
        data.developers[0].experience[0].text += " Confirmed by the finance analyst."
        r3 = seed(repo, encoder, data)
        self.assertEqual(r3["new_embeddings"], 1)
        self.assertNotIn(old_key, repo.active().keys)
        self.assertEqual(len(repo.active().keys), len(passages(data)))

    def test_failed_publish_keeps_previous_snapshot(self):
        repo, encoder, _ = fixture_workspace()
        old = repo.active().version
        d = roster()
        d.developers[0].experience[0].text += " Additional evidence."
        repo.fail_verification = True
        with self.assertRaises(ServiceUnavailable):
            seed(repo, encoder, d)
        self.assertEqual(repo.active().version, old)
        repo.fail_verification = False
        self.assertNotEqual(seed(repo, encoder, d)["snapshot"], old[:12])

    def test_dedup_hits_and_inclusive_threshold(self):
        def hit(key, score):
            return Hit("dev-priya", Evidence(source_id=key, text="Original record", cosine=score))

        out = strongest_evidence(
            [hit("A", 0.5), hit("A", 0.7), hit("B", MIN_COSINE), hit("C", MIN_COSINE - 0.0001)]
        )
        self.assertEqual(
            [(e.source_id, e.cosine) for e in out["dev-priya"]], [("A", 0.7), ("B", MIN_COSINE)]
        )

    def test_capacity_and_goals_do_not_change_evidence_keys(self):
        d = roster()
        keys = [p.key for p in passages(d)]
        d.developers[0].capacity[0].net_hours = 0
        d.developers[0].learning_goals = []
        self.assertEqual(keys, [p.key for p in passages(d)])

    def test_normalization_and_dimensions(self):
        v = sentence_vector(np.ones(DIMENSIONS), 17)
        self.assertAlmostEqual(np.linalg.norm(v), 1, places=6)
        with self.assertRaises(ServiceUnavailable):
            sentence_vector(np.zeros(DIMENSIONS), 2)
        with self.assertRaises(ServiceUnavailable):
            sentence_vector(np.ones(2), 2)

    def test_empty_or_neutral_story_analysis_does_not_invent_skills(self):
        a = analyze(
            Story.model_validate(
                story(
                    title="Check the file",
                    description="Review existing instructions.",
                    acceptance_criteria="List the open questions.",
                    effort_hours=None,
                )
            )
        )
        self.assertEqual(a.signals, [])
        self.assertTrue(any("skills" in q for q in a.clarifications))
