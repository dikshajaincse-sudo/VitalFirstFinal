import json
from collections import Counter
from datetime import UTC, datetime, time
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from . import clinical
from .auth import now
from .errors import conflict, invalid, missing
from .h1_intake import intake, message, route
from .model import FEATURES, ModelJob, configured
from .portal import PortalService
from .safety import ABSTENTION
from .schemas import Assignment, Input, Revision, Text
from .simulation import FIXTURES, compare
from .visits import REVIEWABLE, TERMINAL, fields, queue_order


class AlertAction(Revision):
    action: Literal["acknowledge", "handover", "start_review"]
    note: Text | None = None


class DepartmentInput(Input):
    department_id: UUID


class DoctorAction(Revision):
    follow_up: Text | None = None
    action: Literal["start", "complete", "note", "reassess", "transfer"]
    reason: Text | None = None
    department_id: UUID | None = None


class Workflow:
    def __init__(self, visits):
        self.visits = visits
        self.repo = visits.repo

    def alert_action(self, user, visit, alert_id, body):
        self.visits.check_revision(visit, body.expected_revision)
        alert = self.repo.one("alerts", id=alert_id, visit_id=visit["id"])
        if not alert or alert["resolved_at"]:
            raise missing("Open alert not found.")
        if body.action == "acknowledge":
            if alert["acknowledged_at"]:
                return fields(visit, "revision_no", "visit_state")
            updates = {"acknowledged_at": now(), "acknowledged_by": user["id"]}
            reason = "Staff acknowledged the alert."
        elif body.action == "start_review":
            if not alert["acknowledged_at"]:
                raise invalid("Acknowledge this alert before starting review.")
            if any(
                a["id"] == alert_id and a["review_started_at"]
                for a in self.visits.open_alerts(visit["id"])
            ):
                return fields(visit, "revision_no", "visit_state")
            current = self.visits.change(visit)
            self.visits.audit(
                current,
                user,
                "alert_start_review",
                "Staff started clinical review.",
                details={"alert_id": str(alert_id)},
            )
            return fields(current, "revision_no", "visit_state")
        else:
            if alert["alert_kind"] != "emergency" or not alert["acknowledged_at"] or not body.note:
                raise invalid("Acknowledge the emergency and enter a handover note first.")
            if alert["handed_over_at"]:
                return fields(visit, "revision_no", "visit_state")
            updates = {
                "handed_over_at": now(),
                "handed_over_by": user["id"],
                "handover_note": body.note,
            }
            reason = body.note
        self.repo.update("alerts", {"id": alert_id}, **updates)
        current = self.visits.change(visit)
        self.visits.audit(
            current, user, "alert_" + body.action, reason, details={"alert_id": str(alert_id)}
        )
        return fields(current, "revision_no", "visit_state")

    def initiate(self, user, visit, body, *, evidence_only=False):
        self.visits.check_revision(visit, body.expected_revision)
        if evidence_only:
            if visit["visit_state"] in TERMINAL or not configured():
                raise conflict("Active visit and configured AI required.")
        elif visit["visit_state"] not in REVIEWABLE or self.visits.has_emergency(visit):
            raise conflict(
                "This visit needs staff assessment before requesting a model recommendation."
            )
        if visit["assessment_pending"]:
            return fields(visit, "revision_no", "visit_state")
        reports = self.repo.table("reports")
        candidates = self.repo.rows(
            select(reports)
            .where(reports.c.visit_id == visit["id"], reports.c.confirmed_text.is_not(None))
            .order_by(reports.c.reported_at.desc(), reports.c.id)
            .limit(1)
        )
        details = PortalService(self.visits).nurse_details(visit)
        readings = {}
        verified = []
        seen = set()
        for report in details["reports"]:
            for vital in report["vitals"]:
                name = vital["vital_name"]
                if name in seen:
                    continue
                seen.add(name)
                if not vital["verified_at"]:
                    verified.append(vital)
                    if vital["validation_state"] == "valid":
                        readings[name] = vital["raw_value"]
                else:
                    readings[name] = vital["verified_value"]
                    verified.append(
                        dict(
                            vital_name=name,
                            raw_value=vital["verified_value"],
                            unit_text=vital["verified_unit"],
                            measured_at=vital["verified_measured_at"],
                        )
                    )
        context = next(
            (
                r["context"]
                for r in details["reports"]
                if candidates and r["id"] == candidates[0]["id"]
            ),
            None,
        )
        row, rule = intake(
            details["registration"],
            candidates[0]["confirmed_text"] if candidates else "",
            verified,
            self.visits.safety_context(visit["id"], context),
        )
        if evidence_only:
            if not details["reports"] or not (row["chief_complaint"] or readings):
                raise conflict("Record a complaint or valid vital signs first.")
            # Vitals-only updates belong to the latest report, even if the text is older.
            self.visits.enqueue(ModelJob(
                visit["id"], details["reports"][0]["id"], visit["revision_no"],
                row["chief_complaint"], (), row, advisory=True,
            ))
            return dict(fields(visit, "revision_no", "visit_state"), assessment_status="requested")
        if rule.urgent:
            current = self.visits.change(
                visit,
                assessment_pending=False,
                visit_state="emergency",
                review_due_at=None,
                department_id=route(self.repo) or visit["department_id"],
            )
            self.visits.alert(
                current, "emergency", message(rule), source="safety_rule", rule_code="H1_VERIFIED"
            )
            return dict(
                fields(current, "revision_no", "visit_state"), assessment_status="emergency"
            )
        pending = bool(
            candidates and configured() and not row.get("age_conflict") and row and rule.assessable
        )
        current = self.visits.change(
            visit,
            assessment_pending=pending,
            visit_state="review" if visit["visit_state"] != "waiting" else "waiting",
        )
        reason = "Model recommendation requested." if pending else ABSTENTION
        if pending:
            self.visits.enqueue(
                ModelJob(
                    visit["id"],
                    details["reports"][0]["id"],
                    current["revision_no"],
                    row["chief_complaint"],
                    tuple((name, float(readings[name])) for name in FEATURES if name in readings),
                    row,
                )
            )
        else:
            if visit["visit_state"] == "waiting":
                current = self.visits.change(
                    current, visit_state="review", assessment_pending=False
                )
            self.visits.alert(current, "review", reason)
            if candidates:
                self.repo.insert(
                    "assessments",
                    report_id=candidates[0]["id"],
                    source_kind="rules",
                    abstained=True,
                    outcome="review",
                    reason=reason,
                    based_on_revision=current["revision_no"],
                    assessed_at=now(),
                )
        self.visits.audit(current, user, "assessment_requested", reason)
        return dict(
            fields(current, "revision_no", "visit_state"),
            assessment_status="pending" if pending else "abstained",
        )

    def doctor_department(self, user, department_id=None):
        doctor = self.repo.one("doctors", account_id=user["id"])
        if not doctor or (department_id and department_id != doctor["department_id"]):
            raise missing("Department unavailable for this account.")
        return doctor["department_id"]

    def department_dashboard(self, user, department_id):
        department_id = self.doctor_department(user, department_id)
        department = self.repo.one("departments", id=department_id)
        visits = self.repo.table("visits")
        rows = self.repo.rows(
            select(visits)
            .where(visits.c.department_id == department_id)
            .order_by(*queue_order(visits))
        )
        queue = []
        emergency = []
        completed = []
        for row in rows:
            restricted = fields(row, "token", "visit_state", "arrived_at", "priority_level")
            if row["visit_state"] == "waiting" and row["priority_level"] > 1:
                queue.append(restricted)
            elif row["visit_state"] == "emergency":
                emergency.append(restricted)
            elif row["visit_state"] == "completed":
                completed.append(row)
        ids = [row["id"] for row in completed]
        events = first_events(self.repo, ids, ("consultation_started", "doctor_assigned"))
        assigned = self.repo.one("active_assignments", doctor_id=user["id"])
        return {
            "signals": clinical.department_signals(self.repo, department_id),
            "on_break": str(user["id"]) in clinical.breaks(self.repo),
            "departments": [dict(department)],
            "waiting": queue,
            "emergency": emergency,
            "priority_waiting": sum(row["priority_level"] == 2 for row in queue),
            "completed": len(completed),
            "average_wait_minutes": minutes_to_event(
                completed, events, ("consultation_started", "doctor_assigned")
            ),
            "workload": sum(row["visit_state"] not in TERMINAL for row in rows),
            "doctors": self.visits.doctors(department_id),
            "assignment": dict(assigned) if assigned else None,
        }

    def call_next(self, user, body):
        department_id = self.doctor_department(user, body.department_id)
        visits = self.repo.table("visits")
        if self.repo.rows(
            select(visits.c.id)
            .where(visits.c.department_id == department_id, visits.c.visit_state == "emergency")
            .limit(1)
        ):
            raise conflict("Emergency awaiting nurse allocation. Review the fast lane first.")
        row = (
            self.repo.connection.execute(
                select(visits)
                .where(
                    visits.c.department_id == department_id,
                    visits.c.visit_state == "waiting",
                    visits.c.priority_level > 1,
                )
                .order_by(*queue_order(visits))
                .with_for_update()
                .limit(1)
            )
            .mappings()
            .first()
        )
        if not row:
            raise conflict("There are no routine patients available to call.")
        if self.visits.has_emergency(row):
            raise conflict("The first visit needs immediate staff review.")
        result = self.visits.assign(
            user,
            row,
            Assignment(
                expected_revision=row["revision_no"],
                department_id=department_id,
                doctor_id=user["id"],
                reason="Department doctor called the next patient.",
            ),
        )
        self.repo.update("active_assignments", {"visit_id": row["id"]}, called_at=now())
        self.visits.audit(
            row, user, "patient_called", "Doctor called the patient to the department."
        )
        return result

    def doctor_details(self, user, visit):
        assigned = self.repo.one("active_assignments", visit_id=visit["id"], doctor_id=user["id"])
        if not assigned:
            raise missing()
        details = PortalService(self.visits).nurse_details(visit)
        registration = details["registration"]
        if registration:
            registration.pop("contact", None)
            correction = registration.get("nurse_correction")
            if correction:
                registration["nurse_correction"] = {
                    key: value for key, value in correction.items() if key != "contact"
                }
        alerts = self.visits.open_alerts(visit["id"])
        return {
            **details,
            "timeline": clinical.timeline(self.visits, visit["id"]),
            "assignment": dict(assigned),
            "notes": [
                fields(row, "reason", "event_at")
                for row in self.visits.history(visit["id"], 25, 0, ("consultation_note",))
            ],
            "safety_alerts": [a for a in alerts if a["alert_kind"] == "emergency"],
            "open_alerts": alerts,
        }

    def doctor_action(self, user, visit, body):
        self.visits.check_revision(visit, body.expected_revision)
        assigned = self.repo.one("active_assignments", visit_id=visit["id"], doctor_id=user["id"])
        if not assigned or visit["visit_state"] != "consulting":
            raise missing()
        action = body.action
        called = not assigned["started_at"]
        if action == "complete":
            if called:
                raise conflict("Start the consultation before completing it.")
            return self.visits.close(user, visit, body, complete=True)
        if action == "start":
            if not called:
                raise conflict("Consultation already started.")
            self.repo.update("active_assignments", {"visit_id": visit["id"]}, started_at=now())
            current = self.visits.change(visit)
            self.visits.audit(current, user, "consultation_started", "Doctor started consultation.")
        elif not body.reason:
            raise invalid("Enter a note or reason.")
        elif action == "transfer":
            return self.transfer(user, visit, assigned, body)
        else:
            current = self.visits.change(visit)
            event = "consultation_note" if action == "note" else "doctor_reassessment"
            self.visits.audit(
                current,
                user,
                event,
                body.reason,
                details={"follow_up": body.follow_up}
                if action == "note" and body.follow_up
                else {},
            )
            if action == "reassess":
                self.visits.alert(
                    current,
                    "review",
                    "Doctor requested reassessment.",
                    source="doctor_reassessment",
                )
        return fields(current, "visit_state", "revision_no")

    def transfer(self, user, visit, assigned, body):
        target = body.department_id
        if not target or target == visit["department_id"]:
            raise invalid("Select a different department.")
        if not self.repo.one("departments", id=target):
            raise missing("Department not found.")
        if visit["priority_level"] in (1, 2) or self.visits.has_emergency(visit):
            emergency_department = route(self.repo)
            if emergency_department and target != emergency_department:
                raise conflict("Emergency patients must remain with Emergency/Casualty.")
        self.repo.one("doctors", account_id=assigned["doctor_id"], lock=True)
        self.repo.delete("active_assignments", visit_id=visit["id"])
        self.visits.notify("assignments", assigned["doctor_id"])
        self.visits.notify("staffing", None)
        emergency = self.visits.has_emergency(visit) or visit["priority_level"] == 1
        decision = self.visits.history(visit["id"], 1, 0, ("triage_confirmed", "nurse_override"))
        state = "emergency" if emergency else "waiting" if decision else "review"
        current = self.visits.change(
            visit,
            department_id=target,
            visit_state=state,
            review_due_at=None if emergency else self.visits.deadline(visit["priority_level"]),
        )
        self.visits.audit(
            current,
            user,
            "department_transferred",
            body.reason,
            details={"department_id": str(target)},
        )
        if state == "review":
            self.visits.alert(current, "review", "Confirm triage for the receiving department.")
        return fields(current, "visit_state", "revision_no")


def first_events(repo, ids, kinds):
    if not ids:
        return {}
    table = repo.table("audit_events")
    events = {}
    for row in repo.rows(
        select(table.c.visit_id, table.c.event_kind, table.c.event_at)
        .where(table.c.visit_id.in_(ids), table.c.event_kind.in_(kinds))
        .order_by(table.c.event_at)
    ):
        events.setdefault((row["visit_id"], row["event_kind"]), row["event_at"])
    return events


def minutes_to_event(rows, events, kinds):
    values = []
    for row in rows:
        stamps = [events[(row["id"], kind)] for kind in kinds if (row["id"], kind) in events]
        stamp = min(stamps, default=None)
        if stamp and stamp >= row["arrived_at"]:
            values.append((stamp - row["arrived_at"]).total_seconds() / 60)
    return round(sum(values) / len(values), 1) if values else None


@lru_cache(maxsize=1)
def evaluation():
    report = Path(__file__).resolve().parents[2] / "docs/h1-validation.json"
    if report.is_file():
        return json.loads(report.read_text(encoding="utf8"))["combined"]
    return None


def analytics(repo, department_id, start, end):
    if start and end and start > end:
        raise invalid("The start date must be on or before the end date.")
    visits = repo.table("visits")
    if department_id and not repo.one("departments", id=department_id):
        raise missing("Department not found.")
    query = select(visits)
    if department_id:
        query = query.where(visits.c.department_id == department_id)
    if start:
        query = query.where(visits.c.arrived_at >= datetime.combine(start, time.min, UTC))
    if end:
        query = query.where(visits.c.arrived_at <= datetime.combine(end, time.max, UTC))
    rows = repo.rows(query)
    ids = [row["id"] for row in rows]
    kinds = (
        "consultation_started",
        "doctor_assigned",
        "patient_called",
        "triage_confirmed",
        "nurse_override",
    )
    events = first_events(repo, ids, kinds)
    for visit_id in ids:
        if (visit_id, "patient_called") in events:
            events.pop((visit_id, "doctor_assigned"), None)
    alerts = repo.table("alerts")
    assessments = repo.table("assessments")
    reports = repo.table("reports")
    urgent = repo.rows(
        select(alerts).where(alerts.c.visit_id.in_(ids), alerts.c.alert_kind == "emergency")
    )
    model_results = repo.rows(
        select(assessments.c.abstained, assessments.c.source_kind)
        .join(reports, assessments.c.report_id == reports.c.id)
        .where(
            reports.c.visit_id.in_(ids),
            (assessments.c.source_kind == "model") | assessments.c.abstained,
        )
    )
    departments = repo.rows(repo.table("departments").select())
    counts = Counter(row["department_id"] for row in rows)
    active = Counter(row["department_id"] for row in rows if row["visit_state"] not in TERMINAL)
    emergency_count = len({row["visit_id"] for row in urgent})
    return {
        "registrations": len(rows),
        "unique_patients": len({row["patient_id"] for row in rows}),
        "triage": dict(Counter(str(row["priority_level"] or "Unscored") for row in rows)),
        "emergency_cases": emergency_count,
        "emergency_detection_rate": emergency_count / len(rows) if rows else None,
        "average_wait_minutes": minutes_to_event(
            rows, events, ("consultation_started", "doctor_assigned")
        ),
        "average_assessment_minutes": minutes_to_event(
            rows, events, ("triage_confirmed", "nurse_override")
        ),
        "abstention_rate": sum(row["abstained"] for row in model_results) / len(model_results)
        if model_results
        else None,
        "rule_escalations": sum(
            bool(row["rule_code"] and row["source"] != "nurse_confirmation") for row in urgent
        ),
        "safety_overrides": sum(
            row["event_kind"] == "safety_override"
            for row in repo.rows(
                repo.matching("audit_events").where(
                    repo.table("audit_events").c.visit_id.in_(ids),
                    repo.table("audit_events").c.event_kind == "safety_override",
                )
            )
        ),
        "departments": [
            dict(dept, registrations=counts[dept["id"]], active=active[dept["id"]])
            for dept in departments
        ],
        "unassigned": counts[None],
        "evaluation": None,
        "h1_evaluation": evaluation(),
        "simulation": compare(
            "h1_validation" if "h1_validation" in FIXTURES else "demo_day", (2, 1), 42
        )["results"],
    }
