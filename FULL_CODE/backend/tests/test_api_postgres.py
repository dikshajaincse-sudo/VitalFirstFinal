import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import app.main as main
from app.auth import PASSWORDS, RateLimiter
from app.db import Repository, engine, tables
from app.main import app, scan_reviews
from app.model import ModelJob, Prediction
from app.seed import seed

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="Requires a disposable PostgreSQL database."
)
PASSWORD = "local-only-integration-password"
PREFIX = "/api/v1"
ORIGIN = "http://localhost:5173"


@pytest.fixture(scope="module")
def client():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("ENABLE_VF104_DEMO", "true")
    monkeypatch.setenv("UNSCORED_REVIEW_MINUTES", "9")
    monkeypatch.setenv("REVIEW_MINUTES", "4,6,8,10,12")
    monkeypatch.setenv("CONSULTATION_MINUTES", "10")
    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    engine.cache_clear()
    tables.cache_clear()
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    with engine().begin() as conn:
        seed(Repository(conn), PASSWORD)
    with TestClient(app) as test_client:
        yield test_client
    engine().dispose()
    tables.cache_clear()
    engine.cache_clear()
    monkeypatch.undo()


def login(client, username):
    response = client.post(
        PREFIX + "/auth/login", json={"login_name": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["session_token"]}


def test_complete_walkthrough_with_live_access_and_persistence(client):
    assert client.get(PREFIX + "/health").status_code == 200
    assert client.get(PREFIX + "/queue").status_code == 401
    patient = login(client, "demo_patient")
    nurse = login(client, "demo_nurse")
    doctor = login(client, "demo_doctor")
    other = login(client, "demo_patient_b")
    operator = login(client, "demo_operator")
    assert client.get(PREFIX + "/queue", headers=patient).status_code == 403
    assert client.get(PREFIX + "/queue", headers=operator).status_code == 403
    original = client.get(PREFIX + "/me/visits", headers=patient).json()["items"][0]
    assert original["token"] == "VF-104"
    base = PREFIX + "/visits/" + original["id"]
    assert client.get(base, headers=other).status_code == 404
    assert client.get(base + "/clinical", headers=doctor).status_code == 404
    assert client.get(base, headers=patient).json()["follow_up_questions"] == []

    ticket = client.post(PREFIX + "/auth/socket-ticket", headers=nurse).json()["ticket"]
    report = {
        "request_id": str(uuid4()),
        "input_mode": "text",
        "confirmed_text": "Severe breathing difficulty",
        "vitals": [
            {
                "vital_name": "SpO2",
                "raw_value": "82",
                "unit_text": "%",
                "measured_at": datetime.now(UTC).isoformat(),
            }
        ],
    }
    with client.websocket_connect(PREFIX + "/live", headers={"origin": ORIGIN}) as socket:
        socket.send_json({"type": "authenticate", "ticket": ticket})
        assert socket.receive_json() == {"type": "ready"}
        updated = client.post(base + "/reports", headers=patient, json=report)
        assert updated.status_code == 201, updated.text
        revision = updated.json()["revision_no"]
        event = socket.receive_json()
        assert event == {
            "type": "visit.changed",
            "visit_id": original["id"],
            "revision_no": revision,
        }
    with client.websocket_connect(PREFIX + "/live", headers={"origin": ORIGIN}) as socket:
        socket.send_json({"type": "authenticate", "ticket": ticket})
        assert socket.receive_json()["error"]["code"] == "INVALID_TICKET"
    assert client.post(base + "/reports", headers=patient, json=report).status_code == 200
    assert (
        client.post(
            base + "/reports", headers=patient, json={**report, "confirmed_text": "Different"}
        ).status_code
        == 409
    )

    queue = client.get(PREFIX + "/queue", headers=nurse).json()
    assert set(queue) == {"emergency", "review", "intake", "waiting", "consulting"}
    assert queue["emergency"][0]["token"] == original["token"]
    alerts = client.get(
        PREFIX + "/alerts", headers=nurse, params={"visit_id": original["id"]}
    ).json()["items"]
    alert = next(item for item in alerts if item["alert_kind"] == "emergency")
    assert (
        client.post(
            base + "/override",
            headers=nurse,
            json={"expected_revision": revision - 1, "reason": "Old", "priority_level": 2},
        ).json()["error"]["code"]
        == "STALE_REVISION"
    )
    assert (
        client.post(
            base + "/override",
            headers=nurse,
            json={"expected_revision": revision, "reason": "Blocked", "priority_level": 2},
        ).status_code
        == 409
    )
    resolved = client.post(
        base + "/alerts/" + alert["id"] + "/resolve",
        headers=nurse,
        json={"expected_revision": revision, "reason": "Synthetic review", "next_state": "review"},
    )
    assert resolved.status_code == 200, resolved.text
    revised = client.post(
        base + "/override",
        headers=nurse,
        json={
            "expected_revision": resolved.json()["revision_no"],
            "reason": "Synthetic staff decision",
            "priority_level": 2,
        },
    )
    assert revised.status_code == 200, revised.text
    clinical = client.get(base + "/clinical", headers=nurse).json()
    assert len(clinical["reports"]) == 2
    assert {
        event["event_kind"] for event in client.get(base + "/audit", headers=nurse).json()["items"]
    } >= {
        "alert_resolved",
        "nurse_override",
        "report_saved",
    }

    doctors = client.get(PREFIX + "/doctors", headers=nurse).json()["items"]
    assert len(doctors) == 2
    departments = client.get(PREFIX + "/departments", headers=nurse).json()["items"]
    doctor_account = next(
        item
        for item in doctors
        if item["account_id"]
        == client.post(
            PREFIX + "/auth/login", json={"login_name": "demo_doctor", "password": PASSWORD}
        ).json()["account_id"]
    )
    assert (
        client.patch(
            PREFIX + "/doctors/" + doctor_account["account_id"] + "/duty",
            headers=nurse,
            json={"on_duty": False},
        ).json()["available"]
        is False
    )
    assert (
        client.patch(
            PREFIX + "/doctors/" + doctor_account["account_id"] + "/duty",
            headers=nurse,
            json={"on_duty": True},
        ).json()["available"]
        is True
    )
    assignment = client.post(
        base + "/assignment",
        headers=nurse,
        json={
            "expected_revision": revised.json()["revision_no"],
            "doctor_id": doctor_account["account_id"],
            "department_id": departments[0]["id"],
            "reason": "Verified demo doctor",
        },
    )
    assert assignment.status_code == 201, assignment.text
    assert (
        client.get(PREFIX + "/me/assignments", headers=doctor).json()["items"][0]["token"]
        == "VF-104"
    )
    assert client.get(base + "/clinical", headers=doctor).status_code == 200
    complete = client.post(
        base + "/complete",
        headers=nurse,
        json={
            "expected_revision": assignment.json()["revision_no"],
        },
    )
    assert complete.status_code == 200, complete.text
    assert client.get(base + "/clinical", headers=doctor).status_code == 404
    assert client.get(base, headers=patient).json()["visit_state"] == "completed"
    assert client.get(PREFIX + "/simulations/fixtures", headers=operator).status_code == 200
    simulations = client.post(
        PREFIX + "/simulations/compare",
        headers=operator,
        json={
            "fixture_code": "demo_day",
            "doctor_counts": [2, 1],
            "seed": 42,
        },
    )
    assert simulations.status_code == 200, simulations.text
    assert len(simulations.json()["results"]) == 4
    assert client.post(PREFIX + "/auth/logout", headers=patient).status_code == 204
    assert client.get(base, headers=patient).status_code == 401


def test_walk_in_registration_race_and_overdue_review(client):
    nurse = login(client, "demo_nurse")
    login_name = "walkin_" + uuid4().hex[:12]
    credentials = {"login_name": login_name, "password": PASSWORD}
    created = client.post(PREFIX + "/patients", headers=nurse, json=credentials)
    assert created.status_code == 201, created.text
    assert client.post(PREFIX + "/patients", headers=nurse, json=credentials).status_code == 409
    lookup = client.get(
        PREFIX + "/patients/lookup", headers=nurse, params={"login_name": login_name}
    )
    assert lookup.json() == created.json()
    registration = {"registration_id": str(uuid4()), "patient_id": lookup.json()["patient_id"]}

    def register():
        return client.post(PREFIX + "/visits", headers=nurse, json=registration)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: register(), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 201]
    visit = responses[0].json()
    assert all(response.json()["token"] == visit["token"] for response in responses)
    assert (
        client.post(
            PREFIX + "/visits",
            headers=nurse,
            json={**registration, "registration_id": str(uuid4())},
        ).status_code
        == 409
    )
    patient = login(client, login_name)
    assert (
        client.post(
            PREFIX + "/transcriptions",
            headers=patient,
            files={"audio": ("fake.webm", b"invalid", "audio/webm")},
        ).status_code
        == 415
    )
    with engine().begin() as conn:
        table = Repository(conn).table("visits")
        conn.execute(
            table.update()
            .where(table.c.token == visit["token"])
            .values(review_due_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    scan_reviews()
    scan_reviews()
    alerts = client.get(
        PREFIX + "/alerts", headers=nurse, params={"visit_id": visit["id"], "alert_kind": "overdue"}
    ).json()["items"]
    assert len(alerts) == 1
    base = PREFIX + "/visits/" + visit["id"]
    payload = {
        "expected_revision": alerts[0]["revision_no"],
        "visit_state": "cancelled",
        "reason": "Leaving",
    }
    assert client.post(base + "/withdraw", headers=patient, json=payload).status_code == 409
    resolved = client.post(
        base + "/alerts/" + alerts[0]["id"] + "/resolve",
        headers=nurse,
        json={"expected_revision": alerts[0]["revision_no"], "reason": "Reviewed"},
    )
    assert resolved.status_code == 200, resolved.text
    payload["expected_revision"] = resolved.json()["revision_no"]
    cancelled = client.post(base + "/withdraw", headers=patient, json=payload)
    assert cancelled.status_code == 200, cancelled.text


def test_concurrent_assignment_and_late_inference(client, monkeypatch):
    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    nurse = login(client, "demo_nurse")
    doctors = client.get(PREFIX + "/doctors", headers=nurse).json()["items"]
    doctor = next(item for item in doctors if item["available"])
    from threading import Barrier

    # Observe and forward the real result, then replay it after the nurse decision.
    predictions = {}
    persist = main.persist_prediction

    def record(job, prediction):
        persist(job, prediction)
        predictions[str(job.visit_id)] = (job, prediction)

    monkeypatch.setattr(main, "persist_prediction", record)
    visits = []
    for _ in range(2):
        account = client.post(
            PREFIX + "/patients",
            headers=nurse,
            json={
                "login_name": "race_" + uuid4().hex[:12],
                "password": PASSWORD,
            },
        ).json()
        visit = client.post(
            PREFIX + "/visits",
            headers=nurse,
            json={
                "registration_id": str(uuid4()),
                "patient_id": account["patient_id"],
            },
        ).json()
        report = client.post(
            PREFIX + "/visits/" + visit["id"] + "/reports",
            headers=nurse,
            json={
                "request_id": str(uuid4()),
                "input_mode": "text",
                "confirmed_text": "Routine prescription refill",
            },
        )
        assert report.status_code == 201, report.text
        visits.append((visit["id"], report.json()))

    # Serialize only the setup. The two assignment requests still race.
    main.MODEL_POOL.submit(lambda: None).result(timeout=60)
    barrier = Barrier(2, timeout=10)

    def assign(visit, concurrent=True):
        visit_id, report = visit
        if concurrent:
            barrier.wait()
        result = client.post(
            PREFIX + "/visits/" + visit_id + "/assignment",
            headers=nurse,
            json={
                "expected_revision": report["revision_no"],
                "department_id": doctor["department_id"],
                "doctor_id": doctor["account_id"],
                "reason": "Concurrent slot check",
            },
        )
        return visit_id, report, result

    ready = []
    for key, original in visits:
        base = PREFIX + "/visits/" + key
        chart = client.get(base + "/nurse-intake", headers=nurse).json()
        if main.model.configured():
            assert chart["raw_ai"] and predictions[key][0].raw == chart["raw_ai"]
            assert chart["revision_no"] > original["revision_no"]
            stale = assign((key, original), concurrent=False)[2]
            assert stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_REVISION"
        confirmed = client.post(
            base + "/triage-confirmation", headers=nurse,
            json={"expected_revision": chart["revision_no"], "priority_level": 4,
                  "department_id": doctor["department_id"], "reason": "Routine refill reviewed"},
        )
        assert confirmed.status_code == 200, confirmed.text
        ready.append((key, confirmed.json()))

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(assign, ready))
    assert sorted(result.status_code for _, _, result in responses) == [201, 409]
    visit_id, report, conflicted = next(
        result for result in responses if result[2].status_code == 409
    )
    assert conflicted.json()["error"]["code"] == "DOCTOR_BUSY"
    winner = next(key for key, _, result in responses if result.status_code == 201)

    def check_slot():
        queues = client.get(PREFIX + "/queue", headers=nurse).json()
        rows = [(state, row) for state, group in queues.items()
                for row in group if row["id"] in (winner, visit_id)]
        assert len(rows) == 2
        assert {(state, row["id"], row["doctor_id"]) for state, row in rows} == {
            ("consulting", winner, doctor["account_id"]), ("waiting", visit_id, None)
        }
        with engine().connect() as conn:
            slots = conn.exec_driver_sql(
                "SELECT visit_id::text, doctor_id::text FROM opd.active_assignments "
                "WHERE doctor_id=%s OR visit_id IN (%s,%s)",
                (doctor["account_id"], winner, visit_id),
            ).all()
            assert slots == [(winner, doctor["account_id"])]

    check_slot()
    response = client.post(
        PREFIX + "/visits/" + visit_id + "/override",
        headers=nurse,
        json={
            "expected_revision": report["revision_no"],
            "priority_level": 2,
            "reason": "Staff review first",
        },
    )
    assert response.status_code == 200, response.text
    before = client.get(PREFIX + "/visits/" + visit_id + "/nurse-intake", headers=nurse).json()
    for job, prediction in predictions.values():
        persist(job, prediction)
    check_slot()
    after = client.get(PREFIX + "/visits/" + visit_id + "/nurse-intake", headers=nurse).json()
    assert after == before
    assert after["confirmed"]["new_level"] == 2
    assert after["confirmed"]["reason"] == "Staff review first"
    assert after["revision_no"] == response.json()["revision_no"]


def test_patient_portal_registration_verification_and_reassessment(client, monkeypatch):
    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    nurse = login(client, "demo_nurse")
    other = login(client, "demo_patient_b")
    login_name = "portal_" + uuid4().hex[:12]
    account = client.post(
        PREFIX + "/patients",
        headers=nurse,
        json={
            "login_name": login_name,
            "password": PASSWORD,
        },
    ).json()
    patient = login(client, login_name)
    registration = {
        "registration_id": str(uuid4()),
        "patient_name": "Synthetic Example",
        "age": 32,
        "sex": "not_disclosed",
        "caregiver_name": "Synthetic Caregiver",
    }
    portal = PREFIX + "/portal/registrations"
    created = client.post(portal, headers=patient, json=registration)
    assert created.status_code == 201, created.text
    visit = created.json()
    assert client.post(portal, headers=patient, json=registration).status_code == 200
    assert client.post(portal, headers=patient, json={**registration, "age": 33}).status_code == 409
    assert visit["id"] in [
        item["id"] for item in client.get(PREFIX + "/queue", headers=nurse).json()["intake"]
    ]
    base = PREFIX + "/visits/" + visit["id"]
    assert client.get(base + "/portal", headers=other).status_code == 404
    assert client.get(base + "/nurse-intake", headers=patient).status_code == 403
    assert (
        client.get(base + "/portal", headers=patient).json()["patient_id"] == account["patient_id"]
    )

    now_iso = datetime.now(UTC).isoformat()
    report = {
        "request_id": str(uuid4()),
        "input_mode": "text",
        "language_tag": "te",
        "confirmed_text": "జ్వరం",
        "context": {"duration": "రెండు రోజులు"},
        "vitals": [
            {
                "vital_name": "blood_pressure",
                "raw_value": "120/80",
                "unit_text": "mmHg",
                "measured_at": now_iso,
            }
        ],
    }
    saved = client.post(base + "/portal-report", headers=patient, json=report)
    assert saved.status_code == 201, saved.text
    assert client.post(base + "/portal-report", headers=patient, json=report).status_code == 200
    # Drain the single-worker model queue before taking a snapshot for the edit.
    main.MODEL_POOL.submit(lambda: None).result(timeout=30)
    intake = client.get(base + "/nurse-intake", headers=nurse).json()
    assert intake["registration"]["caregiver_name"] == "Synthetic Caregiver"
    assert intake["reports"][0]["context"]["duration"] == "రెండు రోజులు"
    reading = intake["reports"][0]["vitals"][0]
    assert reading["validation_state"] == "valid"
    check = base + "/vitals/" + reading["id"] + "/verification"
    verification = {
        # Background inference can advance the visit after submission.
        "expected_revision": intake["revision_no"],
        "vital_name": "blood_pressure",
        "raw_value": "121/81",
        "unit_text": "mmHg",
        "measured_at": now_iso,
        "reason": "Rechecked",
    }
    assert client.put(check, headers=patient, json=verification).status_code == 403
    assert (
        client.put(check, headers=nurse, json={**verification, "raw_value": "81/121"}).status_code
        == 422
    )
    verified = client.put(check, headers=nurse, json=verification)
    assert verified.status_code == 200, verified.text
    reading = client.get(base + "/nurse-intake", headers=nurse).json()["reports"][0]["vitals"][0]
    assert (reading["raw_value"], reading["verified_value"]) == ("120/80", "121/81")

    dept = client.get(PREFIX + "/departments", headers=nurse).json()["items"][0]
    confirmed = client.post(
        base + "/triage-confirmation",
        headers=nurse,
        json={
            "expected_revision": verified.json()["revision_no"],
            "priority_level": 4,
            "department_id": dept["id"],
            "reason": "Routine synthetic assessment",
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    track = client.get(base + "/portal", headers=patient).json()
    assert track["department_name"] == dept["department_name"]
    assert isinstance(track["patients_ahead"], int)
    history = client.get(PREFIX + "/portal/history", headers=patient).json()["items"]
    assert history[0]["department_name"] == track["department_name"]
    request = {"request_id": str(uuid4())}
    reassessment = client.post(base + "/reassessment-requests", headers=patient, json=request)
    assert reassessment.status_code == 200, reassessment.text
    assert reassessment.json()["visit_state"] == "review"
    assert (
        client.post(base + "/reassessment-requests", headers=patient, json=request).json()
        == reassessment.json()
    )
    alerts = client.get(PREFIX + "/alerts", headers=nurse, params={"visit_id": visit["id"]}).json()[
        "items"
    ]
    assert any(item["reason"] == "Patient requested reassessment." for item in alerts)
    urgent = client.post(
        base + "/triage-confirmation",
        headers=nurse,
        json={
            "expected_revision": reassessment.json()["revision_no"],
            "priority_level": 1,
            "reason": "Synthetic immediate assessment",
        },
    )
    assert urgent.status_code == 200, urgent.text
    assert urgent.json()["visit_state"] == "emergency"
    assert client.get(base + "/portal", headers=patient).json()["has_urgent_review"]
    assert client.get(base, headers=patient).json()["token"] == visit["token"]
    alerts = client.get(
        PREFIX + "/nurse/notifications", headers=nurse, params={"visit_id": visit["id"]}
    ).json()["items"]
    emergency = next(item for item in alerts if item["alert_kind"] == "emergency")
    step = base + "/alerts/" + emergency["id"] + "/staff-action"
    ack = client.post(
        step,
        headers=nurse,
        json={
            "expected_revision": emergency["revision_no"],
            "action": "acknowledge",
        },
    )
    ack.raise_for_status()
    client.post(
        step,
        headers=nurse,
        json={
            "expected_revision": ack.json()["revision_no"],
            "action": "handover",
            "note": "Synthetic handover to receiving team",
        },
    ).raise_for_status()
    assert client.get(base + "/portal", headers=patient).json()["has_urgent_review"]


def test_health_change_anchored_to_report_and_acknowledged(client, monkeypatch):
    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    nurse = login(client, "demo_nurse")
    patient_name = "change_" + uuid4().hex[:10]
    client.post(
        PREFIX + "/patients",
        headers=nurse,
        json={
            "login_name": patient_name,
            "password": PASSWORD,
        },
    ).raise_for_status()
    patient = login(client, patient_name)
    visit = client.post(
        PREFIX + "/portal/registrations",
        headers=patient,
        json={
            "registration_id": str(uuid4()),
            "patient_name": "Synthetic Deterioration",
            "age": 39,
            "sex": "not_disclosed",
        },
    ).json()
    base = PREFIX + "/visits/" + visit["id"]
    original = client.post(
        base + "/portal-report",
        headers=patient,
        json={
            "request_id": str(uuid4()),
            "input_mode": "text",
            "confirmed_text": "Fever since yesterday",
        },
    )
    original.raise_for_status()
    changed = client.post(
        base + "/portal-report",
        headers=patient,
        json={
            "request_id": str(uuid4()),
            "input_mode": "text",
            "confirmed_text": "Fever has worsened",
            "vitals": [
                {
                    "vital_name": "temperature",
                    "raw_value": "96",
                    "unit_text": "°C",
                    "measured_at": datetime.now(UTC).isoformat(),
                }
            ],
        },
    )
    changed.raise_for_status()
    request = changed.json()
    assert len(request["field_warnings"]) == 1
    assert "temperature" in request["field_warnings"][0]
    notifications = client.get(
        PREFIX + "/nurse/notifications", headers=nurse, params={"visit_id": visit["id"]}
    ).json()["items"]
    alert = next(item for item in notifications if item["source"] == "health_change")
    assert alert["report_id"] == request["report_id"]
    assert alert["visit_id"] == visit["id"]
    assert alert["patient_token"] == visit["token"]
    assert client.get(PREFIX + "/nurse/notifications", headers=patient).status_code == 403
    rest = client.post(
        base + "/reassessment-requests", headers=patient, json={"request_id": str(uuid4())}
    )
    rest.raise_for_status()
    staff = base + "/alerts/" + alert["id"] + "/staff-action"
    response = client.post(
        staff,
        headers=nurse,
        json={"expected_revision": rest.json()["revision_no"], "action": "acknowledge"},
    )
    response.raise_for_status()
    tracking = client.get(base + "/portal", headers=patient).json()
    assert tracking["reassessment_status"] == "acknowledged"
    assert tracking["token"] == visit["token"]
    assert client.get(
        PREFIX + "/nurse/notifications", headers=nurse, params={"visit_id": visit["id"]}
    ).json()["items"][0]["acknowledged_at"]
    data = client.get(base + "/nurse-intake", headers=nurse).json()
    assert data["registration"]["patient_name"] == "Synthetic Deterioration"
    assert data["reports"][0]["vitals"][0]["raw_value"] == "96"


def test_model_advises_then_department_doctor_consults(client, monkeypatch):
    from uuid import UUID

    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    nurse = login(client, "demo_nurse")
    login_name = "doctor_flow_" + uuid4().hex[:10]
    client.post(
        PREFIX + "/patients",
        headers=nurse,
        json={
            "login_name": login_name,
            "password": PASSWORD,
        },
    ).raise_for_status()
    patient = login(client, login_name)
    with engine().begin() as conn:
        repo = Repository(conn)
        dept = repo.insert("departments", department_name="Workflow integration department")
        other_dept = repo.insert("departments", department_name="Transfer integration department")
        doctor_user = repo.insert(
            "accounts",
            login_name="workflow_test_doctor",
            role_code="doctor",
            password_hash=PASSWORDS.hash(PASSWORD),
        )
        repo.insert("doctors", account_id=doctor_user["id"], department_id=dept["id"], on_duty=True)
    doctor = login(client, "workflow_test_doctor")
    assert (
        client.get(
            PREFIX + "/doctor/department",
            headers=doctor,
            params={"department_id": str(other_dept["id"])},
        ).status_code
        == 404
    )
    visit = client.post(
        PREFIX + "/visits", headers=patient, json={"registration_id": str(uuid4())}
    ).json()
    base = PREFIX + "/visits/" + visit["id"]
    report = client.post(
        base + "/portal-report",
        headers=patient,
        json={
            "request_id": str(uuid4()),
            "input_mode": "text",
            "confirmed_text": "Synthetic complaint",
        },
    ).json()
    with engine().begin() as conn:
        repo = Repository(conn)
        repo.update("visits", {"id": UUID(visit["id"])}, assessment_pending=True)
    main.persist_prediction(
        ModelJob(
            UUID(visit["id"]),
            UUID(report["report_id"]),
            report["revision_no"],
            "Synthetic complaint",
            (),
        ),
        Prediction(3, dept["id"], "integration", "integration", 0.1),
    )
    tracked = client.get(base + "/portal", headers=patient).json()
    assert tracked["visit_state"] == "review" and tracked["department_name"] is None
    assert (
        client.get(base + "/nurse-intake", headers=nurse).json()["assessments"][0][
            "suggested_level"
        ]
        == 3
    )
    confirmed = client.post(
        base + "/triage-confirmation",
        headers=nurse,
        json={
            "expected_revision": tracked["revision_no"],
            "priority_level": 2,
            "department_id": str(dept["id"]),
            "reason": "Synthetic nurse confirmation",
        },
    )
    confirmed.raise_for_status()
    for alert in client.get(
        PREFIX + "/alerts", headers=nurse, params={"visit_id": visit["id"]}
    ).json()["items"]:
        revision = client.get(base, headers=patient).json()["revision_no"]
        client.post(
            base + "/alerts/" + alert["id"] + "/resolve",
            headers=nurse,
            json={"expected_revision": revision, "reason": "Synthetic review"},
        ).raise_for_status()
    call = PREFIX + "/doctor/call-next"

    def claim(_):
        return client.post(call, headers=doctor, json={"department_id": str(dept["id"])})

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(claim, range(2)))
    assert sorted(result.status_code for result in outcomes) == [201, 409]
    view = client.get(base + "/portal", headers=patient).json()
    assert view["consultation_phase"] == "called"
    action = PREFIX + "/doctor/visits/" + visit["id"] + "/actions"
    started = client.post(
        action, headers=doctor, json={"action": "start", "expected_revision": view["revision_no"]}
    )
    started.raise_for_status()
    noted = client.post(
        action,
        headers=doctor,
        json={
            "action": "note",
            "expected_revision": started.json()["revision_no"],
            "reason": "Synthetic consultation note",
        },
    )
    noted.raise_for_status()
    complete = client.post(
        action,
        headers=doctor,
        json={
            "action": "complete",
            "expected_revision": noted.json()["revision_no"],
        },
    )
    complete.raise_for_status()
    assert client.get(base + "/portal", headers=patient).json()["visit_state"] == "completed"
    assert (
        client.get(
            PREFIX + "/doctor/visits/" + visit["id"] + "/assessment", headers=doctor
        ).status_code
        == 404
    )
    assert client.get(PREFIX + "/analytics", headers=patient).status_code == 403
    analytics = client.get(
        PREFIX + "/analytics", headers=nurse, params={"department_id": str(dept["id"])}
    ).json()
    assert analytics["registrations"] == 1 and analytics["evaluation"] is None
    second = client.post(
        PREFIX + "/visits", headers=patient, json={"registration_id": str(uuid4())}
    ).json()
    second_base = PREFIX + "/visits/" + second["id"]
    client.post(
        second_base + "/triage-confirmation",
        headers=nurse,
        json={
            "expected_revision": second["revision_no"],
            "priority_level": 2,
            "department_id": str(dept["id"]),
            "reason": "Synthetic transfer setup",
        },
    ).raise_for_status()
    called = client.post(call, headers=doctor, json={"department_id": str(dept["id"])})
    called.raise_for_status()
    second_action = PREFIX + "/doctor/visits/" + second["id"] + "/actions"
    review = client.post(
        second_action,
        headers=doctor,
        json={
            "action": "reassess",
            "expected_revision": called.json()["revision_no"],
            "reason": "Synthetic request to review transfer",
        },
    )
    review.raise_for_status()
    notifications = client.get(
        PREFIX + "/nurse/notifications", headers=nurse, params={"visit_id": second["id"]}
    ).json()["items"]
    alert = next(item for item in notifications if item["source"] == "doctor_reassessment")
    reviewed = client.post(
        second_base + "/alerts/" + alert["id"] + "/resolve",
        headers=nurse,
        json={"expected_revision": alert["revision_no"], "reason": "Synthetic nurse review"},
    )
    reviewed.raise_for_status()
    client.post(
        second_action,
        headers=doctor,
        json={
            "action": "transfer",
            "expected_revision": reviewed.json()["revision_no"],
            "department_id": str(other_dept["id"]),
            "reason": "Synthetic department transfer",
        },
    ).raise_for_status()
    track = client.get(second_base + "/portal", headers=patient).json()
    assert (
        track["token"] == second["token"]
        and track["department_name"] == other_dept["department_name"]
    )
    assert (
        client.get(
            PREFIX + "/doctor/visits/" + second["id"] + "/assessment", headers=doctor
        ).status_code
        == 404
    )


def test_parallel_patient_registrations_and_profile_isolation(client, monkeypatch):
    monkeypatch.setattr(main, "LIMITS", RateLimiter())
    nurse = login(client, "demo_nurse")
    name = "multi_" + uuid4().hex[:10]
    client.post(
        PREFIX + "/patients", headers=nurse, json={"login_name": name, "password": PASSWORD}
    ).raise_for_status()
    patient = login(client, name)
    payload = dict(patient_name="Synthetic", age=35, sex="female")

    def submit(key):
        return client.post(
            PREFIX + "/portal/registrations",
            headers=patient,
            json=dict(payload, registration_id=key),
        )

    first, second = str(uuid4()), str(uuid4())
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(submit, [first, second, first]))
    assert sorted(r.status_code for r in responses) == [200, 201, 201]
    a, b, retry = [r.json() for r in responses]
    assert a["id"] == retry["id"] != b["id"]
    assert a["token"] == retry["token"] != b["token"]

    def path(v):
        return PREFIX + "/visits/" + v["id"]

    def details(v):
        return client.get(path(v) + "/nurse-intake", headers=nurse).json()

    update = dict(
        payload,
        expected_revision=details(a)["revision_no"],
        conditions="Synthetic condition",
        medications="Synthetic medication",
        medical_history="Synthetic history",
        observations="Verified",
    )
    client.put(path(a) + "/nurse-intake", headers=nurse, json=update).raise_for_status()
    assert details(a)["registration"]["nurse_correction"]["medical_history"] == "Synthetic history"
    assert not details(b)["registration"].get("nurse_correction")
    r = client.post(
        path(b) + "/portal-report",
        headers=patient,
        json=dict(
            request_id=str(uuid4()),
            input_mode="text",
            confirmed_text="Breathing difficulty",
            context=dict(additional_symptoms="Severe breathing difficulty"),
            vitals=[
                dict(
                    vital_name="SpO2",
                    raw_value="85",
                    unit_text="%",
                    measured_at=datetime.now(UTC).isoformat(),
                )
            ],
        ),
    )
    r.raise_for_status()
    assert any(x["outcome"] == "emergency" for x in details(b)["assessments"])
    assert not details(a)["assessments"]

    operator = login(client, "demo_operator")
    before = client.get(PREFIX + "/me/visits", headers=patient).json()
    comparison = client.post(
        PREFIX + "/simulations/compare",
        headers=operator,
        json=dict(
            fixture_code="demo_day", doctor_counts=[3, 1], seed=42, department_queues=True, surge=2
        ),
    )
    comparison.raise_for_status()
    queues = comparison.json()["departments"]
    assert len(queues) == 12 and len({r["department"] for r in queues}) == 3
    assert all(0 <= r["available"] <= r["doctors"] for r in queues)
    assert max(r["queue"] for r in queues) > 0
    assert client.get(PREFIX + "/me/visits", headers=patient).json() == before
