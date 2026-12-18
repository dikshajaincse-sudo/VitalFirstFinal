"""Local integration test using real, optional H1 artifacts."""

from time import perf_counter
from uuid import uuid4

import pytest

from app import model


def test_h1_live_batch():
    path = model.manifest_path()
    if not path or model.load_models(path)[0]["schema_version"] != 2:
        pytest.skip("H1 bundle unavailable")
    from app.h1 import infer

    rows = [
        dict(age_years=32, sex="F", chief_complaint=text, spo2_pct=97, pulse_bpm=80)
        for text in ("Fever for two days", "दो दिन से बुखार", "రెండు రోజులుగా జ్వరం", "do din se bukhar")
    ]
    rows.append(dict(rows[0], spo2_pct=82))
    batch = infer(rows, path)
    assert all("RF_HIGH_FEVER_INFANT" not in r["red_flags"] for r in batch)
    assert batch[-1]["triage_level"] == 1
    assert batch[-1]["department"] == "Emergency/Casualty"
    assert any(r["triage_level"] != "ABSTAIN" for r in batch[:-1])
    for row, expected in zip(rows, batch, strict=True):
        start = perf_counter()
        result = model.predict(model.ModelJob(uuid4(), uuid4(), 1, row["chief_complaint"], (), row))
        print("H1 seconds", round(perf_counter() - start, 4), expected)
        if expected["triage_level"] == "ABSTAIN":
            assert result is None
            continue
        assert result.level == expected["triage_level"]
        assert result.department_name == expected["department"]
        assert result.flags == expected["red_flags"]
        assert 1 - result.uncertainty == pytest.approx(expected["confidence"], abs=1e-4)
