from app.safety import demo_emergency, reading_state
from app.simulation import compare


def test_vf104_demo_fixture_is_explicit(monkeypatch):
    monkeypatch.setenv("ENABLE_VF104_DEMO", "true")
    payload = [{"vital_name": "SpO2", "raw_value": "82", "unit_text": "%"}]
    assert demo_emergency("VF-104", "Severe breathing difficulty", payload)
    assert not demo_emergency("VF-105", "Severe breathing difficulty", payload)
    assert not demo_emergency("VF-104", "Mild discomfort", payload)
    payload[0]["raw_value"] = "81"
    assert not demo_emergency("VF-104", "Severe breathing difficulty", payload)


def test_missing_reading_retains_missing_value():
    reading = {"vital_name": "SpO2", "raw_value": None, "unit_text": "%", "measured_at": None}
    assert reading_state(reading) == "missing"
    assert reading["raw_value"] is None


def test_simulation_replays_four_combinations_deterministically():
    first = compare("demo_day", [2, 1], 42)
    assert first == compare("demo_day", [2, 1], 42)
    assert {(row["doctors"], row["policy"]) for row in first["results"]} == {
        (2, "arrival"),
        (2, "dynamic"),
        (1, "arrival"),
        (1, "dynamic"),
    }
