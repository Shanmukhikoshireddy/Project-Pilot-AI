from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIMENSIONS = 384
ENCODER_ID = f"{MODEL_ID}@{REVISION}:masked-mean-v1"
INDEX_DEFINITION = ROOT / "infra" / "vector-index.json"
PLANNING = json.loads((DATA / "workspace.json").read_text(encoding="utf-8"))
START = date.fromisoformat(PLANNING["start"])
END = date.fromisoformat(PLANNING["end"])
MIN_COSINE = 0.34


@dataclass(frozen=True)
class Settings:
    uri: str
    db: str
    index: str
    index_mode: str
    wait_seconds: int

    @classmethod
    def read(cls) -> Settings:
        load_dotenv(ROOT / "backend" / ".env")
        mode = os.getenv("INDEX_MODE", "auto")
        if mode not in {"auto", "manual"}:
            raise ValueError("INDEX_MODE must be auto or manual.")
        return cls(
            uri=os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017/?directConnection=true"),
            db=os.getenv("MONGODB_DB", "projectpilot_demo"),
            index=os.getenv("VECTOR_INDEX", "pp_evidence_384_v1"),
            index_mode=mode,
            wait_seconds=int(os.getenv("INDEX_WAIT_SECONDS", "240")),
        )


class ServiceUnavailable(RuntimeError):
    """A safe, user-facing dependency failure. Never include credentials."""
