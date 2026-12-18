from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, StrictBool
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .auth import PASSWORDS, AuthService
from .errors import ApiError, conflict, invalid, missing
from .schemas import Input, LoginName

Role = Literal["patient", "doctor", "nurse", "admin", "operator"]


class Account(Input):
    login_name: LoginName
    full_name: str = Field(max_length=120)
    contact: str = Field(max_length=160)
    role_code: Role
    department_id: UUID | None = None
    specialty: str | None = Field(None, max_length=120)
    enabled: StrictBool
    password: str | None = Field(None, min_length=12, max_length=256)


class Department(Input):
    department_name: LoginName


class Permission(Input):
    allowed: StrictBool


def check(repo, user, name):
    if not repo.connection.scalar(
        text("""
        SELECT allowed FROM opd.role_permissions
        WHERE role_code=:role AND permission=:name
    """),
        dict(role=user["role_code"], name=name),
    ):
        raise ApiError(403, "FORBIDDEN", "This permission is disabled.")


def audit(repo, actor, action, target):
    repo.connection.execute(
        text("""
        INSERT INTO opd.admin_events(actor,action,target) VALUES (:actor,:action,:target)
    """),
        dict(actor=actor, action=action, target=str(target)),
    )


def workspace(repo):
    def rows(sql):
        return repo.rows(text(sql))

    from .clinical import breaks

    paused = breaks(repo)
    result = dict(
        assessments=rows("""
            SELECT count(*) AS total, count(*) FILTER (WHERE details->>'within_target'='true') AS timely,
                   round(avg((details->>'seconds')::numeric),1) AS mean_seconds
            FROM opd.audit_events clock
            WHERE clock.event_kind='review_clock_finished'
              AND coalesce(clock.details->>'decision', (
                SELECT e.event_kind FROM opd.audit_events e
                WHERE e.visit_id=clock.visit_id AND e.event_at >= clock.event_at
                  AND e.event_kind IN ('triage_confirmed','nurse_override','alert_handover','review_clock_started')
                ORDER BY e.event_at, e.id LIMIT 1
              )) IN ('triage_confirmed','nurse_override')
        """)[0],
        users=rows("""
            SELECT a.id,a.login_name,a.full_name,a.contact,a.enabled,a.created_at,a.role_code,
                   d.specialty,d.on_duty, EXISTS(SELECT FROM opd.active_assignments x WHERE x.doctor_id=a.id) occupied, coalesce(d.department_id,a.nurse_department) department_id
            FROM opd.accounts a LEFT JOIN opd.doctors d ON d.account_id=a.id
            ORDER BY a.login_name"""),
        departments=rows("SELECT * FROM opd.departments ORDER BY department_name"),
        permissions=rows("SELECT * FROM opd.role_permissions ORDER BY role_code"),
        queues=rows("""
            SELECT coalesce(d.department_name,'Unassigned') department, v.visit_state, count(*) total
            FROM opd.visits v LEFT JOIN opd.departments d ON d.id=v.department_id
            WHERE v.visit_state NOT IN ('completed','cancelled','no_show')
            GROUP BY 1,2 ORDER BY 1,2"""),
        events=rows("""
            SELECT e.id,a.login_name,e.action,e.target,e.occurred_at
            FROM opd.admin_events e JOIN opd.accounts a ON e.actor=a.id
            ORDER BY e.id DESC LIMIT 200"""),
    )

    result["users"] = [
        dict(r, on_break=not r["on_duty"] and str(r["id"]) in paused) for r in result["users"]
    ]
    return result


def authorize_write(repo, session):
    # Serialize changes and recheck the actor after waiting for other administrators.
    repo.connection.execute(text("SELECT pg_advisory_xact_lock(360004)"))
    actor, _ = AuthService(repo).from_session(session["id"])
    if actor["role_code"] != "admin":
        raise ApiError(403, "FORBIDDEN", "Administrator access required.")
    return actor["id"]


def save_account(repo, actor, body, account_id=None):
    old = repo.one("accounts", id=account_id, lock=True) if account_id else None
    if account_id and not old:
        raise missing("Account unavailable.")
    role = body.role_code
    dept = body.department_id
    if role == "doctor" and not dept:
        raise invalid("Select a department for this doctor.")
    if dept and (role not in ("doctor", "nurse") or not repo.one("departments", id=dept)):
        raise invalid("Check the selected department.")
    if not old and (role == "patient" or not body.password or not body.full_name.strip()):
        raise invalid("Provide a staff name and password. Use intake for new patients.")
    changed = old and role != old["role_code"]
    if old:
        if changed and "patient" in (role, old["role_code"]):
            raise conflict("Patient identities must remain separate from staff accounts.")
        if body.password:
            raise invalid("Account edits do not accept passwords.")
        if old["role_code"] == "admin" and (changed or not body.enabled):
            if not repo.connection.scalar(
                text("""
                SELECT count(*) FROM opd.accounts WHERE enabled AND role_code='admin' AND id<>:id
            """),
                {"id": account_id},
            ):
                raise conflict("Keep at least one active administrator.")
        if actor == account_id and (changed or not body.enabled):
            raise conflict("Another administrator must change your access.")
    doctor = repo.one("doctors", account_id=account_id, lock=True) if old else None
    if doctor and (changed or not body.enabled or doctor["department_id"] != dept):
        if repo.one("active_assignments", doctor_id=account_id):
            raise conflict("Finish the active consultation before changing this assignment.")
    values = dict(
        login_name=body.login_name,
        full_name=body.full_name.strip(),
        contact=body.contact.strip(),
        role_code=role,
        enabled=body.enabled,
        nurse_department=dept if role == "nurse" else None,
    )
    try:
        if old:
            repo.update("accounts", {"id": account_id}, **values)
            if (
                changed
                or old["enabled"] != body.enabled
                or (doctor and doctor["department_id"] != dept)
            ):
                repo.connection.execute(
                    text("""
                    UPDATE opd.sessions SET revoked_at=now() WHERE account_id=:id AND revoked_at IS NULL
                """),
                    {"id": account_id},
                )
        else:
            account_id = repo.insert(
                "accounts", **values, password_hash=PASSWORDS.hash(body.password)
            )["id"]
        if role == "doctor":
            specialty = (body.specialty or "").strip() or None
            if doctor and "specialty" not in body.model_fields_set:
                specialty = doctor["specialty"]
            if doctor:
                repo.update(
                    "doctors",
                    {"account_id": account_id},
                    department_id=dept,
                    specialty=specialty,
                    on_duty=doctor["on_duty"] and body.enabled,
                )
            else:
                repo.insert(
                    "doctors", account_id=account_id, department_id=dept, specialty=specialty
                )
        elif doctor:
            repo.delete("doctors", account_id=account_id)
    except IntegrityError as exc:
        raise conflict("Check for an existing login or active assignment.") from exc
    fields = [key for key in values if old and values[key] != old[key]]
    if doctor and dept != doctor["department_id"]:
        fields.append("department_id")
    if doctor and role == "doctor" and doctor["specialty"] != specialty:
        fields.append("specialty")
    action = "Updated " + (", ".join(fields) or "account") if old else "Created account"
    audit(repo, actor, f"{action} ({role}, {'active' if body.enabled else 'inactive'})", account_id)
    return {"id": account_id}


def save_department(repo, actor, body, department_id=None):
    try:
        if department_id:
            if not repo.one("departments", id=department_id):
                raise missing("Department unavailable.")
            repo.update("departments", {"id": department_id}, **body.model_dump())
            audit(repo, actor, "Renamed department", department_id)
        else:
            department_id = repo.insert("departments", **body.model_dump())["id"]
            audit(repo, actor, "Created department", department_id)
    except IntegrityError as exc:
        raise conflict("Department name already in use.") from exc
    return {"id": department_id}


def set_permission(repo, actor, role, name, body):
    result = repo.connection.execute(
        text("""
        UPDATE opd.role_permissions SET allowed=:allowed
        WHERE role_code=:role AND permission=:name
    """),
        dict(role=role, name=name, allowed=body.allowed),
    )
    if not result.rowcount:
        raise missing("Permission unavailable.")
    repo.connection.execute(
        text("""
        UPDATE opd.sessions SET revoked_at=now() WHERE revoked_at IS NULL
        AND account_id IN (SELECT id FROM opd.accounts WHERE role_code=:role)
    """),
        dict(role=role),
    )
    audit(repo, actor, ("Enabled " if body.allowed else "Disabled ") + name, role)


if __name__ == "__main__":
    import os

    from .db import Repository, engine

    with engine().begin() as conn:
        repo = Repository(conn)
        conn.execute(text("SELECT pg_advisory_xact_lock(360004)"))
        if repo.one("accounts", role_code="admin", enabled=True):
            raise SystemExit("An active administrator already exists.")
        uid = uuid4()
        credentials = Account(
            login_name=os.environ["ADMIN_LOGIN"],
            full_name="Administrator",
            contact="",
            role_code="admin",
            enabled=True,
            password=os.environ["ADMIN_PASSWORD"],
        )
        repo.insert(
            "accounts",
            id=uid,
            login_name=credentials.login_name,
            full_name=credentials.full_name,
            role_code="admin",
            password_hash=PASSWORDS.hash(credentials.password),
        )
        audit(repo, uid, "Initialized administrator", uid)
