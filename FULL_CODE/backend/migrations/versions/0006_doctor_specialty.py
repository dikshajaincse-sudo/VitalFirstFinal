"""Optional doctor specialty, separate from the authorized department."""
from alembic import op

revision = "0006_doctor_specialty"
down_revision = "0005_parallel_visits"


def upgrade():
    op.execute("ALTER TABLE opd.doctors ADD COLUMN specialty varchar(120)")


def downgrade():
    op.execute("ALTER TABLE opd.doctors DROP COLUMN specialty")
