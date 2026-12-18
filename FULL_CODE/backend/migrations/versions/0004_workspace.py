from alembic import op

revision = "0004_workspace"
down_revision = "0003_clinical_workflow"


def upgrade():
    op.execute("""
        ALTER TABLE opd.accounts
          DROP CONSTRAINT accounts_role_code_check,
          ADD CONSTRAINT accounts_role_code_check CHECK
            (role_code IN ('patient','nurse','doctor','operator','admin')),
          ADD COLUMN full_name varchar(120),
          ADD COLUMN contact varchar(160),
          ADD COLUMN nurse_department uuid REFERENCES opd.departments(id),
          ADD COLUMN created_at timestamptz;
        ALTER TABLE opd.accounts ALTER COLUMN created_at SET DEFAULT now();
        CREATE TABLE opd.role_permissions (
          role_code text NOT NULL, permission text NOT NULL,
          allowed boolean NOT NULL DEFAULT true,
          PRIMARY KEY(role_code,permission)
        );
        INSERT INTO opd.role_permissions(role_code,permission) VALUES
          ('doctor','transfer'),('nurse','analytics'),('patient','download');
        CREATE TABLE opd.admin_events (
          id bigserial PRIMARY KEY, actor uuid NOT NULL REFERENCES opd.accounts(id),
          action text NOT NULL, target text NOT NULL, occurred_at timestamptz DEFAULT now()
        );
        CREATE TABLE opd.portal_records (
          id uuid PRIMARY KEY, patient_id uuid NOT NULL REFERENCES opd.accounts(id),
          kind text NOT NULL CHECK(kind IN ('prescriptions','referrals','labs','pharmacy','appointments','medicines')),
          reference text NOT NULL, recorded_at timestamptz NOT NULL,
          status text, doctor text, department text, description text,
          sample text, test_name text, prescription_id text, position integer,
          medicine text, dosage text, instructions text, prescribed numeric, received numeric,
          document bytea,
          CHECK(kind <> 'labs' OR (sample IS NOT NULL AND status IS NOT NULL AND
            status IN ('Requisition Raised','Sample Collected','Processing','Report Generated')))
        );
        CREATE INDEX portal_owner ON opd.portal_records(patient_id,kind,recorded_at);
    """)


def downgrade():
    raise RuntimeError("Archive workspace data before a manual rollback.")
