"""H1 CPU inference shared by the API and the competition exporter."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import softmax
from sklearn.feature_extraction.text import HashingVectorizer

from .h1_features import FEATURES, REVISION, encoder, features
from .h1_rules import EMERGENCY


def lexical(documents):
    # Stateless subword features tolerate transliteration and clerk misspellings.
    return HashingVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        n_features=65536,
        alternate_sign=False,
        dtype=np.float32,
        binary=True,
    ).transform(documents)


def scores(models, matrix, documents):
    urgency, dept, weights, bias = models
    char = lexical(documents) @ weights.T + bias
    u = urgency.predict_proba(matrix, thread_count=3)
    d = dept.predict_proba(matrix, thread_count=3)
    return u, d, char


def combine(raw, blend, temp):
    u, d, char = raw

    def mix(base, margin):
        probs = (1 - blend) * base + blend * softmax(margin * 4, axis=1)
        return softmax(np.log(probs + 1e-10) / temp, axis=1)

    return mix(u, char[:, :5]), mix(d, char[:, 5:18]), char[:, 18:]


def decide(probs, rules, config, enhance=True):
    u, d, rf = probs
    depts = config["departments"]
    flags = config["codes"]
    emergency_col = depts.index(EMERGENCY)
    routine = d.copy()
    routine[:, emergency_col] = 0
    routes = routine.argmax(axis=1)
    # Expected cost for the three non-emergency choices under evaluate.py.
    costs = u @ np.array([[20, 20, 20], [20, 20, 20], [0, 2, 4], [1, 0, 2], [2, 1, 0]])
    levels = costs.argmin(axis=1) + 3
    risk = np.maximum(u[:, :2].sum(axis=1), d[:, emergency_col])
    out = []
    for i, rule in enumerate(rules):
        tags = set(rule.flags if enhance else [])
        tags.update(flags[j] for j in np.flatnonzero(rf[i] >= config["flag_cut"]))
        # The official code is restricted to infants younger than three months.
        if enhance and rule.age >= 0.25:
            tags.discard("RF_HIGH_FEVER_INFANT")
        cap = rule.limit if enhance else 5
        hard = cap <= 2
        if hard:
            level = cap
        elif enhance and not rule.assessable:
            level = 0
        elif tags or risk[i] >= config["urgent_cut"]:
            level = 1 if u[i, 0] > u[i, 1] else 2
        elif risk[i] >= config["review_cut"] or costs[i].min() >= 1.5:
            level = 0
        else:
            level = min(int(levels[i]), cap)
        dept = "" if not level else EMERGENCY if level <= 2 else depts[routes[i]]
        if (
            enhance
            and level >= 3
            and rule.age < 12
            and dept in ("General Medicine", "Pulmonology/Chest & TB")
        ):
            dept = "Paediatrics"
        conf = float(u[i, level - 1]) if level else 0.0
        out.append(
            dict(
                triage_level=level or "ABSTAIN",
                department=dept,
                red_flags=";".join(sorted(tags)),
                confidence=round(conf, 6),
            )
        )
    return out


@lru_cache(maxsize=1)
def bundle(path):
    from catboost import CatBoostClassifier

    file = Path(path).resolve()
    cfg = json.loads(file.read_text(encoding="utf8"))
    if (
        cfg["encoder_version"] != REVISION
        or cfg["features"] != FEATURES
        or cfg["schema_version"] != 2
    ):
        raise ValueError("Incompatible H1 features")
    root = file.parent
    encoder(root / "encoder")
    models = []
    for target, classes in [("urgency", list(range(1, 6))), ("department", cfg["departments"])]:
        model = CatBoostClassifier()
        model.load_model(str(root / (target + ".cbm")))
        if model.feature_names_ != FEATURES or list(model.classes_) != classes:
            raise ValueError("Incompatible " + target)
        models.append(model)
    with np.load(root / "lexical.npz", allow_pickle=False) as data:
        if data["weights"].shape != (48, 65536) or len(cfg["codes"]) != 30:
            raise ValueError("Invalid lexical features")
        return cfg, (*models, data["weights"], data["bias"])


def infer(rows, path, cache=None, *, explain=False):
    config, models = bundle(path)
    matrix, documents, rules = features(rows, Path(path).resolve().parent / "encoder", cache)
    raw = scores(models, matrix, documents)
    probs = combine(raw, config["blend"], config["temperature"])
    results = decide(probs, rules, config)
    if explain:
        for i, result in enumerate(results):
            # Class probabilities before cost weighting, routing or rule overrides.
            result["raw"] = dict(
                level=int(raw[0][i].argmax()) + 1,
                department=config["departments"][int(raw[1][i].argmax())],
                confidence=float(raw[0][i].max()),
                flags=[config["codes"][j] for j in np.flatnonzero(probs[2][i] >= config["flag_cut"])],
                abstained=result["triage_level"] == "ABSTAIN",
            )
    return results
