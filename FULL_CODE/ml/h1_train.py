"""Run from repository root with PYTHONPATH=backend and the original H1 directory."""

import argparse
import importlib.util
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from app.h1 import combine, decide, infer, lexical, scores
from app.h1_features import FEATURES, REVISION, ROOT, features
from catboost import CatBoostClassifier, Pool
from sklearn.svm import LinearSVC

SEED = 360
REPORT = Path("docs/h1-validation.json")


def source(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read(pack, scorer):
    data = pack / "data"

    def csv(name):
        return pd.read_csv(data / (name + ".csv"), keep_default_na=False, dtype=str)

    train = (
        csv("intake_train")
        .sort_values("arrival_ts", kind="stable")
        .reset_index(drop=True)
    )
    labels = csv("train_labels")
    assert len(train) == len(labels) == 21455 and set(train.visit_id) == set(
        labels.visit_id
    )
    assert (
        train.visit_id.is_unique
        and labels.visit_id.is_unique
        and not train.visit_id.eq("").any()
    )
    labels = labels.set_index("visit_id").loc[train.visit_id].reset_index()
    assert (
        set(labels.department)
        == set(csv("departments").department)
        == set(scorer.DEPARTMENTS)
    )
    assert set(csv("red_flag_codes").code) == set(scorer.RED_FLAG_CODES)
    assert set(";".join(labels.red_flags).split(";")) <= set(scorer.RED_FLAG_CODES) | {
        ""
    }
    assert (
        labels.triage_level.astype(int).le(2) == labels.true_emergency.eq("1")
    ).all()
    return train, labels


def fit(x, docs, labels, folder):
    folder.mkdir(exist_ok=True)
    models = []
    y = labels.triage_level.astype(int).to_numpy()
    dept = labels.department.to_numpy(dtype=str)
    for name, target in [("urgency", y), ("department", dept)]:
        print("Fit", name, len(target), flush=True)
        model = CatBoostClassifier(
            loss_function="MultiClass",
            iterations=180,
            depth=5,
            learning_rate=0.16,
            random_seed=SEED,
            thread_count=5,
            allow_writing_files=False,
            verbose=60,
            rsm=0.22,
            border_count=48,
            class_weights=[3, 2, 1, 1, 1] if name == "urgency" else None,
        )
        model.fit(Pool(x, label=target, feature_names=FEATURES))
        model.save_model(str(folder / (name + ".cbm")))
        models.append(model)
    return models


def subwords(models, docs, labels, codes, folder):
    space = lexical(docs)
    weights = []
    bias = []
    for col in ["triage_level", "department", *codes]:
        target = (
            labels[col].to_numpy()
            if col in labels
            else labels.red_flags.str.contains(col, regex=False).astype(int).to_numpy()
        )
        if len(set(target)) < 2:
            weights.append(np.zeros((1, space.shape[1])))
            bias.append([-10])
            continue
        svm = LinearSVC(
            C=3,
            dual=True,
            tol=0.002,
            random_state=SEED,
            class_weight="balanced" if col in codes else None,
        )
        svm.fit(space, target)
        if col == "department":
            assert list(svm.classes_) == list(models[1].classes_)
        weights.append(svm.coef_)
        bias.append(svm.intercept_)
    w = np.vstack(weights).astype(np.float32)
    b = np.concatenate(bias).astype(np.float32)
    np.savez_compressed(folder / "lexical.npz", weights=w, bias=b)
    return (*models, w, b)


def frame(ids, out):
    df = pd.DataFrame(out)
    df.insert(0, "visit_id", list(ids))
    return df


def measure(evaluator, truth, df, folder, name):
    path = folder / (name + ".csv")
    df.to_csv(path, index=False)
    sub = evaluator.load_submission(path)
    result = evaluator.score(sub, truth)
    result.pop("missed_emergency_examples", None)
    y = truth.t_level.to_numpy()
    p = sub.p_level.to_numpy()
    result.update(
        direct_recall=float(np.isin(p[y <= 2], [1, 2]).mean()),
        abstained_emergencies=int(((p == 0) & (y <= 2)).sum()),
        under_rate=float((p > y).mean()),
        over_rate=float(((p > 0) & (p < y)).mean()),
        review_count=int((p == 0).sum()),
        review_fraction=float((p == 0).mean()),
    )
    return result


def validate(pack, train, labels, evaluator):
    baseline = source("official_baseline", pack / "baseline/baseline.py")
    folder = ROOT / "validation"
    dates = train.arrival_ts.str[:10]
    a = int((dates < "2026-08-22").sum())
    b = int((dates < "2026-08-26").sum())
    assert 0 < a < b < len(train)
    print("chronological splits", a, b - a, len(train) - b, flush=True)
    x, docs, rules = features(train.to_dict("records"), ROOT / "encoder", ROOT)
    codes = evaluator.RED_FLAG_CODES
    models = fit(x[:a], docs[:a], labels.iloc[:a], folder)
    models = subwords(models, docs[:a], labels.iloc[:a], codes, folder)
    cfg = {
        "schema_version": 2,
        "features": FEATURES,
        "encoder_version": REVISION,
        "codes": codes,
        "departments": list(models[1].classes_),
        "seed": SEED,
        "model_version": "h1-360-v1",
    }
    labels.iloc[a:b].to_csv(folder / "tuning.csv", index=False)
    truth = evaluator.load_truth(folder / "tuning.csv")
    raw = scores(models, x[a:b], docs[a:b])
    # Temperature calibration on tuning labels only. Then tune cost-sensitive decisions.
    target = truth.t_level.to_numpy() - 1

    def nll(t):
        p = combine(raw, 0.72, t)[0]
        return -np.log(p[np.arange(len(target)), target] + 1e-10).mean()

    cfg["temperature"] = min([0.65, 0.8, 1.0, 1.2, 1.5], key=nll)
    best = -np.inf
    for blend in [0.55, 0.72, 0.88]:
        prob = combine(raw, blend, cfg["temperature"])
        for flag in [-0.55, -0.35, -0.15]:
            for urgent, review in [
                (0.22, 0.055),
                (0.32, 0.08),
                (0.45, 0.12),
                (0.55, 0.16),
            ]:
                option = dict(
                    cfg,
                    blend=blend,
                    flag_cut=flag,
                    urgent_cut=urgent,
                    review_cut=review,
                )
                out = decide(prob, rules[a:b], option)
                metric = measure(
                    evaluator,
                    truth,
                    frame(train.visit_id.iloc[a:b], out),
                    folder,
                    "trial",
                )
                if metric["primary_score"] > best:
                    best = metric["primary_score"]
                    selected = option
    print(
        "tuning",
        best,
        selected["blend"],
        selected["temperature"],
        selected["flag_cut"],
        selected["urgent_cut"],
        selected["review_cut"],
        flush=True,
    )
    (folder / "manifest.json").write_text(json.dumps(selected, indent=2))
    test = train.iloc[b:].reset_index(drop=True)
    labels.iloc[b:].to_csv(folder / "truth.csv", index=False)
    truth = evaluator.load_truth(folder / "truth.csv")
    report = {
        "split": [a, b - a, len(test)],
        "tuning_score": best,
        "missing": train.eq("").sum().to_dict(),
        "levels": labels.triage_level.value_counts().to_dict(),
        "departments": labels.department.value_counts().to_dict(),
        "config": {
            k: selected[k]
            for k in ["blend", "temperature", "flag_cut", "urgent_cut", "review_cut"]
        },
    }
    report["baseline"] = measure(
        evaluator, truth, baseline.predict(test.replace("", np.nan)), folder, "baseline"
    )
    start = time.perf_counter()
    probs = combine(
        scores(models, x[b:], docs[b:]), selected["blend"], selected["temperature"]
    )
    for name in ["combined", "ml_only"]:
        predictions = frame(
            test.visit_id, decide(probs, rules[b:], selected, name == "combined")
        )
        if name == "combined":
            report["cached_batch_seconds"] = time.perf_counter() - start
        report[name] = measure(evaluator, truth, predictions, folder, name)
    REPORT.write_text(json.dumps(report, indent=2))
    print({k: report[k]["primary_score"] for k in ("baseline", "combined", "ml_only")})


def final(pack, train, labels, evaluator):
    config = json.loads((ROOT / "validation/manifest.json").read_text())
    x, docs, _ = features(train.to_dict("records"), ROOT / "encoder", ROOT)
    models = fit(x, docs, labels, ROOT)
    subwords(models, docs, labels, config["codes"], ROOT)
    assert config["departments"] == list(models[1].classes_)
    (ROOT / "manifest.json").write_text(json.dumps(config, indent=2))


def export(pack, train, evaluator):
    test = pd.read_csv(pack / "data/intake_test.csv", keep_default_na=False, dtype=str)
    sample = evaluator.load_submission(pack / "sample_submission.csv")
    assert (
        list(train.columns) == list(test.columns)
        and len(test) == 8872
        and test.visit_id.is_unique
    )
    assert not set(test.visit_id) & set(train.visit_id) and set(sample.visit_id) == set(
        test.visit_id
    )
    output = Path(__file__).resolve().parents[2] / "submission/H1_predictions.csv"
    output.parent.mkdir(exist_ok=True)
    out = infer(test.to_dict("records"), ROOT / "manifest.json", ROOT)
    df = frame(test.visit_id, out)
    assert list(df.columns) == evaluator.SUB_COLS
    df.to_csv(output, index=False)
    result = evaluator.load_submission(output)
    assert list(result.visit_id) == list(test.visit_id)
    assert (
        result.loc[result.p_level.isin([1, 2]), "p_dept"].eq("Emergency/Casualty").all()
    )
    print("validated", len(result), result.p_level.value_counts().to_dict())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pack", type=Path)
    parser.add_argument("phase", choices=["validate", "final", "export"])
    args = parser.parse_args()
    scorer = source("official", args.pack / "evaluate.py")
    intake, targets = read(args.pack, scorer)
    if args.phase == "export":
        export(args.pack, intake, scorer)
    else:
        (validate if args.phase == "validate" else final)(
            args.pack, intake, targets, scorer
        )
