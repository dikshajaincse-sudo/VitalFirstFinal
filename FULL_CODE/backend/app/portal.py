from collections import defaultdict
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints
from sqlalchemy import select

from .auth import now
from .errors import conflict, invalid, missing
from .h1_intake import intake, message, route
from .safety import reading_state
from .schemas import Input, Override, Reading, Register, Report, Revision, Text
from .visits import REVIEWABLE, TERMINAL, fields

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Contact = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=32, pattern=r"^\+?[0-9][0-9 ()-]+$"
    ),
]


class PortalRegistration(Register):
    patient_name: Name
    age: Annotated[int, Field(strict=True, ge=0, le=130)]
    sex: Literal["female", "male", "intersex", "not_disclosed"]
    contact: Contact | None = None
    caregiver_name: Name | None = None


class ReportContext(Input):
    age_months: int | None = Field(default=None, ge=0, le=23)
    pregnant: Literal["Y", "N", "unknown"] | None = None
    arrival_mode: Literal["walk-in", "ambulance-referred", "brought by family"] | None = None
    duration: Text | None = None
    conditions: Text | None = None
    medications: Text | None = None
    medical_history: Text | None = None
    additional_symptoms: Text | None = None
    allergies: Text | None = None


class PortalReport(Report):
    context: ReportContext | None = None


class WalkIn(Input):
    registration: PortalRegistration
    report: PortalReport


class ReassessmentRequest(Input):
    request_id: UUID


class Verification(Reading, Revision):
    reason: Text


class TriageConfirmation(Override):
    department_id: UUID | None = None


class IntakeCorrection(Revision):
    patient_name: Name
    age: Annotated[int, Field(strict=True, ge=0, le=130)]
    sex: Literal["female", "male", "intersex", "not_disclosed"]
    contact: Contact | None = None
    observations: Text
    conditions: Text | None = None
    medications: Text | None = None
    medical_history: Text | None = None


class PortalService:
    def __init__(self, visits):
        self.visits = visits
        self.repo = visits.repo

    def register(self, user, body, *, walk_in=False):
        registration = Register.model_validate(
            body.model_dump(
                include={"registration_id", "patient_id"},
                exclude_unset=True,
            )
        )
        summary, created = self.visits.register(user, registration, walk_in=walk_in)
        visit_id = summary["id"]
        details = body.model_dump(exclude={"registration_id", "patient_id"})
        previous = self.repo.one("visit_registration_details", visit_id=visit_id)
        if previous and any(previous[key] != value for key, value in details.items()):
            raise conflict(
                "This registration was already saved with different details.", "REQUEST_CONFLICT"
            )
        if not previous:
            self.repo.insert("visit_registration_details", visit_id=visit_id, **details)
        return summary, created

    def confirmed_department(self, visit):
        if not visit["department_id"]:
            return None
        events = self.visits.history(
            visit["id"], 1, 0, ("triage_confirmed", "doctor_assigned", "department_transferred")
        )
        if not events or events[0]["details"].get("department_id") != str(visit["department_id"]):
            return None
        return self.repo.one("departments", id=visit["department_id"])

    def patient_tracking(self, user, visit, *, include_position=True):
        department = self.confirmed_department(visit)
        position = None
        if include_position and department and visit["visit_state"] == "waiting":
            position = next(
                (
                    index
                    for index, item in enumerate(self.visits.ordered_waiting(department["id"]))
                    if item["id"] == visit["id"]
                ),
                None,
            )
        status = visit["visit_state"]
        assignment = self.repo.one("active_assignments", visit_id=visit["id"])
        latest_change = self.visits.history(
            visit["id"], 1, 0, ("nurse_override", "triage_confirmed")
        )
        change = latest_change[0] if latest_change else None
        requests = self.repo.table("reassessment_requests")
        latest_request = self.repo.rows(
            select(requests)
            .where(requests.c.visit_id == visit["id"])
            .order_by(requests.c.revision_no.desc(), requests.c.requested_at.desc().nulls_last())
            .limit(1)
        )
        request_alert = (
            self.repo.one("alerts", id=latest_request[0]["alert_id"])
            if latest_request and latest_request[0]["alert_id"]
            else None
        )
        return {
            **self.visits.summary(visit),
            "follow_up_questions": self.visits.questions(visit["id"]),
            "patient_id": user["id"],
            "department_name": department["department_name"] if department else None,
            "patients_ahead": position,
            "completed_at": visit["completed_at"],
            "has_urgent_review": self.visits.has_emergency(visit) or status == "emergency",
            "assessment_status": (
                "pending"
                if visit["assessment_pending"]
                else "awaiting_nurse"
                if status in ("intake", "review")
                else "confirmed"
                if status in ("waiting", "consulting", "completed")
                else "closed"
            ),
            "consultation_phase": "called"
            if assignment and assignment["called_at"] and not assignment["started_at"]
            else None,
            "priority_changed_at": change["event_at"]
            if change
            and change["old_level"] is not None
            and change["old_level"] != change["new_level"]
            else None,
            "reassessment_status": (
                "resolved"
                if request_alert["resolved_at"]
                else "acknowledged"
                if request_alert["acknowledged_at"]
                else "received"
            )
            if request_alert
            else None,
            "reassessment_pending": any(
                alert["reason"] == "Patient requested reassessment."
                for alert in self.visits.open_alerts(visit["id"], "review")
            ),
        }

    def history(self, user, limit, offset):
        page = self.visits.own_visits(user, "all", limit, offset)
        for item in page["items"]:
            visit = self.repo.one("visits", id=item["id"])
            dept = self.confirmed_department(visit)
            item["completed_at"] = visit["completed_at"]
            if visit["completed_at"]:
                # Never send internal observations or assessment notes to the portal.
                notes = self.visits.history(visit["id"], None, 0, ("consultation_note",))
                item["follow_up"] = next(
                    (
                        note["details"]["follow_up"]
                        for note in notes
                        if (note["details"] or {}).get("follow_up")
                    ),
                    None,
                )
            item["department_name"] = dept["department_name"] if dept else None
        return page

    def nurse_details(self, visit):
        details = self.repo.one("visit_registration_details", visit_id=visit["id"])
        reports = self.repo.table("reports")
        accounts = self.repo.table("accounts")
        vitals = self.repo.table("vitals")
        contexts = self.repo.table("report_contexts")
        verifications = self.repo.table("vital_verifications")
        report_rows = self.repo.rows(
            select(
                reports.c.id,
                accounts.c.role_code,
                contexts.c.context,
                reports.c.language_tag,
                reports.c.answers,
                reports.c.reported_at,
            )
            .select_from(
                reports.join(accounts, reports.c.submitted_by == accounts.c.id).outerjoin(
                    contexts, reports.c.id == contexts.c.report_id
                )
            )
            .where(reports.c.visit_id == visit["id"])
            .order_by(reports.c.reported_at.desc(), reports.c.id.desc())
        )
        reading_rows = self.repo.rows(
            select(
                vitals,
                verifications.c.verified_at,
                verifications.c.raw_value.label("verified_value"),
                verifications.c.unit_text.label("verified_unit"),
                verifications.c.measured_at.label("verified_measured_at"),
            )
            .select_from(
                vitals.join(reports, vitals.c.report_id == reports.c.id).outerjoin(
                    verifications, vitals.c.id == verifications.c.vital_id
                )
            )
            .where(reports.c.visit_id == visit["id"])
            .order_by(vitals.c.id)
        )
        readings = defaultdict(list)
        for row in reading_rows:
            readings[row["report_id"]].append(
                fields(
                    row,
                    "id",
                    "vital_name",
                    "raw_value",
                    "unit_text",
                    "measured_at",
                    "validation_state",
                    "verified_at",
                    "verified_value",
                    "verified_unit",
                    "verified_measured_at",
                )
            )
        assessments = self.repo.table("assessments")
        departments = self.repo.table("departments")
        assessment_rows = self.repo.rows(
            select(assessments, departments.c.department_name)
            .select_from(
                assessments.join(reports, assessments.c.report_id == reports.c.id).outerjoin(
                    departments, assessments.c.recommended_department == departments.c.id
                )
            )
            .where(reports.c.visit_id == visit["id"])
            .order_by(assessments.c.assessed_at.desc(), assessments.c.id.desc())
        )
        from .model import ready

        evidence = self.visits.history(visit["id"], 1, 0, ("assessment_completed", "ai_advisory"))
        confirmed = self.visits.history(visit["id"], 1, 0, ("nurse_override", "triage_confirmed"))
        snapshot = evidence[0]["details"] if evidence else {}
        alerts = self.visits.open_alerts(visit["id"], "emergency")
        assigned = self.visits.history(visit["id"], 1, 0, ("doctor_assigned",))
        department = (
            self.repo.one("departments", id=visit["department_id"])
            if visit["department_id"]
            else None
        )
        latest = str(report_rows[0]["id"]) if report_rows else None
        raw = snapshot.get("raw") if snapshot.get("report_id") == latest else None
        return {
            "raw_ai": raw,
            "urgent_limit": self.urgent_limit(visit, alerts),
            "assigned_note": assigned[0]["reason"] if assigned else None,
            "current_department": department["department_name"] if department else None,
            "ai_ready": ready() and raw != {},
            "safety_alert": fields(alerts[0], "reason", "rule_code") if alerts else None,
            "confirmed": fields(confirmed[0], "new_level", "reason", "event_at")
            if confirmed
            else None,
            "patient_id": visit["patient_id"],
            "revision_no": visit["revision_no"],
            "registration": dict(details) if details else None,
            "reports": [dict(row, vitals=readings[row["id"]]) for row in report_rows],
            "assessments": [dict(row) for row in assessment_rows],
            "nurse_observations": [
                fields(row, "reason", "event_at")
                for row in self.visits.history(visit["id"], 25, 0, ("nurse_observation",))
            ],
            "reassessment_pending": any(
                alert["reason"] == "Patient requested reassessment."
                for alert in self.visits.open_alerts(visit["id"], "review")
            ),
        }

    def request_reassessment(self, user, visit, body):
        keys = {"visit_id": visit["id"], "request_id": body.request_id}
        if self.repo.one("reassessment_requests", **keys):
            return dict(revision_no=visit["revision_no"], visit_state=visit["visit_state"])
        if visit["visit_state"] in TERMINAL:
            raise conflict("This visit is closed.")
        reason = "Patient requested reassessment."
        existing = self.repo.one(
            "alerts", visit_id=visit["id"], alert_kind="review", resolved_at=None
        )
        if existing and existing["source"] == "reassessment" and not existing["acknowledged_at"]:
            self.repo.insert(
                "reassessment_requests",
                **keys,
                revision_no=visit["revision_no"],
                requested_at=now(),
                alert_id=existing["id"],
            )
            return fields(visit, "revision_no", "visit_state")
        alert = self.visits.alert(
            visit,
            "review",
            reason,
            source="reassessment",
            report_id=existing["report_id"] if existing else None,
        )
        state = "review" if visit["visit_state"] in REVIEWABLE else visit["visit_state"]
        current = self.visits.change(visit, visit_state=state, assessment_pending=False)
        self.visits.audit(current, user, "reassessment_requested", reason)
        self.repo.insert(
            "reassessment_requests",
            **keys,
            revision_no=current["revision_no"],
            requested_at=now(),
            alert_id=alert["id"],
        )
        return fields(current, "revision_no", "visit_state")

    def correct(self, user, visit, body):
        self.visits.check_revision(visit, body.expected_revision)
        if visit["visit_state"] in TERMINAL:
            raise conflict("This visit is closed.")
        details = body.model_dump(include={"patient_name", "age", "sex", "contact"})
        original = self.repo.one("visit_registration_details", visit_id=visit["id"])
        corrected = dict((original or {}).get("nurse_correction") or {})
        corrected.update(details)
        corrected.update(
            body.model_dump(
                include={"conditions", "medications", "medical_history"}, exclude_unset=True
            )
        )
        if original:
            self.repo.update(
                "visit_registration_details", {"visit_id": visit["id"]}, nurse_correction=corrected
            )
        else:
            self.repo.insert(
                "visit_registration_details",
                visit_id=visit["id"],
                **details,
                nurse_correction=corrected,
            )
        current = self.visits.change(visit)
        self.visits.audit(
            current,
            user,
            "nurse_observation",
            body.observations,
            details={
                "updated_fields": sorted(
                    body.model_fields_set - {"expected_revision", "observations"}
                )
            },
        )
        return fields(current, "revision_no", "visit_state")

    def verify(self, user, visit, vital_id, body):
        self.visits.check_revision(visit, body.expected_revision)
        if visit["visit_state"] in TERMINAL:
            raise conflict("This visit is closed.")
        reading = self.repo.one("vitals", id=vital_id)
        if not reading or not self.repo.one(
            "reports", id=reading["report_id"], visit_id=visit["id"]
        ):
            raise missing("Reading not found for this visit.")
        values = body.model_dump(include={"vital_name", "raw_value", "unit_text", "measured_at"})
        if values.pop("vital_name") != reading["vital_name"]:
            raise invalid("Keep the original measurement type.")
        if reading_state(dict(values, vital_name=reading["vital_name"])) != "valid":
            raise invalid("Enter a valid reading, unit, and measurement time before verifying.")
        previous = self.repo.one("vital_verifications", vital_id=vital_id)
        checked = dict(values, verified_by=user["id"], verified_at=now())
        if previous:
            self.repo.update("vital_verifications", {"vital_id": vital_id}, **checked)
        else:
            self.repo.insert("vital_verifications", vital_id=vital_id, **checked)
        reports = self.repo.table("reports")
        complaints = self.repo.rows(
            select(reports.c.id, reports.c.confirmed_text)
            .where(reports.c.visit_id == visit["id"], reports.c.confirmed_text.is_not(None))
            .order_by(reports.c.reported_at.desc(), reports.c.id.desc())
            .limit(1)
        )
        registration = self.repo.one("visit_registration_details", visit_id=visit["id"])
        _, rule = intake(
            registration,
            complaints[0]["confirmed_text"] if complaints else "",
            [dict(values, vital_name=reading["vital_name"])],
            self.visits.safety_context(visit["id"]),
        )
        if rule.urgent:
            destination = route(self.repo)
            current = self.visits.change(
                visit,
                assessment_pending=False,
                review_due_at=None,
                **(
                    {"department_id": destination}
                    if destination and visit["visit_state"] != "consulting"
                    else {}
                ),
                visit_state="consulting" if visit["visit_state"] == "consulting" else "emergency",
            )
            reason = message(rule)
            self.visits.alert(
                current,
                "emergency",
                reason,
                source="safety_rule",
                report_id=reading["report_id"],
                rule_code=rule.flags[0] if rule.flags else f"H1_LEVEL_{rule.limit}",
            )
        else:
            current = self.visits.change(visit)
        self.visits.audit(
            current, user, "vital_verified", body.reason, details={"vital_id": str(vital_id)}
        )
        return fields(current, "revision_no", "visit_state")

    def urgent_limit(self, visit, alerts):
        if not alerts:
            return 1 if visit["visit_state"] == "emergency" else None
        alert = alerts[0]
        if not alert["report_id"] or visit["priority_level"] == 1:
            return 1
        assessments = self.repo.table("assessments")
        reports = self.repo.table("reports")
        # A later report can update the same unresolved alert. Preserve the
        # strongest escalation in this episode, including the triggering report.
        prior = self.repo.table("alerts")
        resolved = select(prior.c.id).where(
            prior.c.visit_id == visit["id"],
            prior.c.alert_kind == "emergency",
            prior.c.resolved_at >= assessments.c.assessed_at,
        ).exists()
        levels = self.repo.rows(
            select(assessments.c.suggested_level)
            .join(reports, assessments.c.report_id == reports.c.id)
            .where(
                reports.c.visit_id == visit["id"],
                assessments.c.outcome == "emergency",
                ~resolved,
            )
        )
        return min(2, min((r["suggested_level"] or 1 for r in levels), default=1))

    def confirm(self, user, visit, body):
        self.visits.check_revision(visit, body.expected_revision)
        if visit["visit_state"] not in (*REVIEWABLE, "emergency"):
            raise conflict("This visit is not available for triage.")
        alerts = self.visits.open_alerts(visit["id"], "emergency")
        limit = self.urgent_limit(visit, alerts)
        if limit and body.priority_level > limit:
            raise conflict("Urgent review is outstanding. Routine queuing or downgrade is unsafe.")
        self.visits.check_safety_review(visit, body.priority_level)
        emergency = bool(limit) or body.priority_level == 1
        department_id = body.department_id
        if body.priority_level <= 2:
            department_id = route(self.repo) or department_id
        if not emergency and not department_id:
            raise invalid("Select a department for a routine visit.")
        if department_id and not self.repo.one("departments", id=department_id):
            raise missing("Department not found.")
        current = self.visits.change(
            visit,
            priority_level=body.priority_level,
            visit_state="emergency" if emergency else "waiting",
            department_id=department_id,
            assessment_pending=False,
            review_due_at=None if emergency else self.visits.deadline(body.priority_level),
        )
        if emergency and not alerts:
            self.visits.alert(
                current,
                "emergency",
                "Nurse confirmed immediate assessment is required.",
                source="nurse_confirmation",
                rule_code="NURSE_LEVEL_1",
            )
        elif not emergency:
            self.visits.ensure_review_config(current)
        self.visits.audit(
            current,
            user,
            "triage_confirmed",
            body.reason,
            old_level=visit["priority_level"],
            new_level=body.priority_level,
            details={
                "department_id": str(department_id) if department_id else None,
                "from_queue": visit["visit_state"],
                "to_queue": current["visit_state"],
            },
        )
        return fields(current, "revision_no", "visit_state", "priority_level", "department_id")
