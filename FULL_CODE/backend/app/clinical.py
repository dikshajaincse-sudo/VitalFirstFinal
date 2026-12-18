"""Doctor-specific record access and operational summaries."""

from sqlalchemy import text

from .errors import missing
from .visits import fields

# Old completions may lack doctor_id. Use the final documented allocation.
RECORDS = """
 SELECT v.id, v.token, v.arrived_at,v.completed_at,v.priority_level,d.department_name,
        coalesce(r.nurse_correction->>'patient_name',r.patient_name) AS name,
        (SELECT max(event_at) FROM opd.audit_events e WHERE e.visit_id=v.id
         AND event_kind='consultation_started' AND event_at>=a.event_at) started_at,
        EXISTS(SELECT FROM opd.alerts WHERE visit_id=v.id AND alert_kind='emergency') critical
 FROM opd.visits v
 JOIN opd.departments d ON v.department_id=d.id
 LEFT JOIN opd.visit_registration_details r ON r.visit_id=v.id
 JOIN LATERAL (SELECT details->>'doctor_id' AS doctor,event_at FROM opd.audit_events
     WHERE visit_id=v.id AND event_kind='doctor_assigned' ORDER BY event_at DESC LIMIT 1) a ON true
 WHERE v.visit_state='completed' AND a.doctor=:doctor
"""


def records(repo, user, visit_id=None):
    query = RECORDS + (" AND v.id=:visit" if visit_id else "") + " ORDER BY v.completed_at DESC"
    return [
        dict(r)
        for r in repo.connection.execute(
            text(query), dict(doctor=str(user["id"]), visit=visit_id)
        ).mappings()
    ]


def timeline(visits, visit_id):
    return [
        fields(
            r,
            "id",
            "event_at",
            "event_kind",
            "old_level",
            "new_level",
            "actor_id",
            "reason",
            "details",
        )
        for r in visits.history(visit_id, None, 0)
    ][::-1]


def record(visits, user, visit_id):
    result = records(visits.repo, user, visit_id)
    if not result:
        raise missing()
    return {**result[0], "timeline": timeline(visits, visit_id)}


def breaks(repo):
    return {
        r.target
        for r in repo.rows(
            text("""
        SELECT * FROM (SELECT DISTINCT ON (target) target,action FROM opd.admin_events
          WHERE action IN ('Duty: break','Duty: available','Duty: off') ORDER BY target,id DESC) t
        WHERE action='Duty: break'
    """)
        )
    }


def department_signals(repo, dept):
    # Only operational data for unassigned patients. Charts require assignment.
    return [
        dict(r)
        for r in repo.connection.execute(
            text("""
    SELECT v.token,v.visit_state,v.priority_level,v.arrived_at,v.review_due_at,
      CASE WHEN a.started_at IS NOT NULL THEN 'Started' WHEN a.doctor_id IS NOT NULL THEN 'Allocated' END phase,
      al.rule_code,al.opened_at,al.acknowledged_at,
      last_action.event_kind latest_event, last_action.event_at
    FROM opd.visits v LEFT JOIN opd.active_assignments a ON v.id=a.visit_id
    LEFT JOIN LATERAL (SELECT event_kind,event_at FROM opd.audit_events WHERE visit_id=v.id
        ORDER BY event_at DESC,id DESC LIMIT 1) last_action ON true
    LEFT JOIN opd.alerts al ON al.visit_id=v.id AND al.alert_kind='emergency' AND al.resolved_at IS NULL
    WHERE v.department_id=:dept AND v.visit_state IN ('consulting','emergency','waiting','review')
    ORDER BY v.arrived_at
    """),
            dict(dept=dept),
        ).mappings()
    ]
