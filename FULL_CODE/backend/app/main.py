import asyncio
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from threading import BoundedSemaphore, Timer
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Query,
    Request,
    Response,
    Security,
    UploadFile,
    WebSocket,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException

from . import admin, clinical, model, portal, records, schemas, simulation, speech, workflow
from .auth import AuthService, RateLimiter, allow
from .config import allowed_origins, positive_setting
from .db import Repository, engine
from .errors import ApiError, invalid, unavailable
from .live import Hub
from .visits import VisitService, fields

LOG = logging.getLogger(__name__)
LIVE = Hub()
LIMITS = RateLimiter()
SIM_SLOT = BoundedSemaphore(1)
SPEECH_SLOT = BoundedSemaphore(1)
MODEL_SLOTS = BoundedSemaphore(8)
MODEL_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vf-model")
PREFIX = "/api/v1"
PageLimit = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0)]


@asynccontextmanager
async def lifespan(_app):
    LIVE.loop = asyncio.get_running_loop()
    if path := model.manifest_path():
        try:
            await asyncio.to_thread(model.load_models, path)
        except Exception:
            LOG.exception("Model initialization failed. Nurse review enabled.")

    if voice := speech.model_path():
        try:
            await asyncio.to_thread(speech.whisper_model, voice)
        except Exception:
            LOG.exception("Transcription disabled. Type the complaint.")

    async def review_loop():
        paused = False
        recovered = False
        while True:
            try:
                if not recovered:
                    await asyncio.to_thread(recover_assessments)
                    recovered = True
                await asyncio.to_thread(scan_reviews)
                paused = False
            except (SQLAlchemyError, ValueError) as error:
                if not paused:
                    LOG.warning(
                        "Review scheduler waiting for database or configuration (%s)",
                        type(error).__name__,
                    )
                paused = True
            await asyncio.sleep(positive_setting("REVIEW_SCAN_SECONDS") or 10)

    scheduler = asyncio.create_task(review_loop())
    try:
        yield
    finally:
        scheduler.cancel()
        await asyncio.gather(scheduler, return_exceptions=True)
        LIVE.loop = None


class UnitOfWork:
    def __init__(self, connection):
        self.events = []
        self.jobs = []
        self.repo = Repository(connection)
        self.auth = AuthService(self.repo)
        self.visits = VisitService(
            self.repo, lambda kind, resource: self.events.append((kind, resource)), self.jobs.append
        )


def transaction():
    with engine().begin() as connection:
        unit = UnitOfWork(connection)
        yield unit
    LIVE.publish(unit.events)
    for job in unit.jobs:
        if MODEL_SLOTS.acquire(blocking=False):
            timeout = Timer(
                positive_setting("MODEL_TIMEOUT_SECONDS") or 15,
                persist_prediction,
                args=(job, None),
            )
            timeout.daemon = True
            timeout.start()
            MODEL_POOL.submit(evaluate_visit, job, timeout)
        else:
            persist_prediction(job, None)


def evaluate_visit(job, timeout):
    try:
        with engine().begin() as connection:
            active = Repository(connection).one(
                "visits", id=job.visit_id, revision_no=job.revision, assessment_pending=True
            )
        if active or job.advisory:
            persist_prediction(job, model.predict(job))
    finally:
        timeout.cancel()
        MODEL_SLOTS.release()


def persist_prediction(job, prediction):
    try:
        with engine().begin() as connection:
            unit = UnitOfWork(connection)
            unit.visits.finish_model(job, prediction)
        LIVE.publish(unit.events)
    except SQLAlchemyError as error:
        LOG.warning("Assessment result could not be saved (%s)", type(error).__name__)


def recover_assessments():
    with engine().begin() as connection:
        unit = UnitOfWork(connection)
        unit.visits.recover_assessments()
    LIVE.publish(unit.events)


def scan_reviews():
    with engine().begin() as connection:
        unit = UnitOfWork(connection)
        unit.visits.scan_overdue()
    LIVE.publish(unit.events)


Unit = Annotated[UnitOfWork, Depends(transaction, scope="function")]
Bearer = Annotated[HTTPAuthorizationCredentials | None, Security(HTTPBearer(auto_error=False))]
app = FastAPI(
    title="VitalFirst 360",
    version="1.1",
    description="Synthetic OPD workflow. Obtain a session token from POST /api/v1/auth/login.",
    lifespan=lifespan,
    responses={
        400: {"model": schemas.ErrorEnvelope, "description": "Malformed request"},
        422: {"model": schemas.ErrorEnvelope, "description": "Invalid input"},
        429: {"model": schemas.ErrorEnvelope, "description": "Rate limit reached"},
        500: {"model": schemas.ErrorEnvelope, "description": "Internal failure"},
        503: {"model": schemas.ErrorEnvelope, "description": "Service unavailable"},
    },
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Retry-After"],
)


@app.exception_handler(ApiError)
async def api_error(_request, error):
    payload = {"code": error.code, "message": error.message}
    if error.fields:
        payload["field_errors"] = error.fields
    return JSONResponse({"error": payload}, error.status, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    errors = error.errors()
    if any(item["type"] == "json_invalid" for item in errors):
        return await api_error(request, ApiError(400, "BAD_REQUEST", "Malformed JSON."))
    if "application/json" not in request.headers.get("content-type", "") and any(
        item["loc"] == ("body",) and item["type"] in ("model_attributes_type", "model_type")
        for item in errors
    ):
        return await api_error(request, ApiError(415, "UNSUPPORTED_MEDIA", "Send a JSON body."))
    problems = {
        ".".join(str(key) for key in item["loc"][1:]) or "request": item["msg"] for item in errors
    }
    return await api_error(
        request, ApiError(422, "VALIDATION_ERROR", "Check the highlighted fields.", fields=problems)
    )


@app.exception_handler(HTTPException)
async def http_error(request, error):
    code = {400: "BAD_REQUEST", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
        error.status_code, "HTTP_ERROR"
    )
    return await api_error(request, ApiError(error.status_code, code, str(error.detail)))


@app.exception_handler(SQLAlchemyError)
async def database_error(request, error):
    LOG.error("Database request failed (%s)", type(error).__name__)
    return await api_error(request, unavailable())


@app.exception_handler(Exception)
async def internal_error(request, error):
    LOG.error("Unhandled request failure (%s)", type(error).__name__)
    return await api_error(
        request, ApiError(500, "INTERNAL_ERROR", "The request could not be completed.")
    )


def principal(unit: Unit, authorization: Bearer):
    return unit.auth.authenticate("Bearer " + authorization.credentials if authorization else None)


def require(*roles):
    def permitted(identity=Depends(principal)):
        user, _ = identity
        allow(user, *roles)
        return identity

    return Depends(permitted)


def authenticate_for_worker(authorization: Bearer):
    with engine().begin() as connection:
        service = AuthService(Repository(connection))
        return service.authenticate(
            "Bearer " + authorization.credentials if authorization else None
        )


def worker_access(*roles):
    def permitted(identity=Depends(authenticate_for_worker)):
        allow(identity[0], *roles)
        return identity

    return Depends(permitted)


def walk_in_login(login_name):
    normalized = login_name.lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,60}", normalized):
        raise invalid("Use 3–60 letters, digits, dots, underscores or hyphens for the demo login.")
    return normalized


@app.get(PREFIX + "/health")
def health():
    try:
        with engine().connect() as connection:
            connection.execute(text("SELECT 1 FROM opd.accounts LIMIT 1"))
    except (OperationalError, SQLAlchemyError) as error:
        raise unavailable() from error
    models_ready = model.ready()
    return {
        "status": "ready"
        if models_ready and speech.whisper_model.cache_info().currsize
        else "degraded",
        "whisper": "ready" if speech.whisper_model.cache_info().currsize else "unavailable",
        "database": "ready",
        "models": "ready" if models_ready else "unavailable",
    }


@app.post(PREFIX + "/auth/login")
def login(body: schemas.Credentials, request: Request, unit: Unit):
    LIMITS.check("login", request.client.host if request.client else "unknown", 10)
    return unit.auth.login(body.login_name, body.password)


@app.get(PREFIX + "/auth/session")
def current_session(unit: Unit, response: Response, identity=Depends(principal)):
    user, session = identity
    response.headers["Cache-Control"] = "no-store"
    denied = unit.repo.connection.scalars(
        text("SELECT permission FROM opd.role_permissions WHERE role_code=:role AND NOT allowed"),
        {"role": user["role_code"]},
    )
    return dict(
        account_id=user["id"],
        role_code=user["role_code"],
        expires_at=session["expires_at"],
        denied=list(denied),
        full_name=user["full_name"] or user["login_name"],
    )


@app.post(PREFIX + "/auth/logout", status_code=204)
def logout(unit: Unit, identity=Depends(principal)):
    unit.auth.logout(identity[1])
    return Response(status_code=204)


@app.post(PREFIX + "/auth/socket-ticket", status_code=201)
def ticket(unit: Unit, identity=require("patient", "nurse", "doctor", "admin")):
    return unit.auth.ticket(identity[1])


@app.post(PREFIX + "/transcriptions")
def transcription(
    audio: Annotated[UploadFile, File()],
    language_tag: Annotated[schemas.Language | None, Form()] = None,
    identity=worker_access("patient", "nurse"),
):
    LIMITS.check("audio", identity[0]["id"], 10)
    if not SPEECH_SLOT.acquire(blocking=False):
        raise unavailable("Voice is busy. Try typing the complaint.")
    try:
        return speech.transcribe(audio.file.read(speech.MAX_AUDIO + 1), language_tag)
    finally:
        SPEECH_SLOT.release()


@app.post(PREFIX + "/visits", status_code=201, response_model=schemas.VisitSummary)
def register(
    body: schemas.Register, unit: Unit, response: Response, identity=require("patient", "nurse")
):
    result, created = unit.visits.register(identity[0], body)
    response.status_code = 201 if created else 200
    return result


@app.get(PREFIX + "/me/visits", response_model=schemas.VisitList)
def my_visits(
    unit: Unit,
    scope: Literal["active", "all"] = "active",
    limit: PageLimit = 25,
    offset: PageOffset = 0,
    identity=require("patient"),
):
    return unit.visits.own_visits(identity[0], scope, limit, offset)


@app.get(PREFIX + "/visits/{visit_id}", response_model=schemas.PatientVisit)
def visit_summary(visit_id: UUID, unit: Unit, identity=require("patient", "nurse")):
    visit = unit.visits.visit(identity[0], visit_id)
    return dict(unit.visits.summary(visit), follow_up_questions=unit.visits.questions(visit_id))


@app.post(
    PREFIX + "/visits/{visit_id}/reports", status_code=201, response_model=schemas.ReportResult
)
def report(
    visit_id: UUID,
    body: schemas.Report,
    unit: Unit,
    response: Response,
    identity=require("patient", "nurse"),
):
    result, created = unit.visits.submit_report(identity[0], visit_id, body)
    response.status_code = 201 if created else 200
    return result


@app.post(PREFIX + "/portal/registrations", status_code=201, response_model=schemas.VisitSummary)
def portal_registration(
    body: portal.PortalRegistration,
    unit: Unit,
    response: Response,
    identity=require("patient", "nurse"),
):
    summary, created = portal.PortalService(unit.visits).register(identity[0], body)
    response.status_code = 201 if created else 200
    return summary


@app.post(PREFIX + "/nurse/walk-ins")
def walk_in(body: portal.WalkIn, unit: Unit, response: Response, identity=require("nurse")):
    # Existing patient FK, no usable login. A retry uses the same disabled identity.
    from uuid import uuid4

    from sqlalchemy.dialects.postgresql import insert

    reg = body.registration
    if reg.patient_id is not None:
        raise invalid("Use assisted registration for an existing patient.")
    key = "walkin:" + reg.registration_id.hex
    accounts = unit.repo.table("accounts")
    unit.repo.connection.execute(
        insert(accounts)
        .values(
            id=uuid4(),
            login_name=key,
            password_hash="!",
            role_code="patient",
            enabled=False,
            full_name=reg.patient_name,
        )
        .on_conflict_do_nothing(index_elements=[accounts.c.login_name])
    )
    patient = unit.repo.one(
        "accounts", login_name=key, role_code="patient", enabled=False, lock=True
    )
    if not patient or patient["password_hash"] != "!":
        raise invalid("Invalid walk-in reference.")
    reg = reg.model_copy(update={"patient_id": patient["id"]})
    visit, created = portal.PortalService(unit.visits).register(identity[0], reg, walk_in=True)
    core = schemas.Report.model_validate(body.report.model_dump(exclude={"context"}))
    context = body.report.context.model_dump(exclude_none=True) if body.report.context else None
    result, _ = unit.visits.submit_report(identity[0], visit["id"], core, context=context or None)
    response.status_code = 201 if created else 200
    return dict(result, token=visit["token"])


@app.get(PREFIX + "/portal/history")
def portal_history(
    unit: Unit, limit: PageLimit = 25, offset: PageOffset = 0, identity=require("patient")
):
    return portal.PortalService(unit.visits).history(identity[0], limit, offset)


@app.get(PREFIX + "/visits/{visit_id}/portal")
def portal_tracking(visit_id: UUID, unit: Unit, identity=require("patient")):
    visit = unit.visits.visit(identity[0], visit_id)
    return portal.PortalService(unit.visits).patient_tracking(identity[0], visit)


@app.post(
    PREFIX + "/visits/{visit_id}/portal-report",
    status_code=201,
    response_model=schemas.ReportResult,
)
def portal_report(
    visit_id: UUID,
    body: portal.PortalReport,
    unit: Unit,
    response: Response,
    identity=require("patient", "nurse"),
):
    context = body.context.model_dump(exclude_none=True) if body.context else {}
    core = schemas.Report.model_validate(body.model_dump(exclude={"context"}))
    result, created = unit.visits.submit_report(
        identity[0], visit_id, core, context=context or None
    )
    response.status_code = 201 if created else 200
    return result


@app.post(PREFIX + "/visits/{visit_id}/reassessment-requests")
def request_reassessment(
    visit_id: UUID, body: portal.ReassessmentRequest, unit: Unit, identity=require("patient")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return portal.PortalService(unit.visits).request_reassessment(identity[0], visit, body)


@app.get(PREFIX + "/visits/{visit_id}/nurse-intake")
def nurse_intake(visit_id: UUID, unit: Unit, identity=require("nurse")):
    return portal.PortalService(unit.visits).nurse_details(unit.visits.visit(identity[0], visit_id))


@app.put(PREFIX + "/visits/{visit_id}/vitals/{vital_id}/verification")
def verify_vital(
    visit_id: UUID, vital_id: UUID, body: portal.Verification, unit: Unit, identity=require("nurse")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return portal.PortalService(unit.visits).verify(identity[0], visit, vital_id, body)


@app.post(PREFIX + "/visits/{visit_id}/assessment-clock")
def assessment_clock(visit_id: UUID, unit: Unit, identity=require("nurse")):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.assessment_clock(visit, identity[0])


@app.post(PREFIX + "/visits/{visit_id}/triage-confirmation")
def confirm_triage(
    visit_id: UUID, body: portal.TriageConfirmation, unit: Unit, identity=require("nurse")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return portal.PortalService(unit.visits).confirm(identity[0], visit, body)


@app.get(PREFIX + "/queue", response_model=schemas.Queue)
def queue(unit: Unit, department_id: UUID | None = None, _identity=require("nurse")):
    return unit.visits.queue(department_id)


@app.get(PREFIX + "/nurse/overview")
def nurse_overview(unit: Unit, _identity=require("nurse")):
    # One bulk lookup instead of a full clinical chart request per queue entry.
    rows = unit.repo.rows(
        text("""
        SELECT v.id, coalesce(d.nurse_correction->>'patient_name', d.patient_name) AS name,
               c.confirmed_text AS complaint, a.reason, a.abstained, a.suggested_level,
               a.source_kind, a.outcome, a.assessed_at, a.uncertainty,
               dep.department_name AS recommendation
        FROM opd.visits v
        LEFT JOIN opd.visit_registration_details d ON d.visit_id=v.id
        LEFT JOIN LATERAL (
            SELECT confirmed_text FROM opd.reports
            WHERE visit_id=v.id AND confirmed_text IS NOT NULL
            ORDER BY reported_at DESC, id DESC LIMIT 1
        ) c ON true
        LEFT JOIN LATERAL (
            SELECT s.* FROM opd.assessments s JOIN opd.reports r ON r.id=s.report_id
            WHERE r.visit_id=v.id ORDER BY s.assessed_at DESC, s.id DESC LIMIT 1
        ) a ON true
        LEFT JOIN opd.departments dep ON dep.id=a.recommended_department
        WHERE v.visit_state IN ('intake','waiting','review','consulting','emergency')
    """)
    )
    events = unit.repo.rows(
        text("""
        SELECT e.id, e.visit_id, v.token, e.event_kind, e.reason, e.event_at,
               e.old_level, e.new_level, e.details
        FROM opd.audit_events e JOIN opd.visits v ON v.id=e.visit_id
        ORDER BY e.event_at DESC, e.id DESC LIMIT 100
    """)
    )
    return {"items": [dict(r) for r in rows], "events": [dict(e) for e in events]}


@app.get(PREFIX + "/nurse/notifications")
def nurse_notifications(unit: Unit, visit_id: UUID | None = None, identity=require("nurse")):
    if visit_id:
        unit.visits.visit(identity[0], visit_id)
    return {"items": [dict(item) for item in unit.visits.open_alerts(visit_id)]}


@app.post(PREFIX + "/visits/{visit_id}/alerts/{alert_id}/staff-action")
def staff_alert_action(
    visit_id: UUID,
    alert_id: UUID,
    body: workflow.AlertAction,
    unit: Unit,
    identity=require("nurse"),
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return workflow.Workflow(unit.visits).alert_action(identity[0], visit, alert_id, body)


@app.put(PREFIX + "/visits/{visit_id}/nurse-intake")
def correct_intake(
    visit_id: UUID, body: portal.IntakeCorrection, unit: Unit, identity=require("nurse")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return portal.PortalService(unit.visits).correct(identity[0], visit, body)


@app.post(PREFIX + "/visits/{visit_id}/model-review")
def request_model_review(
    *, evidence_only: bool = False,
    visit_id: UUID, body: schemas.Revision, unit: Unit, identity=require("nurse")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return workflow.Workflow(unit.visits).initiate(identity[0], visit, body, evidence_only=evidence_only)


@app.get(PREFIX + "/doctor/records")
def my_records(unit: Unit, identity=require("doctor")):
    return {"items": clinical.records(unit.repo, identity[0])}


@app.get(PREFIX + "/doctor/records/{visit_id}")
def my_record(visit_id: UUID, unit: Unit, identity=require("doctor")):
    return clinical.record(unit.visits, identity[0], visit_id)


@app.patch(PREFIX + "/doctor/availability")
def availability(body: schemas.Availability, unit: Unit, identity=require("doctor")):
    actor = identity[0]["id"]
    unit.repo.one("doctors", account_id=actor, lock=True)
    if unit.repo.one("active_assignments", doctor_id=actor):
        from .errors import conflict

        raise conflict("Finish or transfer the current consultation first.")
    result = unit.visits.set_duty(actor, schemas.Duty(on_duty=body.status == "available"))
    admin.audit(unit.repo, actor, "Duty: " + body.status, actor)
    return result


@app.get(PREFIX + "/doctor/department")
def doctor_department(unit: Unit, department_id: UUID | None = None, identity=require("doctor")):
    return workflow.Workflow(unit.visits).department_dashboard(identity[0], department_id)


@app.post(PREFIX + "/doctor/call-next", status_code=201)
def doctor_call_next(body: workflow.DepartmentInput, unit: Unit, identity=require("doctor")):
    return workflow.Workflow(unit.visits).call_next(identity[0], body)


@app.get(PREFIX + "/doctor/visits/{visit_id}/assessment")
def doctor_assessment(visit_id: UUID, unit: Unit, identity=require("doctor")):
    visit = unit.visits.visit(identity[0], visit_id)
    return workflow.Workflow(unit.visits).doctor_details(identity[0], visit)


@app.get(PREFIX + "/doctor/visits/{visit_id}/transfer-departments")
def doctor_transfer_departments(visit_id: UUID, unit: Unit, identity=require("doctor")):
    visit = unit.visits.visit(identity[0], visit_id)
    admin.check(unit.repo, identity[0], "transfer")
    table = unit.repo.table("departments")
    return {
        "items": [
            dict(row)
            for row in unit.repo.rows(
                table.select()
                .where(table.c.id != visit["department_id"])
                .order_by(table.c.department_name)
            )
        ]
    }


@app.post(PREFIX + "/doctor/visits/{visit_id}/actions")
def doctor_visit_action(
    visit_id: UUID, body: workflow.DoctorAction, unit: Unit, identity=require("doctor")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    if body.action == "transfer":
        admin.check(unit.repo, identity[0], "transfer")
    return workflow.Workflow(unit.visits).doctor_action(identity[0], visit, body)


@app.get(PREFIX + "/analytics")
def hospital_analytics(
    unit: Unit,
    department_id: UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    _identity=require("nurse"),
):
    admin.check(unit.repo, _identity[0], "analytics")
    return workflow.analytics(unit.repo, department_id, start, end)


@app.get(PREFIX + "/me/assignments", response_model=schemas.StaffList)
def my_assignment(unit: Unit, identity=require("doctor")):
    assignment = unit.repo.one("active_assignments", doctor_id=identity[0]["id"])
    visit = unit.repo.one("visits", id=assignment["visit_id"]) if assignment else None
    return {"items": [unit.visits.summary(visit, staff=True)] if visit else []}


@app.get(PREFIX + "/visits/{visit_id}/clinical", response_model=schemas.ClinicalVisit)
def clinical_visit(visit_id: UUID, unit: Unit, identity=require("nurse", "doctor")):
    return unit.visits.clinical(unit.visits.visit(identity[0], visit_id))


@app.get(PREFIX + "/alerts", response_model=schemas.AlertList)
def alerts(
    unit: Unit,
    visit_id: UUID | None = None,
    alert_kind: schemas.AlertKind | None = None,
    _identity=require("nurse"),
):
    return {"items": unit.visits.open_alerts(visit_id, alert_kind)}


@app.post(PREFIX + "/visits/{visit_id}/alerts/{alert_id}/resolve")
def resolve(
    visit_id: UUID, alert_id: UUID, body: schemas.Review, unit: Unit, identity=require("nurse", "doctor")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.resolve(identity[0], visit, alert_id, body)


@app.post(PREFIX + "/visits/{visit_id}/override")
def override(visit_id: UUID, body: schemas.Override, unit: Unit, identity=require("nurse")):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.nurse_override(identity[0], visit, body)


@app.get(PREFIX + "/visits/{visit_id}/audit")
def audit(
    visit_id: UUID,
    unit: Unit,
    limit: PageLimit = 25,
    offset: PageOffset = 0,
    identity=require("nurse"),
):
    unit.visits.visit(identity[0], visit_id)
    keys = (
        "id",
        "event_kind",
        "actor_id",
        "old_level",
        "new_level",
        "reason",
        "event_at",
        "details",
    )
    return {"items": [fields(row, *keys) for row in unit.visits.history(visit_id, limit, offset)]}


@app.get(PREFIX + "/departments")
def departments(unit: Unit, _identity=require("nurse")):
    table = unit.repo.table("departments")
    return {
        "items": [
            dict(row) for row in unit.repo.rows(table.select().order_by(table.c.department_name))
        ]
    }


@app.get(PREFIX + "/doctors")
def doctors(
    unit: Unit,
    department_id: UUID | None = None,
    available: bool | None = None,
    _identity=require("nurse"),
):
    paused = clinical.breaks(unit.repo)
    return {
        "items": [
            dict(row, on_break=not row["on_duty"] and str(row["account_id"]) in paused)
            for row in unit.visits.doctors(department_id, available)
        ]
    }


@app.patch(PREFIX + "/doctors/{doctor_id}/duty")
def doctor_duty(doctor_id: UUID, body: schemas.Duty, unit: Unit, _identity=require("nurse")):
    result = unit.visits.set_duty(doctor_id, body)
    admin.audit(
        unit.repo, _identity[0]["id"], "Duty: available" if body.on_duty else "Duty: off", doctor_id
    )
    return result


@app.post(PREFIX + "/visits/{visit_id}/assignment", status_code=201)
def assign(visit_id: UUID, body: schemas.Assignment, unit: Unit, identity=require("nurse")):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.assign(identity[0], visit, body)


@app.post(PREFIX + "/visits/{visit_id}/complete")
def complete(visit_id: UUID, body: schemas.Revision, unit: Unit, identity=require("nurse")):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.close(identity[0], visit, body, complete=True)


@app.websocket(PREFIX + "/live")
async def live(socket: WebSocket):
    await LIVE.connect(socket)


@app.get(PREFIX + "/patients/lookup")
def lookup_patient(
    unit: Unit, login_name: Annotated[schemas.LoginName, Query()], _identity=require("nurse")
):
    return unit.auth.lookup_patient(walk_in_login(login_name))


@app.post(PREFIX + "/patients", status_code=201)
def create_patient(body: schemas.Credentials, unit: Unit, _identity=require("nurse")):
    if not 12 <= len(body.password) <= 128:
        raise invalid("Use a password with 12–128 characters.")
    return unit.auth.create_patient(walk_in_login(body.login_name), body.password)


@app.post(PREFIX + "/visits/{visit_id}/withdraw")
def withdraw(
    visit_id: UUID, body: schemas.Withdrawal, unit: Unit, identity=require("patient", "nurse")
):
    visit = unit.visits.visit(identity[0], visit_id, lock=True)
    return unit.visits.close(identity[0], visit, body)


@app.get(PREFIX + "/simulations/fixtures")
def fixtures(_identity=require("operator", "admin")):
    return {
        "items": [
            {"fixture_code": code, "label": fixture[0]}
            for code, fixture in simulation.FIXTURES.items()
        ]
    }


@app.post(PREFIX + "/simulations/compare")
def compare(body: schemas.Comparison, identity=worker_access("operator", "admin")):
    if body.fixture_code not in simulation.FIXTURES or len(set(body.doctor_counts)) != 2:
        raise invalid("Select a listed fixture and two different staffing counts.")
    LIMITS.check("simulation", identity[0]["id"], 5)
    if not SIM_SLOT.acquire(blocking=False):
        raise ApiError(
            429, "RATE_LIMITED", "A comparison is already running.", headers={"Retry-After": "5"}
        )
    try:
        if body.fixture_code == "h1_validation":
            from .h1_simulation import experiment

            result = experiment(body.doctor_counts, body.volume, body.surge)
        else:
            result = simulation.compare(body.fixture_code, body.doctor_counts, body.seed)
        if body.department_queues:
            result["departments"] = simulation.department_runs(
                body.doctor_counts, body.seed, body.volume, body.surge
            )
        return result
    finally:
        SIM_SLOT.release()


@app.get(PREFIX + "/admin")
def admin_workspace(unit: Unit, identity=require("admin")):
    return {**admin.workspace(unit.repo), "inference": health()}


@app.post(PREFIX + "/admin/accounts", status_code=201)
@app.put(PREFIX + "/admin/accounts/{account_id}")
def account_save(
    body: admin.Account, unit: Unit, account_id: UUID | None = None, identity=require("admin")
):
    unit.events.append(("staffing", None))
    return admin.save_account(
        unit.repo, admin.authorize_write(unit.repo, identity[1]), body, account_id
    )


@app.post(PREFIX + "/admin/departments", status_code=201)
@app.put(PREFIX + "/admin/departments/{department_id}")
def department_save(
    body: admin.Department, unit: Unit, department_id: UUID | None = None, identity=require("admin")
):
    unit.events.append(("staffing", None))
    return admin.save_department(
        unit.repo, admin.authorize_write(unit.repo, identity[1]), body, department_id
    )


@app.put(PREFIX + "/admin/permissions/{role}/{name}", status_code=204)
def update_permission(
    role: str, name: str, body: admin.Permission, unit: Unit, identity=require("admin")
):
    admin.set_permission(unit.repo, admin.authorize_write(unit.repo, identity[1]), role, name, body)


@app.get(PREFIX + "/me/services/{kind}")
def my_services(
    kind: Literal[
        "opd", "prescriptions", "referrals", "labs", "pharmacy", "appointments", "medicines"
    ],
    unit: Unit,
    response: Response,
    identity=require("patient"),
):
    response.headers["Cache-Control"] = "private, no-store"
    return records.records(unit, identity[0], kind)


@app.get(PREFIX + "/me/documents/{record_id}")
def my_document(record_id: UUID, unit: Unit, identity=require("patient")):
    return records.document(unit.repo, identity[0], record_id)
