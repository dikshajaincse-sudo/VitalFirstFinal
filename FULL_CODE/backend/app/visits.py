from collections import Counter
from datetime import UTC, timedelta
from uuid import uuid4

from sqlalchemy import String, case, func, select

from .auth import allow, now
from .config import positive_setting, review_minutes
from .errors import conflict, invalid, missing
from .h1_intake import intake, message, route
from .model import FEATURES, ModelJob, configured
from .safety import ABSTENTION, QUESTIONS, reading_state

TERMINAL = ("completed", "cancelled", "no_show")
REVIEWABLE = ("intake", "review", "waiting")
ACTIVE = ("emergency", "review", "intake", "waiting", "consulting")


def queue_order(table):
    # SafeWait advances overdue routine visits within the routine band only.
    c = table.c
    aged = c.priority_level.in_((4, 5)) & (c.review_due_at <= func.now())
    return (
        case((aged, 4), else_=c.priority_level),
        case((aged, c.review_due_at), else_=None).asc().nulls_last(),
        c.arrived_at,
        c.id,
    )


def fields(row, *keys):
    return {key: row[key] for key in keys}


def readings_fingerprint(rows):
    def normalized(row):
        measured_at = row["measured_at"]
        return repr(
            (
                row["vital_name"],
                row["raw_value"],
                row["unit_text"],
                measured_at.astimezone(UTC).isoformat() if measured_at else None,
            )
        )

    return sorted(normalized(row) for row in rows)


class VisitService:
    def __init__(self, repository, notify, enqueue=lambda job: None):
        self.repo = repository
        self.notify = notify
        self.enqueue = enqueue

    def visit(self, user, visit_id, *, lock=False):
        visit = self.repo.one("visits", id=visit_id, lock=lock)
        role = user["role_code"]
        if not visit or (role == "patient" and visit["patient_id"] != user["id"]):
            raise missing()
        if role == "doctor" and not self.repo.one(
            "active_assignments", visit_id=visit_id, doctor_id=user["id"]
        ):
            raise missing()
        allow(user, "patient", "nurse", "doctor")
        return visit

    def ordered_waiting(self, department_id=None):
        table = self.repo.table("visits")
        query = select(table).where(table.c.visit_state == "waiting", table.c.priority_level > 1)
        if department_id:
            query = query.where(table.c.department_id == department_id)
        return self.repo.rows(query.order_by(*queue_order(table)))

    def doctors(self, department_id=None, available=None):
        doctors = self.repo.table("doctors")
        assignments = self.repo.table("active_assignments")
        accounts = self.repo.table("accounts")
        departments = self.repo.table("departments")
        ready = doctors.c.on_duty & accounts.c.enabled & assignments.c.doctor_id.is_(None)
        query = (
            select(
                *doctors.c,
                ready.label("available"),
                func.coalesce(func.nullif(accounts.c.full_name, ""), accounts.c.login_name).label(
                    "name"
                ),
                departments.c.department_name,
            )
            .select_from(
                doctors.join(departments, doctors.c.department_id == departments.c.id)
                .join(accounts, doctors.c.account_id == accounts.c.id)
                .outerjoin(assignments, doctors.c.account_id == assignments.c.doctor_id)
            )
            .where(accounts.c.enabled.is_(True))
        )
        if department_id:
            query = query.where(doctors.c.department_id == department_id)
        if available is not None:
            query = query.where(ready == available)
        if department_id and available is not False:
            events = self.repo.table("audit_events")
            assigned = events.c.details["doctor_id"].as_string()
            loads = (
                select(assigned.label("doctor"), func.count().label("cases"))
                .where(
                    events.c.event_kind == "doctor_assigned",
                    events.c.event_at >= now() - timedelta(hours=24),
                )
                .group_by(assigned)
                .subquery()
            )
            count = func.coalesce(loads.c.cases, 0)
            query = (
                query.outerjoin(loads, loads.c.doctor == doctors.c.account_id.cast(String))
                .add_columns(count.label("assigned_last_day"))
                .order_by(count)
            )
        return self.repo.rows(query.order_by(doctors.c.account_id))

    def estimate(self, visit):
        department_id = visit["department_id"]
        duration = positive_setting("CONSULTATION_MINUTES")
        if visit["visit_state"] != "waiting" or not department_id or not duration:
            return None
        doctors = self.doctors(department_id, available=True)
        if not doctors:
            return None
        waiting = self.ordered_waiting(department_id)
        index = next((index for index, row in enumerate(waiting) if row["id"] == visit["id"]), None)
        return index // len(doctors) * duration if index is not None else None

    def summary(self, visit, *, staff=False):
        estimate = self.estimate(visit)
        if staff:
            assigned = self.repo.one("active_assignments", visit_id=visit["id"])
            return self.staff_summary(visit, estimate, assigned["doctor_id"] if assigned else None)
        return self.public_summary(visit, estimate)

    def public_summary(self, visit, estimate):
        result = fields(visit, "id", "token", "visit_state", "revision_no", "arrived_at")
        result["estimated_wait_minutes"] = estimate
        return result

    def staff_summary(self, visit, estimate, doctor_id):
        result = self.public_summary(visit, estimate)
        result.update(fields(visit, "priority_level", "department_id", "review_due_at"))
        result["doctor_id"] = doctor_id
        return result

    def questions(self, visit_id):
        table = self.repo.table("visit_questions")
        query = self.repo.matching("visit_questions", visit_id=visit_id, closed_at=None)
        return self.repo.rows(
            query.with_only_columns(
                table.c.question_key.label("key"), table.c.prompt, table.c.answer_type
            ).order_by(table.c.issued_at, table.c.question_key)
        )

    def own_visits(self, user, scope, limit, offset):
        table = self.repo.table("visits")
        query = self.repo.matching("visits", patient_id=user["id"])
        if scope == "active":
            query = query.where(table.c.visit_state.not_in(TERMINAL))
        rows = self.repo.rows(
            query.order_by(table.c.arrived_at.desc(), table.c.id.desc()).limit(limit).offset(offset)
        )
        return dict(items=[self.summary(visit) for visit in rows])

    def register(self, user, body, *, walk_in=False):
        nurse = user["role_code"] == "nurse"
        if nurse != ("patient_id" in body.model_fields_set) or (nurse and not body.patient_id):
            raise invalid("Provide a verified patient only for nurse-assisted registration.")
        patient = self.repo.one(
            "accounts",
            id=body.patient_id if nurse else user["id"],
            role_code="patient",
            enabled=not walk_in,
            lock=True,
        )
        if not patient:
            raise missing("Patient unavailable.")
        patient_id = patient["id"]
        existing = self.repo.one(
            "visits", patient_id=patient_id, registration_id=body.registration_id
        )
        if existing:
            return self.summary(existing), False
        table = self.repo.table("visits")
        if nurse and self.repo.rows(
            self.repo.matching("visits", patient_id=patient_id)
            .where(table.c.visit_state.not_in(TERMINAL))
            .limit(1)
        ):
            raise conflict("An active visit already exists.", "ACTIVE_VISIT")
        visit = self.repo.insert(
            "visits",
            patient_id=patient_id,
            registration_id=body.registration_id,
            token=f"VF-{uuid4().hex[:12].upper()}",
            arrived_at=now(),
            visit_state="intake",
            review_due_at=self.deadline(None),
        )
        self.audit(visit, user, "visit_registered", "Synthetic visit registered.")
        self.ensure_review_config(visit)
        self.notify("visit", visit["id"])
        return self.summary(visit), True

    def deadline(self, level):
        minutes = review_minutes(level)
        return now() + timedelta(minutes=minutes) if minutes else None

    def ensure_review_config(self, visit):
        if visit["visit_state"] in REVIEWABLE and visit["review_due_at"] is None:
            self.alert(visit, "review", "Staff review required. Review interval is unconfigured.")

    def assessment_clock(self, visit, user):
        # Caller holds the visit lock. One shared clinical assessment per review cycle.
        events = self.history(visit["id"], 1, 0, ("review_clock_started", "review_clock_finished"))
        last = events[0] if events else None
        if last and last["event_kind"] == "review_clock_started":
            return dict(started_at=last["event_at"], server_time=now())
        triggers = self.history(
            visit["id"],
            1,
            0,
            (
                "report_saved",
                "vital_verified",
                "reassessment_requested",
                "review_overdue",
                "doctor_reassessment",
                "department_transferred",
            ),
        )
        if last and (not triggers or triggers[0]["event_at"] <= last["event_at"]):
            return last["details"]
        if (
            visit["visit_state"] in TERMINAL
            or visit["visit_state"] == "consulting"
            or (visit["visit_state"] == "waiting" and not triggers)
        ):
            return {}
        start = now()
        self.repo.insert(
            "audit_events",
            visit_id=visit["id"],
            actor_id=user["id"],
            event_kind="review_clock_started",
            event_at=start,
            reason="Nurse opened assessment.",
        )
        return dict(started_at=start, server_time=now())

    def audit(self, visit, user, kind, reason, **details):
        stamp = now()
        if kind in ("triage_confirmed", "nurse_override"):
            clocks = self.history(
                visit["id"], 1, 0, ("review_clock_started", "review_clock_finished")
            )
            if clocks and clocks[0]["event_kind"] == "review_clock_started":
                start, end = clocks[0]["event_at"], stamp
                elapsed = (end - start).total_seconds()
                self.repo.insert(
                    "audit_events",
                    visit_id=visit["id"],
                    actor_id=user["id"],
                    event_kind="review_clock_finished",
                    event_at=end,
                    reason=f"Assessment took {elapsed:.1f}s. "
                    + ("Within target." if elapsed <= 60 else "Over target."),
                    details=dict(
                        started_at=start.isoformat(),
                        completed_at=end.isoformat(),
                        seconds=elapsed,
                        within_target=elapsed <= 60,
                        decision=kind,
                    ),
                )
        self.repo.insert(
            "audit_events",
            visit_id=visit["id"],
            actor_id=user["id"] if user else None,
            event_kind=kind,
            reason=reason,
            event_at=stamp,
            **details,
        )

    def alert(self, visit, kind, reason, *, source=None, report_id=None, rule_code=None):
        existing = self.repo.one("alerts", visit_id=visit["id"], alert_kind=kind, resolved_at=None)
        if existing:
            if not source:
                return existing
            return self.repo.update(
                "alerts",
                {"id": existing["id"]},
                reason=reason,
                source=source,
                report_id=report_id,
                rule_code=rule_code,
                acknowledged_at=None,
                acknowledged_by=None,
                handed_over_at=None,
                handed_over_by=None,
                handover_note=None,
            )
        return self.repo.insert(
            "alerts",
            visit_id=visit["id"],
            alert_kind=kind,
            reason=reason,
            opened_at=now(),
            source=source,
            report_id=report_id,
            rule_code=rule_code,
        )

    def check_revision(self, visit, expected):
        if expected != visit["revision_no"]:
            raise conflict("Refresh the visit before changing it.", "STALE_REVISION")

    def change(self, visit, **updates):
        if visit["assessment_pending"] and "assessment_pending" not in updates:
            updates["assessment_pending"] = False
            self.alert(visit, "review", "A newer staff or queue action requires review.")
        current = self.repo.update(
            "visits", {"id": visit["id"]}, revision_no=visit["revision_no"] + 1, **updates
        )
        self.notify("visit", current["id"])
        return current

    def open_alerts(self, visit_id=None, kind=None):
        alerts = self.repo.table("alerts")
        visits = self.repo.table("visits")
        events = self.repo.table("audit_events")
        started = (
            select(func.max(events.c.event_at))
            .where(
                events.c.visit_id == alerts.c.visit_id,
                events.c.event_kind == "alert_start_review",
                events.c.details["alert_id"].as_string() == alerts.c.id.cast(String),
                events.c.event_at >= alerts.c.acknowledged_at,
            )
            .correlate(alerts)
            .scalar_subquery()
        )
        query = (
            select(
                alerts.c.id,
                alerts.c.visit_id,
                alerts.c.alert_kind,
                alerts.c.reason,
                alerts.c.opened_at,
                alerts.c.report_id,
                alerts.c.source,
                alerts.c.rule_code,
                alerts.c.acknowledged_at,
                started.label("review_started_at"),
                alerts.c.acknowledged_by,
                alerts.c.handed_over_at,
                alerts.c.handed_over_by,
                alerts.c.handover_note,
                visits.c.revision_no,
                visits.c.token.label("patient_token"),
            )
            .join(visits)
            .where(alerts.c.resolved_at.is_(None))
        )
        if visit_id:
            query = query.where(alerts.c.visit_id == visit_id)
        if kind:
            query = query.where(alerts.c.alert_kind == kind)
        return self.repo.rows(
            query.order_by(
                (alerts.c.alert_kind == "emergency").desc(), alerts.c.opened_at, alerts.c.id
            )
        )

    def has_emergency(self, visit):
        return bool(self.open_alerts(visit["id"], "emergency"))

    def queue(self, department_id):
        visits = self.repo.table("visits")
        assignments = self.repo.table("active_assignments")
        active = self.repo.rows(
            select(visits, assignments.c.doctor_id)
            .select_from(visits.outerjoin(assignments, visits.c.id == assignments.c.visit_id))
            .where(visits.c.visit_state.in_(ACTIVE))
            .order_by(*queue_order(visits))
        )
        duration = positive_setting("CONSULTATION_MINUTES")
        capacity = (
            Counter(doctor["department_id"] for doctor in self.doctors(available=True))
            if duration
            else {}
        )
        ahead = Counter()
        result = {state: [] for state in ACTIVE}
        for visit in active:
            state = visit["visit_state"]
            department = visit["department_id"]
            estimate = None
            if state == "waiting":
                if department_id and department_id != department:
                    continue
                free = capacity.get(department, 0)
                if duration and free:
                    estimate = ahead[department] // free * duration
                ahead[department] += 1
            result[state].append(self.staff_summary(visit, estimate, visit["doctor_id"]))
        return result

    def clinical(self, visit):
        visit_id = visit["id"]
        reports = self.repo.table("reports")
        vitals = self.repo.table("vitals")
        assessments = self.repo.table("assessments")
        records = self.repo.rows(
            self.repo.matching("reports", visit_id=visit_id).order_by(
                reports.c.reported_at.desc(), reports.c.id.desc()
            )
        )
        history = self.repo.rows(
            select(assessments)
            .join(reports)
            .where(reports.c.visit_id == visit_id)
            .order_by(assessments.c.assessed_at.desc(), assessments.c.id.desc())
        )
        event = self.history(visit_id, 1, 0, ("routing_suggested", "doctor_assigned"))
        return dict(
            self.summary(visit, staff=True),
            assessments=history,
            routing_reason=event[0]["reason"] if event else None,
            reports=[
                dict(
                    fields(report, "id", "confirmed_text", "reported_at", "answers"),
                    vitals=self.repo.rows(
                        select(
                            vitals.c.vital_name,
                            vitals.c.raw_value,
                            vitals.c.unit_text,
                            vitals.c.measured_at,
                            vitals.c.validation_state,
                        )
                        .where(vitals.c.report_id == report["id"])
                        .order_by(vitals.c.id)
                    ),
                )
                for report in records
            ],
        )

    def history(self, visit_id, limit, offset, kinds=None):
        audit = self.repo.table("audit_events")
        query = self.repo.matching("audit_events", visit_id=visit_id)
        if kinds:
            query = query.where(audit.c.event_kind.in_(kinds))
        return self.repo.rows(
            query.order_by(audit.c.event_at.desc(), audit.c.id.desc()).limit(limit).offset(offset)
        )

    def report_result(self, visit, report):
        warnings = [
            f"{row['vital_name']}: {row['validation_state']} reading information."
            for row in self.repo.rows(self.repo.matching("vitals", report_id=report["id"]))
            if row["validation_state"] != "valid"
        ]
        return dict(
            report_id=report["id"],
            visit_id=visit["id"],
            revision_no=visit["revision_no"],
            visit_state=visit["visit_state"],
            follow_up_questions=self.questions(visit["id"]),
            field_warnings=warnings,
        )

    def safety_context(self, visit_id, context=None):
        # Vitals-only reports omit intake context. Keep each last known value
        # within this visit without modifying the submitted report.
        result = dict(context or {})
        reports = self.repo.table("reports")
        contexts = self.repo.table("report_contexts")
        for entry in self.repo.rows(
            select(contexts.c.context)
            .join(reports, reports.c.id == contexts.c.report_id)
            .where(reports.c.visit_id == visit_id)
            .order_by(reports.c.reported_at.desc(), reports.c.id.desc())
        ):
            previous = entry["context"]
            if result.get("pregnant") not in ("Y", "N") and previous.get("pregnant") in ("Y", "N"):
                result["pregnant"] = previous["pregnant"]
            if result.get("age_months") is None and previous.get("age_months") is not None:
                result["age_months"] = previous["age_months"]
        return result

    def submit_report(self, user, visit_id, body, *, context=None):
        visit = self.visit(user, visit_id, lock=True)
        account_id = user["id"]
        # Serialize idempotency keys even when used across distinct visits.
        self.repo.connection.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(f"{account_id}:{body.request_id}", 0)
                )
            )
        )
        payload = body.model_dump(exclude={"vitals", "request_id"})
        readings = [entry.model_dump() for entry in body.vitals]
        existing = self.repo.one("reports", submitted_by=account_id, request_id=body.request_id)
        if existing:
            stored = self.repo.rows(self.repo.matching("vitals", report_id=existing["id"]))
            saved_context = self.repo.one("report_contexts", report_id=existing["id"])
            if (
                existing["visit_id"] != visit_id
                or any(existing[k] != v for k, v in payload.items())
                or readings_fingerprint(stored) != readings_fingerprint(readings)
                or (saved_context["context"] if saved_context else None) != context
            ):
                raise conflict("Request ID reused with different content.", "REQUEST_CONFLICT")
            return self.report_result(visit, existing), False
        if visit["visit_state"] in TERMINAL:
            raise conflict("This visit is closed.")
        self.validate_report(body, visit_id)
        emitted_at = now()
        report = self.repo.insert(
            "reports",
            visit_id=visit_id,
            submitted_by=account_id,
            request_id=body.request_id,
            reported_at=emitted_at,
            **payload,
        )
        if context:
            self.repo.insert("report_contexts", report_id=report["id"], context=context)
        for key in body.answers:
            self.repo.update(
                "visit_questions",
                {"visit_id": visit_id, "question_key": key},
                closed_at=emitted_at,
                answer_report_id=report["id"],
            )
        missing_vitals = (
            {"SpO2", "pulse", "temperature", "blood_pressure"} if body.confirmed_text else set()
        )
        invalid_vitals = set()
        model_readings = {}
        for reading in readings:
            state = reading_state(reading)
            missing_vitals.discard(reading["vital_name"])
            if state != "valid":
                invalid_vitals.add(reading["vital_name"])
            self.repo.insert("vitals", report_id=report["id"], validation_state=state, **reading)
            if state == "valid" and reading["vital_name"] in FEATURES:
                model_readings[reading["vital_name"]] = float(reading["raw_value"])
        complaint = body.confirmed_text
        if not complaint and readings:
            reports = self.repo.table("reports")
            earlier = self.repo.rows(
                select(reports.c.confirmed_text)
                .where(reports.c.visit_id == visit_id, reports.c.confirmed_text.is_not(None))
                .order_by(reports.c.reported_at.desc(), reports.c.id.desc())
                .limit(1)
            )
            complaint = earlier[0]["confirmed_text"] if earlier else None
        answers = [v for v in body.answers.values() if isinstance(v, str)]
        if answers:
            complaint = " ".join([complaint or "", *answers]).strip()
        registration = self.repo.one("visit_registration_details", visit_id=visit_id)
        # Keep prior valid measurements until replaced or explicitly reviewed.
        effective = list(readings)
        if self.has_emergency(visit):
            from .portal import PortalService

            known = {r["vital_name"] for r in readings if reading_state(r) == "valid"}
            for previous in PortalService(self).nurse_details(visit)["reports"]:
                if previous["id"] == report["id"]:
                    continue
                for v in reversed(previous["vitals"]):
                    name = v["vital_name"]
                    if name in known:
                        continue
                    sample = dict(
                        vital_name=name,
                        raw_value=v["verified_value"] or v["raw_value"],
                        unit_text=v["verified_unit"] or v["unit_text"],
                        measured_at=v["verified_measured_at"] or v["measured_at"],
                    )
                    if reading_state(sample) == "valid":
                        effective.append(sample)
                        known.add(name)
        row, rule = intake(registration, complaint, effective, self.safety_context(visit_id, context))
        urgent = rule.urgent
        code = (rule.flags[0] if rule.flags else f"H1_LEVEL_{rule.limit}") if urgent else None
        previous_state = visit["visit_state"]
        health_change = user["role_code"] == "patient" and previous_state != "intake"
        existing_urgent = self.has_emergency(visit)
        target = previous_state
        if urgent and previous_state != "consulting":
            target = "emergency"
        elif not existing_urgent and previous_state not in ("consulting", "emergency"):
            target = "review"
        pending = bool(
            configured()
            and not urgent
            and not existing_urgent
            and rule.assessable
            and not row.get("age_conflict")
            and target == "review"
            and complaint
        )
        reason = (
            message(rule)
            if urgent
            else "Automated assessment pending. Staff review remains available."
            if pending
            else ABSTENTION
        )
        if not urgent and message(rule):
            reason += " " + message(rule)
        due = visit["review_due_at"] or self.deadline(visit["priority_level"])
        recommendation = route(self.repo) if urgent else None
        current = self.change(
            visit,
            **(
                {"department_id": recommendation}
                if recommendation and target == "emergency"
                else {}
            ),
            visit_state=target,
            assessment_pending=pending,
            review_due_at=due if target in REVIEWABLE else None,
        )
        self.repo.insert(
            "assessments",
            report_id=report["id"],
            source_kind="rules",
            outcome="emergency" if urgent else "review",
            reason=reason,
            abstained=not urgent and not pending,
            rule_code=code,
            suggested_level=rule.limit if urgent or (rule.limit == 3 and not pending) else None,
            recommended_department=recommendation,
            based_on_revision=current["revision_no"],
            assessed_at=emitted_at,
        )
        advisory = bool(
            (urgent or existing_urgent) and configured() and (complaint or effective)
        )
        if pending or advisory:
            self.enqueue(
                ModelJob(
                    visit_id,
                    report["id"],
                    current["revision_no"],
                    row["chief_complaint"],
                    tuple(model_readings.items()),
                    row,
                    advisory=advisory,
                )
            )
        if urgent:
            self.alert(
                current,
                "emergency",
                reason,
                source="health_change" if health_change else "safety_rule",
                report_id=report["id"],
                rule_code=code,
            )
            if previous_state == "waiting" and visit["priority_level"] in (2, 3, 4, 5):
                self.audit(
                    current,
                    None,
                    "safety_override",
                    reason,
                    old_level=visit["priority_level"],
                    new_level=rule.limit,
                    details={
                        "rule_code": code,
                        "report_id": str(report["id"]),
                        "from_queue": previous_state,
                        "to_queue": target,
                    },
                )
        elif health_change:
            self.alert(
                current,
                "review",
                "Patient reported a health change.",
                source="health_change",
                report_id=report["id"],
            )
        elif not pending:
            self.alert(current, "review", reason)
        if urgent or body.confirmed_text:
            for question in self.questions(visit_id):
                self.repo.update(
                    "visit_questions",
                    {"visit_id": visit_id, "question_key": question["key"]},
                    closed_at=emitted_at,
                )
        needs_check = invalid_vitals or missing_vitals
        if needs_check and not urgent and not self.questions(visit_id):
            self.repo.insert(
                "visit_questions",
                visit_id=visit_id,
                question_key=uuid4().hex,
                prompt=QUESTIONS[body.language_tag] + " (" + ", ".join(sorted(needs_check)) + ")",
                language_tag=body.language_tag,
                answer_type="string",
                issued_at=emitted_at,
            )
        self.audit(
            current,
            user,
            "report_saved",
            reason,
            details={"report_id": str(report["id"]), "revision": current["revision_no"]},
        )
        return self.report_result(current, report), True

    def finish_model(self, job, prediction):
        visit = self.repo.one("visits", id=job.visit_id, lock=True)
        if visit and job.advisory:
            # An advisory result never changes a queue, revision or assignment.
            prior = self.history(job.visit_id, 1, 0, ("ai_advisory",))
            if prior and prior[0]["details"].get("input_revision", 0) >= job.revision and (
                prior[0]["details"].get("raw") or not job.raw
            ):
                return
            self.audit(
                visit,
                None,
                "ai_advisory",
                "Model evidence only. Clinical priority unchanged.",
                details=dict(
                    report_id=str(job.report_id), input_revision=job.revision, raw=dict(job.raw)
                ),
            )
            self.notify("visit", job.visit_id)
            return
        if (
            not visit
            or job.revision != visit["revision_no"]
            or not visit["assessment_pending"]
            or visit["visit_state"] not in ("review", "waiting")
            or self.has_emergency(visit)
        ):
            return
        department_id = (
            (
                route(self.repo, prediction.department_name)
                if prediction.department_name
                else prediction.department_id
            )
            if prediction
            else None
        )
        valid = bool(
            prediction
            and prediction.level in (1, 2, 3, 4, 5)
            and (prediction.department_name or self.repo.one("departments", id=department_id))
        )
        reason = (
            "Model recommendation from the original complaint and available validated readings. "
            "Nurse confirmation is required."
            if valid
            else ABSTENTION
        )
        urgent = bool(valid and prediction.level <= 2)
        if urgent:
            department_id = route(self.repo) or department_id
        if valid:
            reason += f" {prediction.version}."
            if prediction.department_name and not department_id:
                reason += f" Suggested department: {prediction.department_name} (unmapped)."
            if prediction.flags:
                reason += " " + prediction.flags
        updates = {}
        # Prefill mapped intake routes only. Staff retain confirmed destinations.
        if (
            valid
            and department_id
            and not visit["department_id"]
            and visit["visit_state"] == "review"
        ):
            updates["department_id"] = department_id
        if urgent:
            updates.update(visit_state="emergency", review_due_at=None)
            if department_id:
                updates["department_id"] = department_id
        current = self.change(visit, assessment_pending=False, **updates)
        if urgent:
            self.alert(
                current,
                "emergency",
                reason,
                source="safety_rule",
                report_id=job.report_id,
                rule_code="H1_MODEL",
            )
        if not valid:
            self.alert(current, "review", reason)
        self.repo.insert(
            "assessments",
            report_id=job.report_id,
            source_kind="model" if valid else "rules",
            suggested_level=prediction.level if valid else None,
            recommended_department=department_id if valid else None,
            uncertainty=prediction.uncertainty if valid else None,
            abstained=not valid,
            outcome="emergency" if urgent else "review",
            reason=reason,
            based_on_revision=job.revision,
            assessed_at=now(),
        )
        self.audit(
            current,
            None,
            "assessment_completed",
            reason,
            details={
                "input_revision": job.revision,
                "report_id": str(job.report_id),
                "raw": dict(job.raw),
            },
        )

    def recover_assessments(self):
        table = self.repo.table("visits")
        for visit in self.repo.rows(
            select(table)
            .where(table.c.assessment_pending.is_(True))
            .with_for_update(skip_locked=True)
        ):
            reason = "Assessment interrupted. Staff review required."
            self.alert(visit, "review", reason)
            current = self.change(visit, assessment_pending=False)
            self.audit(current, None, "assessment_interrupted", reason)

    def validate_report(self, body, visit_id):
        if not (body.confirmed_text or body.answers or body.vitals):
            raise invalid("Enter a complaint, answer a question or add a reading.")
        if body.input_mode == "voice" and not body.confirmed_text:
            raise invalid("Confirm the transcript before submitting.")
        if body.input_mode == "vitals" and not body.vitals:
            raise invalid("Add a reading before submitting.")
        questions = {
            question["key"]: question["answer_type"] for question in self.questions(visit_id)
        }
        for key, answer in body.answers.items():
            expected = "boolean" if isinstance(answer, bool) else "string"
            if questions.get(key) != expected or (expected == "string" and not answer.strip()):
                raise invalid("Answer only the current questions using the expected format.")

    def check_safety_review(self, visit, level):
        if level <= 2:
            return
        alerts = self.repo.table("alerts")
        recent = self.repo.rows(
            select(alerts)
            .where(
                alerts.c.visit_id == visit["id"],
                alerts.c.alert_kind == "emergency",
                alerts.c.rule_code.is_not(None),
                alerts.c.resolved_at.is_not(None),
            )
            .order_by(alerts.c.resolved_at.desc())
            .limit(1)
        )
        if not recent:
            return
        latest = self.history(visit["id"], 1, 0, ("vital_verified", "report_saved"))
        if (
            not latest
            or latest[0]["event_at"] <= recent[0]["resolved_at"]
            or not latest[0]["actor_id"]
        ):
            raise conflict("Record a fresh staff reassessment before returning to routine care.")
        actor = self.repo.one("accounts", id=latest[0]["actor_id"])
        if not actor or actor["role_code"] != "nurse":
            raise conflict("A nurse must verify the updated findings before routine care.")

    def nurse_override(self, user, visit, body):
        self.check_revision(visit, body.expected_revision)
        if visit["visit_state"] not in ("review", "waiting") or self.has_emergency(visit):
            raise conflict("Review the emergency before assigning routine priority.")
        self.check_safety_review(visit, body.priority_level)
        emergency = body.priority_level == 1
        destination = route(self.repo) if body.priority_level <= 2 else None
        current = self.change(
            visit,
            priority_level=body.priority_level,
            visit_state="emergency" if emergency else "waiting",
            assessment_pending=False,
            review_due_at=None if emergency else self.deadline(body.priority_level),
            **({"department_id": destination} if destination else {}),
        )
        if emergency:
            self.alert(
                current,
                "emergency",
                "Nurse confirmed immediate assessment is required.",
                source="nurse_confirmation",
                rule_code="NURSE_LEVEL_1",
            )
        self.audit(
            current,
            user,
            "nurse_override",
            body.reason,
            old_level=visit["priority_level"],
            new_level=body.priority_level,
            details={"from_queue": visit["visit_state"], "to_queue": current["visit_state"]},
        )
        self.ensure_review_config(current)
        return dict(
            visit_id=visit["id"], **fields(current, "priority_level", "visit_state", "revision_no")
        )

    def resolve(self, user, visit, alert_id, body):
        self.check_revision(visit, body.expected_revision)
        if user["role_code"] == "doctor":
            assigned = self.repo.one("active_assignments", visit_id=visit["id"], doctor_id=user["id"])
            if not assigned or visit["visit_state"] != "consulting":
                raise missing()
            if not assigned["started_at"]:
                raise conflict("Start the consultation before resolving alerts.")
        alert = self.repo.one("alerts", id=alert_id, visit_id=visit["id"])
        if not alert:
            raise missing("Alert unavailable.")
        if alert["resolved_at"]:
            raise conflict("This alert has already been reviewed.")
        state = visit["visit_state"]
        if alert["alert_kind"] == "emergency":
            assigned = bool(self.repo.one("active_assignments", visit_id=visit["id"]))
            state = body.next_state
            if (
                not state
                or assigned != (state == "consulting")
                or (
                    state == "waiting"
                    and (alert["rule_code"] or visit["priority_level"] not in (2, 3, 4, 5))
                )
            ):
                raise conflict("Choose a permitted next state for this emergency review.")
        elif "next_state" in body.model_fields_set:
            raise invalid("Only emergency review accepts a next state.")
        stamp = now()
        self.repo.update(
            "alerts",
            {"id": alert_id},
            resolved_at=stamp,
            resolved_by=user["id"],
            acknowledged_at=alert["acknowledged_at"] or stamp,
            acknowledged_by=alert["acknowledged_by"] or user["id"],
        )
        current = self.change(
            visit,
            visit_state=state,
            review_due_at=self.deadline(visit["priority_level"]) if state in REVIEWABLE else None,
        )
        self.audit(
            current, user, "alert_resolved", body.reason, details={"alert_id": str(alert_id)}
        )
        return dict(
            alert_id=alert_id, resolved_at=stamp, **fields(current, "visit_state", "revision_no")
        )

    def set_duty(self, doctor_id, body):
        doctor = self.repo.one("doctors", account_id=doctor_id, lock=True)
        if not doctor or not self.repo.one("accounts", id=doctor_id, enabled=True):
            raise missing("Doctor unavailable.")
        self.repo.update("doctors", {"account_id": doctor_id}, on_duty=body.on_duty)
        self.notify("staffing", None)
        assigned = self.repo.one("active_assignments", doctor_id=doctor_id)
        return dict(
            account_id=doctor_id, on_duty=body.on_duty, available=body.on_duty and not assigned
        )

    def assign(self, user, visit, body):
        self.check_revision(visit, body.expected_revision)
        if visit["visit_state"] not in ("review", "waiting", "emergency"):
            raise conflict("This visit cannot receive an assignment.")
        urgent = (
            visit["priority_level"] in (1, 2)
            or visit["visit_state"] == "emergency"
            or self.has_emergency(visit)
        )
        if not urgent and visit["visit_state"] == "review" and visit["department_id"]:
            raise conflict("Confirm the updated triage before assigning a department doctor.")
        destination = route(self.repo) if urgent else visit["department_id"]
        if destination and destination != body.department_id:
            raise conflict(
                "Use the emergency department or reconfirm the destination before assignment."
            )
        doctor = self.repo.one("doctors", account_id=body.doctor_id, lock=True)
        if not doctor or doctor["department_id"] != body.department_id:
            raise missing("Doctor unavailable in the selected department.")
        if (
            not doctor["on_duty"]
            or not self.repo.one("accounts", id=body.doctor_id, enabled=True)
            or self.repo.one("active_assignments", doctor_id=body.doctor_id)
        ):
            raise conflict("Refresh available doctors.", "DOCTOR_BUSY")
        stamp = now()
        self.repo.insert(
            "active_assignments",
            visit_id=visit["id"],
            doctor_id=body.doctor_id,
            assigned_at=stamp,
            called_at=stamp,
        )
        current = self.change(
            visit, visit_state="consulting", department_id=body.department_id, review_due_at=None
        )
        self.audit(
            current,
            user,
            "doctor_assigned",
            body.reason,
            details={"doctor_id": str(body.doctor_id), "department_id": str(body.department_id)},
        )
        self.notify("assignments", body.doctor_id)
        self.notify("staffing", None)
        return dict(
            visit_id=visit["id"],
            doctor_id=body.doctor_id,
            assigned_at=stamp,
            **fields(current, "department_id", "visit_state", "revision_no"),
        )

    def close(self, user, visit, body, *, complete=False):
        self.check_revision(visit, body.expected_revision)
        visit_id = visit["id"]
        assigned = self.repo.one("active_assignments", visit_id=visit_id)
        if self.open_alerts(visit_id):
            code = "OPEN_ALERTS" if complete else "INVALID_STATE"
            raise conflict("Review outstanding alerts first.", code)
        if visit["assessment_pending"]:
            raise conflict("Wait for staff review before closing this visit.")
        stamp = now()
        if complete:
            if visit["visit_state"] != "consulting" or not assigned:
                raise conflict("There is no active consultation to complete.")
            self.repo.one("doctors", account_id=assigned["doctor_id"], lock=True)
            self.repo.delete("active_assignments", visit_id=visit_id)
            self.notify("assignments", assigned["doctor_id"])
            self.notify("staffing", None)
            state, kind, reason = "completed", "consultation_completed", "Consultation completed."
            dates = {"completed_at": stamp}
        else:
            state = body.visit_state
            if state == "no_show":
                allow(user, "nurse")
            allowed = ("waiting",) if state == "no_show" else ("intake", "waiting")
            if visit["visit_state"] not in allowed or assigned:
                raise conflict("This visit cannot be withdrawn.")
            kind, reason = f"visit_{state}", body.reason
            dates = {"withdrawn_at": stamp, "withdrawal_reason": reason}
        for question in self.questions(visit_id):
            self.repo.update(
                "visit_questions",
                {"visit_id": visit_id, "question_key": question["key"]},
                closed_at=stamp,
            )
        current = self.change(visit, visit_state=state, review_due_at=None, **dates)
        self.audit(
            current,
            user,
            kind,
            reason,
            details={
                "doctor_id": str(assigned["doctor_id"]),
                "started_at": assigned["started_at"].isoformat()
                if assigned["started_at"]
                else None,
            }
            if complete
            else {},
        )
        time_field = "completed_at" if complete else "withdrawn_at"
        return dict(visit_id=visit_id, **fields(current, time_field, "visit_state", "revision_no"))

    def scan_overdue(self):
        table = self.repo.table("visits")
        rows = self.repo.rows(
            select(table)
            .where(table.c.visit_state.in_(REVIEWABLE), table.c.review_due_at <= now())
            .order_by(table.c.review_due_at)
            .with_for_update(skip_locked=True)
        )
        for visit in rows:
            if not self.open_alerts(visit["id"], "overdue"):
                reason = "The scheduled staff review is overdue."
                if visit["visit_state"] == "waiting" and visit["priority_level"] in (4, 5):
                    reason += " SafeWait advanced this visit within the routine queue. Clinical priority unchanged."
                self.alert(visit, "overdue", reason)
                current = self.change(visit)
                self.audit(current, None, "review_overdue", reason)
