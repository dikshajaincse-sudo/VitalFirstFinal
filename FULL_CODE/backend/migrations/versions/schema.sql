CREATE SCHEMA opd;
SET LOCAL search_path TO opd;

CREATE TABLE accounts (
  id UUID PRIMARY KEY,
  login_name VARCHAR(100) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role_code VARCHAR(20) NOT NULL
    CHECK (role_code IN ('patient','nurse','doctor','operator')),
  enabled BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE sessions (
  id UUID PRIMARY KEY,
  account_id UUID NOT NULL,
  secret_digest CHAR(64) NOT NULL UNIQUE,
  issued_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ NULL,
  CHECK (expires_at > issued_at),
  FOREIGN KEY (account_id) REFERENCES accounts(id)
);

CREATE TABLE socket_tickets (
  ticket_digest CHAR(64) PRIMARY KEY,
  session_id UUID NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  used_at TIMESTAMPTZ NULL,
  FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE TABLE departments (
  id UUID PRIMARY KEY,
  department_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE doctors (
  account_id UUID PRIMARY KEY,
  department_id UUID NOT NULL,
  on_duty BOOLEAN NOT NULL DEFAULT FALSE,
  FOREIGN KEY (account_id) REFERENCES accounts(id),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE visits (
  id UUID PRIMARY KEY,
  patient_id UUID NOT NULL,
  registration_id UUID NOT NULL,
  token VARCHAR(32) NOT NULL UNIQUE,
  arrived_at TIMESTAMPTZ NOT NULL,
  visit_state VARCHAR(20) NOT NULL
    CHECK (visit_state IN ('intake','waiting','review','emergency','consulting','completed','cancelled','no_show')),
  priority_level SMALLINT NULL CHECK (priority_level BETWEEN 1 AND 5),
  department_id UUID NULL,
  review_due_at TIMESTAMPTZ NULL,
  completed_at TIMESTAMPTZ NULL,
  withdrawn_at TIMESTAMPTZ NULL,
  withdrawal_reason TEXT NULL,
  assessment_pending BOOLEAN NOT NULL DEFAULT FALSE,
  revision_no INTEGER NOT NULL DEFAULT 1 CHECK (revision_no > 0),
  CHECK (visit_state <> 'waiting' OR priority_level IS NOT NULL),
  CHECK ((visit_state = 'completed' AND completed_at IS NOT NULL)
      OR (visit_state <> 'completed' AND completed_at IS NULL)),
  CHECK ((visit_state IN ('cancelled','no_show') AND withdrawn_at IS NOT NULL
          AND withdrawn_at >= arrived_at AND withdrawal_reason IS NOT NULL AND btrim(withdrawal_reason) <> '')
      OR (visit_state NOT IN ('cancelled','no_show') AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)),
  CHECK (visit_state NOT IN ('completed','cancelled','no_show')
         OR (review_due_at IS NULL AND NOT assessment_pending)),
  CHECK (completed_at IS NULL OR completed_at >= arrived_at),
  UNIQUE (patient_id, registration_id),
  FOREIGN KEY (patient_id) REFERENCES accounts(id),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE active_assignments (
  visit_id UUID PRIMARY KEY,
  doctor_id UUID NOT NULL UNIQUE,
  assigned_at TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (visit_id) REFERENCES visits(id),
  FOREIGN KEY (doctor_id) REFERENCES doctors(account_id)
);

CREATE TABLE reports (
  id UUID PRIMARY KEY,
  visit_id UUID NOT NULL,
  submitted_by UUID NOT NULL,
  request_id UUID NOT NULL,
  input_mode VARCHAR(10) NOT NULL CHECK (input_mode IN ('voice','text','vitals')),
  language_tag VARCHAR(35) NULL,
  confirmed_text TEXT NULL,
  answers JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(answers) = 'object'),
  reported_at TIMESTAMPTZ NOT NULL,
  UNIQUE (submitted_by, request_id),
  UNIQUE (visit_id, id),
  FOREIGN KEY (visit_id) REFERENCES visits(id),
  FOREIGN KEY (submitted_by) REFERENCES accounts(id)
);

CREATE TABLE vitals (
  id UUID PRIMARY KEY,
  report_id UUID NOT NULL,
  vital_name VARCHAR(64) NOT NULL,
  raw_value VARCHAR(100) NULL,
  unit_text VARCHAR(32) NULL,
  measured_at TIMESTAMPTZ NULL,
  validation_state VARCHAR(16) NOT NULL
    CHECK (validation_state IN ('valid','missing','flagged')),
  CHECK (validation_state <> 'valid' OR
    (raw_value IS NOT NULL AND unit_text IS NOT NULL AND measured_at IS NOT NULL)),
  FOREIGN KEY (report_id) REFERENCES reports(id)
);

CREATE TABLE visit_questions (
  visit_id UUID NOT NULL REFERENCES visits(id),
  question_key VARCHAR(80) NOT NULL,
  language_tag VARCHAR(2) NOT NULL CHECK (language_tag IN ('en','hi','te')),
  prompt TEXT NOT NULL CHECK (btrim(prompt) <> ''),
  answer_type VARCHAR(10) NOT NULL CHECK (answer_type IN ('string','boolean')),
  issued_at TIMESTAMPTZ NOT NULL,
  closed_at TIMESTAMPTZ NULL,
  answer_report_id UUID NULL,
  PRIMARY KEY (visit_id, question_key),
  CHECK (closed_at IS NULL OR closed_at >= issued_at),
  CHECK (answer_report_id IS NULL OR closed_at IS NOT NULL),
  FOREIGN KEY (visit_id, answer_report_id) REFERENCES reports(visit_id, id)
);

CREATE TABLE assessments (
  id UUID PRIMARY KEY,
  report_id UUID NOT NULL,
  source_kind VARCHAR(12) NOT NULL CHECK (source_kind IN ('model','rules','nurse','demo')),
  suggested_level SMALLINT NULL CHECK (suggested_level BETWEEN 1 AND 5),
  outcome VARCHAR(12) NOT NULL CHECK (outcome IN ('routine','review','emergency')),
  reason TEXT NOT NULL CHECK (btrim(reason) <> ''),
  based_on_revision INTEGER NOT NULL CHECK (based_on_revision > 0),
  assessed_at TIMESTAMPTZ NOT NULL,
  CHECK (outcome <> 'routine' OR suggested_level IS NOT NULL),
  FOREIGN KEY (report_id) REFERENCES reports(id)
);

CREATE TABLE alerts (
  id UUID PRIMARY KEY,
  visit_id UUID NOT NULL,
  alert_kind VARCHAR(16) NOT NULL
    CHECK (alert_kind IN ('emergency','overdue','staffing','review')),
  reason TEXT NOT NULL CHECK (btrim(reason) <> ''),
  opened_at TIMESTAMPTZ NOT NULL,
  resolved_at TIMESTAMPTZ NULL,
  resolved_by UUID NULL,
  CHECK ((resolved_at IS NULL AND resolved_by IS NULL) OR
    (resolved_at IS NOT NULL AND resolved_by IS NOT NULL AND resolved_at >= opened_at)),
  FOREIGN KEY (visit_id) REFERENCES visits(id),
  FOREIGN KEY (resolved_by) REFERENCES accounts(id)
);

CREATE TABLE audit_events (
  id UUID PRIMARY KEY,
  visit_id UUID NOT NULL,
  actor_id UUID NULL,
  details JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(details) = 'object'),
  event_kind VARCHAR(40) NOT NULL,
  old_level SMALLINT NULL CHECK (old_level BETWEEN 1 AND 5),
  new_level SMALLINT NULL CHECK (new_level BETWEEN 1 AND 5),
  reason TEXT NOT NULL,
  event_at TIMESTAMPTZ NOT NULL,
  CHECK (CHAR_LENGTH(TRIM(reason)) > 0),
  CHECK (event_kind <> 'nurse_override' OR actor_id IS NOT NULL),
  FOREIGN KEY (visit_id) REFERENCES visits(id),
  FOREIGN KEY (actor_id) REFERENCES accounts(id)
);
SET LOCAL search_path TO opd;
CREATE UNIQUE INDEX uq_active_patient ON visits (patient_id)
  WHERE visit_state NOT IN ('completed','cancelled','no_show');
CREATE UNIQUE INDEX uq_open_alert ON alerts (visit_id, alert_kind)
  WHERE resolved_at IS NULL;
CREATE INDEX ix_queue ON visits (visit_state, priority_level, arrived_at, id);
CREATE INDEX ix_deadlines ON visits (visit_state, review_due_at);
CREATE INDEX ix_patient ON visits (patient_id, arrived_at);
CREATE INDEX ix_doctors ON doctors (department_id, on_duty);
CREATE INDEX ix_reports ON reports (visit_id, reported_at);
CREATE INDEX ix_readings ON vitals (report_id);
CREATE INDEX ix_assessments ON assessments (report_id, assessed_at);
CREATE INDEX ix_open_alerts ON alerts (resolved_at, alert_kind, opened_at);

CREATE INDEX ix_history ON audit_events (visit_id, event_at);
CREATE INDEX ix_sessions ON sessions (account_id, expires_at);
CREATE INDEX ix_tickets ON socket_tickets (session_id, expires_at);

