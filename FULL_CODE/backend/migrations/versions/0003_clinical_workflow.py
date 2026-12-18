from alembic import op

revision = "0003_clinical_workflow"
down_revision = "0002_patient_portal"


def upgrade():
    op.execute("""
        ALTER TABLE opd.alerts
          ADD COLUMN report_id UUID,
          ADD COLUMN source VARCHAR(24),
          ADD COLUMN rule_code VARCHAR(40),
          ADD COLUMN acknowledged_at TIMESTAMPTZ,
          ADD COLUMN acknowledged_by UUID REFERENCES opd.accounts(id),
          ADD COLUMN handed_over_at TIMESTAMPTZ,
          ADD COLUMN handed_over_by UUID REFERENCES opd.accounts(id),
          ADD COLUMN handover_note TEXT,
          ADD CONSTRAINT alert_visit_report FOREIGN KEY (visit_id, report_id)
              REFERENCES opd.reports(visit_id, id)
    """)
    op.execute("""
        ALTER TABLE opd.reassessment_requests
          ADD COLUMN alert_id UUID REFERENCES opd.alerts(id),
          ADD COLUMN requested_at TIMESTAMPTZ
    """)
    op.execute("""
        UPDATE opd.alerts
        SET source = 'reassessment'
        WHERE alert_kind = 'review' AND reason = 'Patient requested reassessment.'
    """)
    op.execute("""
        UPDATE opd.reassessment_requests AS request
        SET alert_id = alert.id, requested_at = alert.opened_at
        FROM opd.alerts AS alert
        WHERE alert.visit_id = request.visit_id
          AND alert.source = 'reassessment' AND alert.resolved_at IS NULL
    """)
    op.execute("""
        ALTER TABLE opd.visit_registration_details ADD COLUMN nurse_correction JSONB
    """)
    op.execute("""
        ALTER TABLE opd.assessments
          ADD COLUMN recommended_department UUID REFERENCES opd.departments(id),
          ADD COLUMN uncertainty DOUBLE PRECISION CHECK (uncertainty BETWEEN 0 AND 1),
          ADD COLUMN abstained BOOLEAN NOT NULL DEFAULT FALSE,
          ADD COLUMN rule_code VARCHAR(40)
    """)
    op.execute("""
        ALTER TABLE opd.active_assignments
          ADD COLUMN called_at TIMESTAMPTZ,
          ADD COLUMN started_at TIMESTAMPTZ
    """)


def downgrade():
    for table, columns in {
        "active_assignments": ["called_at", "started_at"],
        "assessments": ["recommended_department", "uncertainty", "abstained", "rule_code"],
        "visit_registration_details": ["nurse_correction"],
        "reassessment_requests": ["alert_id", "requested_at"],
        "alerts": [
            "report_id",
            "source",
            "rule_code",
            "acknowledged_at",
            "acknowledged_by",
            "handed_over_at",
            "handed_over_by",
            "handover_note",
        ],
    }.items():
        for column in columns:
            op.drop_column(table, column, schema="opd")
