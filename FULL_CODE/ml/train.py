"""Train and evaluate both classifiers using an explicitly supplied synthetic dataset."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sentence_transformers import SentenceTransformer
from sklearn.model_selection import GroupShuffleSplit

READINGS = {"SpO2": "%", "pulse": "bpm", "temperature": "°C"}


def train(args):
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    data = pd.read_csv(args.data, dtype={"patient_id": str, "department": str})
    required = {
        "patient_id",
        "confirmed_text",
        "urgency_level",
        "department",
        *READINGS,
    }
    if not required.issubset(data.columns):
        raise ValueError(
            f"Missing required columns: {sorted(required - set(data.columns))}"
        )
    fields = ["patient_id", "confirmed_text", "urgency_level", "department"]
    if data[fields].isna().any().any() or set(data["urgency_level"]) != {1, 2, 3, 4, 5}:
        raise ValueError(
            "Each record requires a synthetic patient, text and both labels."
        )
    if set(data["department"]) != set(policy["department_labels"]):
        raise ValueError("Every department label needs a configured ID.")
    encoder = SentenceTransformer(
        str(args.encoder), device="cpu", local_files_only=True, trust_remote_code=False
    )
    train_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=args.seed).split(
            data, groups=data["patient_id"]
        )
    )
    embedding = encoder.encode(
        data["confirmed_text"].tolist(),
        normalize_embeddings=True,
        show_progress_bar=True,
    )
    feature_order = [f"text_{index}" for index in range(embedding.shape[1])]
    features = [embedding]
    for name in READINGS:
        values = pd.to_numeric(data[name], errors="raise")
        features.extend([values.to_numpy()[:, None], values.isna().to_numpy()[:, None]])
        feature_order.extend([name, name + "_missing"])
    matrix = np.column_stack(features)
    args.output.mkdir(parents=True, exist_ok=True)
    encoder.save(str(args.output / "encoder"))
    metrics = {
        "training_patients": data.iloc[train_idx]["patient_id"].nunique(),
        "evaluation_patients": data.iloc[test_idx]["patient_id"].nunique(),
        "evaluation_rows": len(test_idx),
    }
    for target, path in (
        ("urgency_level", "urgency.cbm"),
        ("department", "department.cbm"),
    ):
        y = data[target]
        if set(y.iloc[train_idx]) != set(y):
            raise ValueError(
                f"The training split lacks one or more classes for {target}."
            )
        weight = (
            y.iloc[train_idx].map(lambda label: policy["urgency_weights"][str(label)])
            if target == "urgency_level"
            else None
        )
        frame = Pool(
            matrix[train_idx],
            y.iloc[train_idx],
            weight=weight,
            feature_names=feature_order,
        )
        classifier = CatBoostClassifier(
            loss_function="MultiClass",
            random_seed=args.seed,
            verbose=False,
            allow_writing_files=False,
            thread_count=2,
        )
        classifier.fit(frame)
        classifier.save_model(str(args.output / path))
        predicted = classifier.predict(matrix[test_idx]).ravel()
        truth = y.iloc[test_idx].to_numpy()
        if target == "urgency_level":
            costs = policy["urgency_loss_matrix"]
            metrics["weighted_urgency_loss"] = float(
                np.mean(
                    [
                        costs[str(int(actual))][str(int(guess))]
                        for actual, guess in zip(truth, predicted)
                    ]
                )
            )
        else:
            metrics["department_accuracy"] = float(np.mean(predicted == truth))
    manifest = {
        "schema_version": 1,
        "model_version": policy["model_version"],
        "encoder_version": policy["encoder_version"],
        "evaluation_set_id": policy["evaluation_set_id"],
        "encoder_path": "encoder",
        "urgency_path": "urgency.cbm",
        "department_path": "department.cbm",
        "minimum_confidence": policy["minimum_confidence"],
        "urgency_labels": {str(level): level for level in range(1, 6)},
        "department_labels": policy["department_labels"],
        "vital_units": READINGS,
        "feature_order": feature_order,
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (args.output / "held-out-metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("data", "policy", "encoder", "output"):
        parser.add_argument("--" + argument, type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    train(parser.parse_args())
