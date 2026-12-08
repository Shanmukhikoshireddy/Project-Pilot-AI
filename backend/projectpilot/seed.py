from __future__ import annotations

import argparse
from pathlib import Path

from .config import DATA, DIMENSIONS, Settings, ServiceUnavailable
from .embedding import Encoder, LocalEncoder
from .records import passages, snapshot_of
from .schemas import Roster


def seed(repository, encoder: Encoder, roster: Roster) -> dict:
    snapshot = snapshot_of(roster)
    records = passages(roster)
    repository.ensure_index()
    cached = repository.existing(snapshot.keys)
    missing = [r for r in records if r.key not in cached]
    for start in range(0, len(missing), 8):
        batch = missing[start : start + 8]
        vectors = encoder.encode_many([p.text for p in batch])
        if len(vectors) != len(batch) or any(len(v) != DIMENSIONS for v in vectors):
            raise ValueError("Encoder output dimensions do not match the configured index.")
        repository.cache_vectors(list(zip(batch, vectors, strict=True)))
    repository.verify_indexed(snapshot.keys)
    repository.publish(roster, snapshot)
    return {
        "developers": len(snapshot.people),
        "passages": len(records),
        "new_embeddings": len(missing),
        "snapshot": snapshot.version[:12],
    }


def main():
    from pymongo.errors import PyMongoError
    from .mongo import MongoRepository

    parser = argparse.ArgumentParser(description="Validate, embed, index and publish the demo roster.")
    parser.add_argument("--data", type=Path, default=DATA / "developers.json")
    args = parser.parse_args()
    roster = Roster.model_validate_json(args.data.read_text(encoding="utf-8"))
    repo = MongoRepository(Settings.read())
    try:
        print(seed(repo, LocalEncoder(), roster))
    except PyMongoError as exc:
        code = getattr(exc, "code", None)
        raise SystemExit(
            f"MongoDB operation failed ({type(exc).__name__}, code {code}). Check connectivity, "
            "permissions and Vector Search support. For UI-created indexes, set INDEX_MODE=manual."
        ) from None
    except ServiceUnavailable as exc:
        raise SystemExit(str(exc)) from None
    finally:
        repo.close()


if __name__ == "__main__":
    main()
