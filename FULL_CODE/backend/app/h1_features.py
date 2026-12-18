"""Frozen encoder and shared feature construction, offline only."""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .h1_rules import assess, clean

ROOT = Path(__file__).resolve().parents[1] / "model-output"
REVISION = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2@e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
FEATURES = [f"embed_{i}" for i in range(384)] + [
    "age",
    "female",
    "male",
    "pregnant",
    "ambulance",
    "family",
    "systolic",
    "diastolic",
    "pulse",
    "temperature",
    "oxygen",
    "warnings",
    "diabetic",
    "htn",
    "asthma",
    "tb",
    "medications",
    "length",
    "guidance",
    "age_band",
]


@lru_cache(maxsize=1)
def encoder(folder):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(min(6, torch.get_num_threads()))
    if (folder / "revision.txt").read_text().strip() != REVISION:
        raise ValueError("Wrong MiniLM revision")
    model = SentenceTransformer(
        str(folder), device="cpu", local_files_only=True, trust_remote_code=False
    )
    if model.get_embedding_dimension() != 384:
        raise ValueError("Expected 384 features")
    return model


def texts(row):
    return [
        clean(row.get(k)) for k in ("chief_complaint", "known_conditions", "current_medications")
    ]


def embeddings(rows, folder, cache=None):
    complaints = [texts(row)[0] for row in rows]
    if cache:
        fingerprint = hashlib.sha256((REVISION + "\0" + "\0".join(complaints)).encode()).hexdigest()
        path = cache / (fingerprint + ".npy")
        if path.exists():
            values = np.load(path, allow_pickle=False)
            if values.shape == (len(rows), 384) and np.isfinite(values).all():
                return values
    model = encoder(folder)
    unique, indices = np.unique(complaints, return_inverse=True)
    order = sorted(range(len(unique)), key=lambda i: len(unique[i]))
    values = np.empty((len(unique), 384), dtype=np.float32)
    for i in range(0, len(order), 1024):
        ids = order[i : i + 1024]
        values[ids] = model.encode(
            unique[ids].tolist(), batch_size=64, normalize_embeddings=True, show_progress_bar=False
        )
        if cache:
            print("Embedded", i + len(ids), "/", len(order), flush=True)
    result = values[indices]
    if cache:
        np.save(path, result)
    return result


def features(rows, folder, cache=None):
    enc = embeddings(rows, folder, cache)
    rules = [assess(r) for r in rows]
    numeric = []
    documents = []
    for r, a in zip(rows, rules, strict=True):
        complaint, conditions, meds = texts(r)
        history = conditions + " " + meds

        def known(pattern):
            return bool(re.search(pattern, history))

        numeric.append(
            [
                a.age,
                r.get("sex") == "F",
                r.get("sex") == "M",
                a.pregnant,
                r.get("arrival_mode") == "ambulance-referred",
                r.get("arrival_mode") == "brought by family",
                *a.vitals,
                len(a.warnings),
                known(r"sugar|diabet|\bdm\b|t2dm|insulin|metformin|glimepiride"),
                known(r"hypertens|htn|\bbp\b|amlodip"),
                known("asthma|copd|inhaler"),
                known(r"\btb\b|tubercul"),
                bool(meds),
                len(complaint),
                a.guidance or 0,
                sum(a.age >= x for x in (0.25, 3, 5, 8, 10, 12, 16)),
            ]
        )
        documents.append(complaint + " " + complaint + " " + history)
    return np.column_stack((enc, np.array(numeric, dtype=np.float32))), documents, rules


if __name__ == "__main__":
    import csv
    import sys

    with (Path(sys.argv[1]) / "data/intake_train.csv").open(encoding="utf-8-sig") as stream:
        records = sorted(csv.DictReader(stream), key=lambda r: r["arrival_ts"])
    assert len(records) == len({r["visit_id"] for r in records}) == 21455
    x, _, _ = features(records, ROOT / "encoder", ROOT)
    assert x.shape == (21455, len(FEATURES))
    print("Verified", x.shape)
