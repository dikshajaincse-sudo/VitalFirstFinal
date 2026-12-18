from fastapi import Response
from sqlalchemy import text

from .admin import check
from .errors import missing
from .portal import PortalService


def outpatient(unit, user):
    portal = PortalService(unit.visits)
    items = []
    for visit in unit.repo.rows(unit.repo.matching("visits", patient_id=user["id"])):
        if visit["visit_state"] in ("cancelled", "completed", "no_show"):
            continue
        info = portal.patient_tracking(user, visit)
        doctor = unit.repo.connection.scalar(
            text("""
            SELECT coalesce(nullif(a.full_name,''),a.login_name) FROM opd.active_assignments x
            JOIN opd.accounts a ON a.id=x.doctor_id WHERE x.visit_id=:visit
        """),
            {"visit": visit["id"]},
        )
        ahead = info["patients_ahead"]
        items.append(
            dict(
                id=visit["id"],
                reference=visit["token"],
                department=info["department_name"],
                position=ahead + 1 if ahead is not None else None,
                doctor=doctor,
                status=visit["visit_state"],
            )
        )
    return items


def records(unit, user, kind):
    if kind == "opd":
        return outpatient(unit, user)
    return unit.repo.rows(
        text("""
        SELECT id, reference, recorded_at, status, doctor, department,
          CASE WHEN kind!='labs' OR status='Report Generated' THEN description END description,
          sample,test_name,prescription_id,position,medicine,dosage,instructions,prescribed,received,
          (document IS NOT NULL AND (kind IN ('prescriptions','referrals')
           OR (kind='labs' AND status='Report Generated'))) AS available
        FROM opd.portal_records WHERE patient_id=:owner AND kind=:kind ORDER BY recorded_at DESC
    """).bindparams(owner=user["id"], kind=kind)
    )


def document(repo, user, record_id):
    check(repo, user, "download")
    data = repo.connection.scalar(
        text("""
        SELECT document FROM opd.portal_records WHERE patient_id=:owner AND id=:id
          AND (kind IN ('prescriptions','referrals') OR (kind='labs' AND status='Report Generated'))
    """),
        dict(owner=user["id"], id=record_id),
    )
    if not data:
        raise missing("Document unavailable.")
    return Response(
        content=bytes(data),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="{record_id}.pdf"',
        },
    )
