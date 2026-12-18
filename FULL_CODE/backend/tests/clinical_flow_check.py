"""Run from backend with .venv/Scripts/python.exe -B tests/clinical_flow_check.py."""

import os
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from fastapi.testclient import TestClient


def run():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    url = dotenv_values(".env")["DATABASE_URL"]
    name = "vf_flow_" + uuid4().hex[:12]
    base = url.rsplit("/", 1)[0]
    with psycopg.connect(base.replace("+psycopg", "") + "/template1", autocommit=True) as conn:
        conn.execute("CREATE DATABASE " + name)
    print("Isolated database", name)
    pwd = secrets.token_urlsafe(24)
    os.environ.update(
        DATABASE_URL=base + "/" + name,
        TEST_DATABASE_URL=base + "/" + name,
        HF_HUB_OFFLINE="1",
        ADMIN_LOGIN="check_admin",
        ADMIN_PASSWORD=pwd,
        REVIEW_MINUTES="4,6,8,10,12",
        UNSCORED_REVIEW_MINUTES="9",
    )
    for cmd in (["alembic", "upgrade", "head"], ["app.h1_intake"], ["app.admin"]):
        subprocess.run([sys.executable, "-B", "-m", *cmd], check=True)
    from app.db import Repository, engine
    from app.main import app
    from app.seed import seed

    with engine().begin() as conn:
        assert conn.exec_driver_sql("select current_database()").scalar() == name
        seed(Repository(conn), pwd)
    with (
        TestClient(app) as client,
        psycopg.connect(base.replace("+psycopg", "") + "/" + name, autocommit=True) as db,
    ):

        def call(h, path, method=None, status=None, **body):
            r = client.request(
                method or ("POST" if body else "GET"),
                "/api/v1" + path,
                headers=h,
                json=body or None,
            )
            if status is not None:
                assert r.status_code == status, (path, r.status_code)
                return
            assert r.is_success, (path, r.status_code, r.text[:200])
            return r.json() if r.content else None

        def login(user):
            return {
                "Authorization": "Bearer "
                + call({}, "/auth/login", login_name=user, password=pwd)["session_token"]
            }

        assert call({}, "/health")["models"] == "ready"
        admin = login("check_admin")
        nurse = login("demo_nurse")
        patient = login("demo_patient_b")
        deps = {r["department_name"]: r["id"] for r in call(nurse, "/departments")["items"]}

        def create_doctor(login_name, dept):
            key = call(
                admin,
                "/admin/accounts",
                login_name=login_name,
                password=pwd,
                full_name="Test " + login_name,
                role_code="doctor",
                enabled=True,
                contact="",
                department_id=dept,
                specialty="Test specialty",
            )["id"]
            call(nurse, "/doctors/" + key + "/duty", "PATCH", on_duty=True)
            assert any(
                x["account_id"] == key and x["available"] and x["specialty"] == "Test specialty"
                for x in call(nurse, "/doctors?department_id=" + dept)["items"]
            )
            return key, login(login_name)

        def report(complaint, spo=None):
            readings = (
                []
                if not spo
                else [
                    dict(
                        vital_name="SpO2",
                        raw_value=spo,
                        unit_text="%",
                        measured_at=datetime.now(UTC).isoformat(),
                    )
                ]
            )
            call(
                patient,
                path + "/portal-report",
                request_id=str(uuid4()),
                input_mode="text",
                confirmed_text=complaint,
                vitals=readings,
                context=dict(conditions="Hypertension", medications="Synthetic medication"),
            )
            for _ in range(200):
                result = call(nurse, path + "/nurse-intake")
                if result.get("raw_ai"):
                    return result
                time.sleep(0.2)
            raise AssertionError("Missing trained model output")

        def register():
            return call(
                patient,
                "/portal/registrations",
                registration_id=str(uuid4()),
                patient_name="Fictional example",
                age=29,
                sex="female",
            )["id"]

        def assign(key, dept, status=None):
            rev = call(nurse, path + "/nurse-intake")["revision_no"]
            return call(
                nurse,
                path + "/assignment",
                status=status,
                expected_revision=rev,
                department_id=dept,
                doctor_id=key,
                reason="Clinical handoff",
            )

        v = register()
        path = "/visits/" + v
        info = report("I need a refill of my blood pressure tablets", "98")
        raw = info["raw_ai"]
        print("Routine", raw)
        assert not raw["flags"], raw
        assert 1 <= raw["level"] <= 5 and 0 <= raw["confidence"] <= 1 and raw["department"] in deps
        dept = info["assessments"][0]["recommended_department"]
        clock = call(nurse, path + "/assessment-clock", "POST")
        assert clock["started_at"] == call(nurse, path + "/assessment-clock", "POST")["started_at"]
        call(
            nurse,
            path + "/triage-confirmation",
            priority_level=4,
            department_id=dept,
            expected_revision=info["revision_no"],
            reason="Clinical review",
        )
        finished = call(nurse, path + "/assessment-clock", "POST")
        assert finished == call(nurse, path + "/assessment-clock", "POST")
        assert finished["within_target"] and finished["seconds"] >= 0
        assert db.execute(
            "select count(*) from opd.audit_events where visit_id=%s and event_kind='review_clock_finished'",
            (v,),
        ).fetchone()[0] == 1
        assert (datetime.fromisoformat(finished["completed_at"]) -
                datetime.fromisoformat(finished["started_at"])).total_seconds() == finished["seconds"]
        stats = call(admin, "/admin")["assessments"]
        assert stats["total"] == stats["timely"] == 1, stats
        print("Timer", finished["seconds"])
        key, doctor = create_doctor("routine_doc", dept)
        assign(key, dept)
        assign(key, dept, 409)
        chart = call(doctor, "/doctor" + path + "/assessment")
        assert (
            chart["raw_ai"] == raw
            and chart["confirmed"]["new_level"] == 4
            and "Synthetic medication" in str(chart)
        )
        assert (
            str(
                db.execute(
                    "select doctor_id from opd.active_assignments where visit_id=%s", (v,)
                ).fetchone()[0]
            )
            == key
        )
        for action in ("start", "complete"):
            rev = call(nurse, path + "/nurse-intake")["revision_no"]
            call(doctor, "/doctor" + path + "/actions", action=action, expected_revision=rev)
        assert db.execute(
            "select completed_at from opd.visits where id=%s and visit_state='completed'", (v,)
        ).fetchone()[0]
        print("PASS routine, new doctor, handoff, completion")
        v = register()
        path = "/visits/" + v
        ed = deps["Emergency/Casualty"]
        info = report("Severe breathing difficulty", "82")
        print("Emergency", info["raw_ai"], ascii(info["safety_alert"]))
        assert info["assessments"][0]["suggested_level"] == 1
        assert info["safety_alert"] and info["current_department"] == "Emergency/Casualty"
        assert not info["confirmed"] and info["urgent_limit"] == 1
        assert "SpO₂ 82" in info["safety_alert"]["reason"]
        assert info["raw_ai"]["level"] != info["urgent_limit"]
        opened = call(nurse, path + "/assessment-clock", "POST")
        alert_id = next(a["id"] for a in call(nurse, "/alerts?visit_id=" + v)["items"]
                        if a["alert_kind"] == "emergency")
        for action in ("acknowledge", "handover"):
            call(nurse, path + "/alerts/" + alert_id + "/staff-action", action=action,
                 note="Fictional staff handoff", expected_revision=info["revision_no"])
            info = call(nurse, path + "/nurse-intake")
        running = call(nurse, path + "/assessment-clock", "POST")
        assert running["started_at"] == opened["started_at"] and not running.get("completed_at")
        if os.getenv("CHECK_REAL_OVERDUE") == "1":
            time.sleep(61)
            assert not call(nurse, path + "/nurse-intake")["confirmed"]
            assert not call(nurse, path + "/assessment-clock", "POST").get("completed_at")
        for unsafe in (4, 2):
            call(nurse, path + "/triage-confirmation", status=409,
                 expected_revision=info["revision_no"], priority_level=unsafe,
                 department_id=dept, reason="Unsafe downgrade test")
        ticket = call(nurse, "/auth/socket-ticket", "POST")["ticket"]
        with client.websocket_connect("/api/v1/live", headers={"origin": "http://localhost:5173"}) as socket:
            socket.send_json({"type": "authenticate", "ticket": ticket})
            assert socket.receive_json()["type"] == "ready"
            result = call(nurse, path + "/triage-confirmation",
                          expected_revision=info["revision_no"], priority_level=1,
                          department_id=ed, reason="Reviewed severe hypoxia")
            event = socket.receive_json()
            assert event["visit_id"] == v and event["revision_no"] == result["revision_no"], event
        stopped = call(nurse, path + "/assessment-clock", "POST")
        assert stopped == call(nurse, path + "/assessment-clock", "POST")
        stats = call(admin, "/admin")["assessments"]
        assert stats["total"] == 2 and stats["timely"] == 1 + int(stopped["within_target"])
        assert abs(float(stats["mean_seconds"]) - (finished["seconds"] + stopped["seconds"]) / 2) <= .051
        if os.getenv("CHECK_REAL_OVERDUE") == "1":
            assert not stopped["within_target"] and stopped["seconds"] > 60
        print("PASS socket, handover, persistence and admin timing", stopped["seconds"], stats)
        reviewed = call(nurse, path + "/nurse-intake")
        assert reviewed["raw_ai"] == info["raw_ai"]
        assert reviewed["confirmed"]["new_level"] == 1
        assert reviewed["confirmed"]["reason"] == "Reviewed severe hypoxia"
        assert reviewed["safety_alert"] == info["safety_alert"]
        assert any(x["id"] == v for x in call(nurse, "/queue")["emergency"])
        print("PASS human confirmation, unchanged AI, emergency protection and downgrade rejection")
        # Simulate a vitals-only report recorded while inference was unavailable.
        from unittest.mock import patch
        with patch.dict(os.environ, MODEL_MANIFEST="missing-test-manifest.json"):
            call(nurse, path + "/reports", request_id=str(uuid4()), input_mode="vitals",
                 vitals=[dict(vital_name="SpO2", raw_value="82", unit_text="%",
                              measured_at=datetime.now(UTC).isoformat())])
        before = call(nurse, path + "/nurse-intake")
        assert before["safety_alert"] and not before["raw_ai"]
        call(nurse, path + "/model-review?evidence_only=true",
             expected_revision=before["revision_no"])
        for _ in range(100):
            after = call(nurse, path + "/nurse-intake")
            if after["raw_ai"]:
                break
            time.sleep(0.2)
        assert after["raw_ai"] and after["revision_no"] == before["revision_no"]
        assert after["safety_alert"] == before["safety_alert"]
        print("PASS emergency without ML and raw evidence recovery", after["raw_ai"])
        info = report("Still feeling unwell")
        assert info["safety_alert"] and info["assessments"][0]["outcome"] == "emergency"
        assert not call(nurse, "/doctors?available=true&department_id=" + ed)["items"]
        assert any(x["id"] == v for x in call(nurse, "/queue")["emergency"])
        assert (
            db.execute(
                "select count(*) from opd.alerts where visit_id=%s and alert_kind='emergency' and resolved_at is null",
                (v,),
            ).fetchone()[0]
            == 1
        )
        assign(key, dept, 409)
        key, ed_doc = create_doctor("ed_doc", ed)
        assign(key, ed)
        assert call(ed_doc, "/doctor" + path + "/assessment")["safety_alert"]
        call(doctor, "/doctor" + path + "/assessment", status=404)
        assert (
            str(
                db.execute(
                    "select doctor_id from opd.active_assignments where visit_id=%s", (v,)
                ).fetchone()[0]
            )
            == key
        )
        print("PASS no doctor queued with alert, emergency assignment and access control")
        def chart_now():
            return call(ed_doc, "/doctor" + path + "/assessment")

        def act(action, status=None, **extra):
            call(ed_doc, "/doctor" + path + "/actions", action=action, status=status,
                 expected_revision=chart_now()["revision_no"], **extra)

        def resolve_alert(actor, alert, status=None, reason="Reviewed and addressed in consultation"):
            call(actor, path + "/alerts/" + alert["id"] + "/resolve", status=status,
                 expected_revision=alert["revision_no"], reason=reason,
                 **({"next_state": "consulting"} if alert["alert_kind"] == "emergency" else {}))

        emergency = chart_now()["safety_alerts"][0]
        resolve_alert(ed_doc, emergency, 409)
        act("start")
        act("reassess", reason="Check updated observations")
        act("complete", 409)
        alerts = chart_now()["open_alerts"]
        assert {"review", "emergency"} <= {a["alert_kind"] for a in alerts}
        resolve_alert(doctor, alerts[0], 404)
        resolve_alert(ed_doc, alerts[0], 422, "   ")
        for _ in alerts:
            act("complete", 409)
            alert = chart_now()["open_alerts"][0]
            resolve_alert(ed_doc, alert)
            assert db.execute(
                "select 1 from opd.audit_events where visit_id=%s and actor_id=%s "
                "and event_kind='alert_resolved' and details->>'alert_id'=%s and reason=%s",
                (v, key, alert["id"], "Reviewed and addressed in consultation"),
            ).fetchone()
        assert not chart_now()["open_alerts"]
        act("complete")
        assert db.execute(
            "select 1 from opd.visits where id=%s and completed_at is not null "
            "and not exists(select 1 from opd.active_assignments where visit_id=%s)", (v, v)
        ).fetchone()
        assert any(x["account_id"] == key for x in
                   call(nurse, "/doctors?available=true&department_id=" + ed)["items"])
        assert all(x["id"] != v for x in call(nurse, "/queue")["emergency"])
        print("PASS doctor alert permissions, audit, completion, slot release and queue removal")

        v = register()
        path = "/visits/" + v
        with patch.dict(os.environ, MODEL_MANIFEST="missing-test-manifest.json"):
            call(patient, path + "/portal-report", request_id=str(uuid4()), input_mode="text",
                 confirmed_text="Routine visit", context={"pregnant": "Y"})
            call(nurse, path + "/reports", request_id=str(uuid4()), input_mode="vitals",
                 vitals=[dict(vital_name="blood_pressure", raw_value="160/95", unit_text="mmHg",
                              measured_at=datetime.now(UTC).isoformat())])
            info = call(nurse, path + "/nurse-intake")
            assert info["urgent_limit"] == 2 and "160 mmHg" in info["safety_alert"]["reason"]
            print("PASS pregnancy context on vitals-only report without inference")


if __name__ == "__main__":
    run()
