from alembic import op

revision = "0002_patient_portal"
down_revision = "0001_opd"


def upgrade():
    op.execute("""
        CREATE TABLE opd.visit_registration_details (
            visit_id UUID PRIMARY KEY REFERENCES opd.visits(id),
            patient_name VARCHAR(120) NOT NULL,
            age SMALLINT NOT NULL CHECK (age BETWEEN 0 AND 130),
            sex VARCHAR(20) NOT NULL,
            contact VARCHAR(32),
            caregiver_name VARCHAR(120)
        )
    """)
    op.execute("""
        CREATE TABLE opd.report_contexts (
            report_id UUID PRIMARY KEY REFERENCES opd.reports(id),
            context JSONB NOT NULL CHECK (jsonb_typeof(context) = 'object')
        )
    """)
    op.execute("""
        CREATE TABLE opd.vital_verifications (
            vital_id UUID PRIMARY KEY REFERENCES opd.vitals(id),
            verified_by UUID NOT NULL REFERENCES opd.accounts(id),
            verified_at TIMESTAMPTZ NOT NULL,
            raw_value VARCHAR(100) NOT NULL,
            unit_text VARCHAR(32) NOT NULL,
            measured_at TIMESTAMPTZ NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE opd.reassessment_requests (
            visit_id UUID NOT NULL REFERENCES opd.visits(id),
            request_id UUID NOT NULL,
            revision_no INTEGER NOT NULL CHECK (revision_no > 0),
            PRIMARY KEY (visit_id, request_id)
        )
    """)


def downgrade():
    op.execute(
        "DROP TABLE opd.reassessment_requests, opd.vital_verifications, "
        "opd.report_contexts, opd.visit_registration_details"
    )
