"""Test-only retrieval doubles. Production never imports this module."""

import re

import numpy as np

from projectpilot.api import create_app
from projectpilot.config import DATA, DIMENSIONS, PLANNING, ServiceUnavailable
from projectpilot.records import Hit
from projectpilot.schemas import Evidence, Roster
from projectpilot.seed import seed


def roster():
    return Roster.model_validate_json((DATA / "developers.json").read_text(encoding="utf-8"))


def story(key="reporting", **changes):
    sample = next(s for s in PLANNING["samples"] if s["key"] == key)
    return {
        k: sample[k] for k in ("title", "description", "acceptance_criteria", "deadline", "effort_hours")
    } | changes


def person(data, identifier):
    return next(p for p in data.developers if p.id == "dev-" + identifier)


def candidate(response, identifier):
    for group in ("recommendations", "conditional", "constrained"):
        for c in response[group]:
            if c["id"] == "dev-" + identifier:
                return c
    raise AssertionError(f"Missing candidate {identifier}")


class FixtureEncoder:
    """Deterministic topic vectors for testing application behavior, never model quality."""

    topics = [
        r"report|ledger|finance|sales|billing|account balance|month-end|reconcil|export|summar|statement",
        r"keyboard|focus|tab navig|tab sequenc|screen reader|accessible|checkout|purchase|form control",
        r"deploy|rollback|rollout|recovery|release|canary|health probe|health check|container version",
        r"android|mobile|offline sync",
        r"warehouse|etl|ingestion|event contract",
        r"webhook|integration teams|partner web",
    ]

    def encode_many(self, texts):
        vectors = []
        for text in texts:
            v = np.zeros(DIMENSIONS)
            for i, pattern in enumerate(self.topics):
                v[i] = len(re.findall(pattern, text, re.I))
            if not v.any():
                v[-1] = 1.0
            vectors.append((v / np.linalg.norm(v)).tolist())
        return vectors


class FixtureRepository:
    def __init__(self):
        self.rows = {}
        self.snapshot = None
        self.fail_verification = False

    def ensure_index(self):
        pass

    def existing(self, keys):
        return set(keys) & self.rows.keys()

    def cache_vectors(self, batch):
        for passage, vector in batch:
            self.rows.setdefault(passage.key, (passage, vector))

    def verify_indexed(self, keys):
        if self.fail_verification or self.existing(keys) != set(keys):
            raise ServiceUnavailable("Fixture index is catching up.")

    def publish(self, roster, snapshot):
        self.snapshot = snapshot

    def active(self):
        if self.snapshot is None:
            raise ServiceUnavailable("Roster has not been seeded.")
        return self.snapshot

    def search(self, snapshot, vector):
        hits = []
        for key in snapshot.keys:
            p, stored = self.rows[key]
            score = float(np.clip(np.dot(vector, stored), -1.0, 1.0))
            hits.append(Hit(p.person_id, Evidence(source_id=p.source_id, text=p.text, cosine=score)))
        return hits


def fixture_workspace():
    repo = FixtureRepository()
    model = FixtureEncoder()
    seed(repo, model, roster())
    return repo, model, create_app(repo, model)
