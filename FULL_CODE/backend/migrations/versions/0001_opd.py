from pathlib import Path

from alembic import op

revision = "0001_opd"
down_revision = None


def upgrade():
    ddl = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    for statement in ddl.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute("DROP SCHEMA opd CASCADE")
