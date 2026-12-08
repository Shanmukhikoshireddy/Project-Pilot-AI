"""Pinned local MiniLM, ONNX CPU. Only the explicit download command uses the network."""

from __future__ import annotations

from threading import Lock
from typing import Protocol

import numpy as np

from .config import DIMENSIONS, MODEL_ID, REVISION, ServiceUnavailable

FILES = ["tokenizer.json", "onnx/model.onnx"]


class Encoder(Protocol):
    def encode_many(self, texts: list[str]) -> list[list[float]]: ...


def sentence_vector(token_sums: np.ndarray, token_count: int) -> list[float]:
    pooled = token_sums / max(1, token_count)
    length = float(np.linalg.norm(pooled))
    if pooled.shape != (DIMENSIONS,) or not np.isfinite(length) or length == 0:
        raise ServiceUnavailable("The embedding model produced an invalid vector.")
    return (pooled / length).astype(np.float32).tolist()


def model_directory(download: bool = False):
    from dotenv import load_dotenv
    from .config import ROOT

    load_dotenv(ROOT / "backend" / ".env")  # Set optional HF_HOME before importing hub.
    from huggingface_hub import snapshot_download

    return snapshot_download(
        repo_id=MODEL_ID,
        revision=REVISION,
        allow_patterns=FILES,
        local_files_only=not download,
    )


class LocalEncoder:
    def __init__(self):
        self._session = None
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._session is not None:
                return
            try:
                from pathlib import Path
                import onnxruntime as ort
                from tokenizers import Tokenizer

                folder = Path(model_directory())
                tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
                tokenizer.no_padding()
                tokenizer.enable_truncation(max_length=256, stride=0)
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                options.inter_op_num_threads = 1
                session = ort.InferenceSession(
                    str(folder / "onnx/model.onnx"),
                    sess_options=options,
                    providers=["CPUExecutionProvider"],
                )
            except Exception as exc:
                raise ServiceUnavailable(
                    "Embedding model unavailable. Install backend requirements and run "
                    "python -m projectpilot.embedding before starting the API."
                ) from exc
            self._tokenizer = tokenizer
            self._session = session

    def encode_many(self, texts: list[str]) -> list[list[float]]:
        self._load()
        accepted = {arg.name for arg in self._session.get_inputs()}
        vectors = []
        for text in texts:
            if not text.strip():
                raise ValueError("Cannot embed an empty passage.")
            encoded = self._tokenizer.encode(text)
            sums = np.zeros(DIMENSIONS, dtype=np.float64)
            token_count = 0
            # Include overflow windows so criteria at the end of long stories contribute.
            for part in [encoded, *encoded.overflowing]:
                mask = np.asarray([part.attention_mask], dtype=np.int64)
                tensors = {
                    "input_ids": np.asarray([part.ids], dtype=np.int64),
                    "attention_mask": mask,
                    "token_type_ids": np.asarray([part.type_ids], dtype=np.int64),
                }
                inputs = {k: v for k, v in tensors.items() if k in accepted}
                hidden = self._session.run(["last_hidden_state"], inputs)[0]
                sums += (hidden * mask[:, :, None]).sum(axis=(0, 1))
                token_count += int(mask.sum())
            vectors.append(sentence_vector(sums, token_count))
        return vectors


if __name__ == "__main__":
    print(f"Downloading {MODEL_ID} at revision {REVISION} ...")
    model_directory(download=True)
    probe = LocalEncoder().encode_many(["Model readiness check"])[0]
    print(f"Ready: {len(probe)} normalized dimensions, CPU inference.")
