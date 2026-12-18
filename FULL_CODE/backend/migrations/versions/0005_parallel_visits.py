"""Allow independent visits. The patient/registration key still deduplicates retries."""

from alembic import op

revision = "0005_parallel_visits"
down_revision = "0004_workspace"


def upgrade():
    op.execute("DROP INDEX opd.uq_active_patient")


def downgrade():
    # PostgreSQL refuses rollback if parallel visits still exist. Never delete them.
    op.execute("""
        CREATE UNIQUE INDEX uq_active_patient ON opd.visits (patient_id)
        WHERE visit_state NOT IN ('completed','cancelled','no_show')
    """)
