# VitalFirst 360 | API_CONTRACT.md

> **Coordinated draft 1.1 · Approved by Antra on 2026-12-15.** Use synthetic data only. Review these four specifications together. Do not start backend code, migrations, workers or integrations until the owner explicitly approves API_CONTRACT.md. No clinical rule or performance result is validated here.

**Reading guide.** Requirements (historical reference) defines behaviour, architecture (historical reference) assigns responsibilities, database (historical reference) defines storage and [API contract](./API_CONTRACT.md) defines messages. Keep PROJECT_CONTEXT.md as background. The proposed interactive simulation extends its separate SimPy workflow. If a conflict remains, stop the affected work and ask the owner.

**Version 1.1 draft · APPROVED**

**Stop here before coding.** The project owner must explicitly approve this version. Until then, review the contract and use static examples only. Do not implement routes, database migrations, authentication, background jobs, WebSocket handlers or integrations. A generated file, silence or a passing example is not approval. Record the approver, version and date below. Submit later contract changes for approval before implementing them.

| Decision | Approver | Date | Version |
| --- | --- | --- | --- |
| Approved | Antra | 2026-12-15 | 1.1 draft |

## How to use this contract

React sends requests to FastAPI. FastAPI alone accesses PostgreSQL on Supabase. A request body carries submitted data. A path variable identifies a resource. A query parameter filters a result. The response tells the screen what it may display.

| Companion document | What this contract follows |
| --- | --- |
| PROJECT_CONTEXT.md (historical reference) | One backend, live updates, synthetic cases and separate simulation |
| REQUIREMENTS.md (historical reference) | FR-01 through FR-09, four roles and acceptance tests |
| ARCHITECTURE.md (historical reference) | Expiring sessions, single-use socket tickets and rule-first assessment |
| DATABASE.md (historical reference) | Field names, queue states, retry keys, assignment locks and revision checks |

**Proposed decisions for approval.** Review route names, the example voice limits, access boundaries and status codes. Confirm the proposed English, Hindi and Telugu support, demo safety rules, urgency meanings, review intervals, session lifetimes and wait-estimate policy separately. Never infer thresholds from examples. Until clinical rules are agreed, use labelled synthetic fixtures only. This document authorizes no deployment.

### Typical screen flow

1. Sign in. A patient opens their active visit or registers once. A nurse can assist an existing synthetic patient.
2. For voice input, request a transcript and allow correction. Submit confirmed symptoms or new readings. Follow-up answers go in a new report on the same visit.
3. Show the saved status. Emergency triggers bypass the routine list immediately. Never wait for a model, a doctor match or an optional follow-up before raising a known emergency.
4. Staff review alerts, record decisions, assign an available doctor and complete the consultation. Live messages tell each authorized screen when to fetch fresh data.

## Shared rules for every endpoint

- All paths below include the /api/v1 prefix. Use HTTPS and JSON unless specified. Return JSON except where explicitly empty. Use UTF-8, UTC ISO 8601 timestamps and UUID strings for record IDs. A display token such as VF-104 never grants access.
- **Session** means Authorization: Bearer {opaque-session-secret}. Store the secret in browser memory and only its digest on the server. Reject expired, disabled or revoked sessions. Never log credentials, audio or complaints. A reload requires login again.
- Only listed fields are allowed. Sample request fields are required unless marked optional. Trim ordinary text, reject blank required text and preserve passwords exactly. Reject malformed JSON with 400, unsupported media with 415 and invalid fields or query values with 422. Use 200 for reads and completed updates, 201 for creations and 204 for an empty success.
- All HTTP routes may return 429 RATE_LIMITED, 500 INTERNAL_ERROR or 503 UNAVAILABLE. Protected routes also return 401 INVALID_SESSION or 403 FORBIDDEN for a disallowed role. Use 404 NOT_FOUND for an absent or inaccessible individual record to avoid disclosing another patient's visit. These shared codes supplement each entry. All errors use the same envelope shown below. Optional field_errors maps field names to messages. Never return SQL, stack traces or another patient's details.
- For a failed emergency submission show a clear failure and direct the user to staff immediately. Never claim a failed write succeeded. Retry network failures with the original registration_id or request_id. After an uncertain staff write, fetch current state before retrying.
- For staff changes to existing visits, expected_revision is the last positive integer revision_no read by the client. Lock and compare before writing. On 409 STALE_REVISION, refresh and require the user to reconsider. Do not auto-replay an override. A new patient symptom report must be evaluated against the latest state even when the screen is stale.
- Each visit change saves related records, audit and revision together. Start visits at revision 1. Publish after commit only. Discard late model decisions based on an older revision. Never silently clear a nurse decision or emergency. A timer checks missed reviews even without traffic. Keep one open alert per kind per visit. The routine review timer applies to intake, review and waiting visits. A screened emergency stays visible until explicit review.
- Access applies to every nested object and live event. Patients see only their own public visit data. Nurses see the authorized OPD queue. Doctors see only current assignments. Operators use only the isolated simulation endpoints and ordinary login and logout. No public signup, raw inference or timer endpoint.
- Array responses contain only the records in scope. This prototype returns the complete filtered set unless a limit is specified. Required IDs in paths are UUIDs. Example IDs are synthetic. Examples are independent snapshots, not a single sequence of revisions.

### Shared field definitions

- visit_state is intake, waiting, review, emergency, consulting, completed, cancelled or no_show. The patient display uses plain-language labels. estimated_wait_minutes is a nonnegative integer or null when unavailable. priority_level is 1–5 or null before assessment. Smaller numbers come first. department_id, doctor_id and review_due_at may be null.
- Every ID field refers to a UUID except the human-readable token and opaque authentication credentials. The server issues IDs except registration_id and request_id, which clients generate once per submission. Clients never submit a revision_no directly. Use expected_revision on the specified staff actions.
- Every 409 involving an outdated expected_revision uses STALE_REVISION. Other conflicts use REQUEST_CONFLICT, INVALID_STATE, DOCTOR_BUSY or OPEN_ALERTS as applicable. The 422 code is VALIDATION_ERROR. Use BAD_REQUEST for 400 and UNSUPPORTED_MEDIA for 415. All examples illustrate the wire format. Do not seed credentials from the examples.
- A follow-up question contains a key, answer_type (string or boolean) and localized prompt. Answer using a string or boolean keyed by that key. Allow only keys issued for this visit. Include a warning string for each questionable reading. If the client cannot correct a reading, preserve the original and flag the case for review.
- Nurse-assisted registration uses an existing patient UUID from exact lookup or walk-in creation. No directory browsing. The nurse controls staff duty.

### Operational defaults proposed for approval

- Session limit 60 minutes absolute. Tickets expire after 30 seconds or at session expiry. Apply proposed limits per rolling minute: 10 login attempts per client address, 10 audio submissions and 5 simulations per account. Return 429 and Retry-After in seconds. Never queue urgent reports behind audio or simulation work. A failed report always displays the staff fallback.
- List pagination applies to API 7 and 16 only. The same limit and offset defaults apply to both. Stop on a short page. Audit order uses event_at then id descending. Visit history uses arrived_at then id descending. Never paginate away an unresolved urgent alert.
- Any registration or report replay with a matching key and identical normalized data returns 200 with existing IDs and current authorized state. Compare before rejecting a terminal visit. Never duplicate the record. Different report content under the same key returns 409 REQUEST_CONFLICT. A conflict with a new registration key returns 409 ACTIVE_VISIT.
- API 9 is the entry point for the internal inference contract in ARCHITECTURE.md section 7. Do not expose an unrestricted prediction route. Submit corrections as new reports. A pending unscored case remains visible in review. A new emergency while consulting retains consulting and raises an urgent alert. Pending work never clears a previously committed emergency.
- For API 14, resolving a review alert records staff acknowledgement. Use API 15 to give a reviewed patient a routine level. An active emergency can only leave emergency through explicit nurse review or confirmed assignment. API 20 may start a consultation while an alert remains open. API 21 requires resolution first.
- For all entries, Authentication identifies the required session. Authorization specifies which resources the caller may access. Identity and ownership always come from server-side records.

### Shared error example

```json
{"error":{"code":"VALIDATION_ERROR","message":"Check the highlighted fields.","field_errors":{"reason":"Enter a reason."}}}
```

## Endpoint directory

| # | Method | Endpoint | Purpose |
| --- | --- | --- | --- |
| 1 | GET | /api/v1/health | Check service readiness |
| 2 | POST | /api/v1/auth/login | Sign in with a synthetic account |
| 3 | POST | /api/v1/auth/logout | Revoke the current session |
| 4 | POST | /api/v1/auth/socket-ticket | Request a single-use live connection ticket |
| 5 | POST | /api/v1/transcriptions | Convert speech to editable text |
| 6 | POST | /api/v1/visits | Register one OPD visit |
| 7 | GET | /api/v1/me/visits | Recover my visits after login |
| 8 | GET | /api/v1/visits/{visit_id} | Read the patient-facing visit summary |
| 9 | POST | /api/v1/visits/{visit_id}/reports | Submit confirmed symptoms or vital signs |
| 10 | GET | /api/v1/queue | Load the nurse queue and unassigned cases |
| 11 | GET | /api/v1/me/assignments | View my current consultation |
| 12 | GET | /api/v1/visits/{visit_id}/clinical | Read assessment details and routing reasons |
| 13 | GET | /api/v1/alerts | List open alerts for nurse review |
| 14 | POST | /api/v1/visits/{visit_id}/alerts/{alert_id}/resolve | Record explicit review of one alert |
| 15 | POST | /api/v1/visits/{visit_id}/override | Record a nurse priority decision |
| 16 | GET | /api/v1/visits/{visit_id}/audit | Read the visit change history |
| 17 | GET | /api/v1/departments | List routing departments |
| 18 | GET | /api/v1/doctors | Find doctors and check availability |
| 19 | PATCH | /api/v1/doctors/{doctor_id}/duty | Set a doctor on or off duty |
| 20 | POST | /api/v1/visits/{visit_id}/assignment | Confirm a department and doctor |
| 21 | POST | /api/v1/visits/{visit_id}/complete | Close a consultation and release its slot |
| 22 | GET upgrade | /api/v1/live | Receive authorized changes |
| 23 | GET | /api/v1/patients/lookup | Find one synthetic patient by exact login |
| 24 | POST | /api/v1/patients | Create a walk-in patient account |
| 25 | POST | /api/v1/visits/{visit_id}/withdraw | Cancel a visit or record a no-show |
| 26 | GET | /api/v1/simulations/fixtures | List allowed synthetic simulation inputs |
| 27 | POST | /api/v1/simulations/compare | Compare two policies at two staffing levels |

## Health and sessions

### 1. Check service readiness

- **Endpoint** — /api/v1/health
- **HTTP Method** — GET
- **Description** — Check service readiness
- **Authentication** — Public
- **Authorization** — Public readiness information only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — status is ready or degraded. Component values are ready or unavailable.
- **Error Response** — 503 — Core service unavailable. 
- **Validation Rules** — Expose coarse readiness only. A missing model permits degraded operation if rules and nurse review remain available.
- **Status Codes** — 200, 503 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "status": "ready",
  "database": "ready",
  "models": "ready"
}
```

Error

```json
{
  "error": {
    "code": "UNAVAILABLE",
    "message": "Core service unavailable."
  }
}
```

### 2. Sign in with a synthetic account

- **Endpoint** — /api/v1/auth/login
- **HTTP Method** — POST
- **Description** — Sign in with a synthetic account
- **Authentication** — Public
- **Authorization** — Public login for enabled demo accounts.
- **Request Body** — login_name, password (JSON, types below)
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Return an opaque bearer credential, expiry, account ID and role (patient, nurse, doctor or operator).
- **Error Response** — 401 — Sign-in failed. 
- **Validation Rules** — Login name 1–100 characters. Verify password hash and enabled account. Use one generic failure message.
- **Status Codes** — 200, 401 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "login_name": "demo_nurse",
  "password": "example-only"
}
```

Success

```json
{
  "session_token": "example-secret",
  "role_code": "nurse",
  "account_id": "20000000-0000-4000-8000-000000000002",
  "expires_at": "2026-12-15T10:00:00Z"
}
```

Error

```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Sign-in failed."
  }
}
```

### 3. Revoke the current session

- **Endpoint** — /api/v1/auth/logout
- **HTTP Method** — POST
- **Description** — Revoke the current session
- **Authentication** — Session · any role
- **Authorization** — Current session only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 204 — No body. Clear browser state.
- **Error Response** — 401 — Session expired. 
- **Validation Rules** — Invalidate related tickets and close this session’s sockets.
- **Status Codes** — 204, 401 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success has no body.

Error

```json
{
  "error": {
    "code": "INVALID_SESSION",
    "message": "Session expired."
  }
}
```

### 4. Request a single-use live connection ticket

- **Endpoint** — /api/v1/auth/socket-ticket
- **HTTP Method** — POST
- **Description** — Request a single-use live connection ticket
- **Authentication** — Session · patient, nurse or doctor
- **Authorization** — Own session only. No operator access.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 201 — Return the fields shown in the success example.
- **Error Response** — 403 — Live access denied. 
- **Validation Rules** — Expire no later than the parent session. Use a fresh ticket per connection.
- **Status Codes** — 201, 403 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "ticket": "example-single-use",
  "expires_at": "2026-12-15T09:00:30Z"
}
```

Error

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "Live access denied."
  }
}
```

## Intake and patient portal · FR-01 to FR-05 and FR-08

### 5. Convert speech to editable text

- **Endpoint** — /api/v1/transcriptions
- **HTTP Method** — POST
- **Description** — Convert speech to editable text
- **Authentication** — Session · patient or nurse
- **Authorization** — patient or nurse only.
- **Request Body** — multipart/form-data with audio file and optional language_tag string.
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Editable draft only. Confirm or correct it before submitting a report.
- **Error Response** — 413 — Use a shorter recording. 415 Unsupported audio. 503 Transcription unavailable.
- **Validation Rules** — Proposed demo limits: 10 MiB, 60 seconds, WAV or WebM. Verify actual audio. language_tag optional (en, hi, te). Discard temporary audio. Provide typed fallback.
- **Status Codes** — 200, 413, 415, 503 plus applicable shared codes.

**Sample JSON**

Request metadata only, send actual binary form data

```json
{
  "audio": "example.webm",
  "language_tag": "en"
}
```

Success

```json
{
  "transcript": "I feel worse",
  "language_tag": "en"
}
```

Error

```json
{
  "error": {
    "code": "AUDIO_TOO_LARGE",
    "message": "Use a shorter recording."
  }
}
```

### 6. Register one OPD visit

- **Endpoint** — /api/v1/visits
- **HTTP Method** — POST
- **Description** — Register one OPD visit
- **Authentication** — Session · patient or nurse
- **Authorization** — Patient for self or nurse for a verified patient.
- **Request Body** — registration_id UUID, patient_id UUID for nurse only.
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 201 — Return the stable token and visit ID. 200 on matching replay.
- **Error Response** — 404 — Patient unavailable. 409 Conflicting request.
- **Validation Rules** — Use a new registration UUID per attempt. Nurse must supply an existing patient UUID. For patient requests omit patient_id and derive it from the session. A retry for the same patient and registration returns the existing visit. Reject a different key for an already active patient with 409 ACTIVE_VISIT.
- **Status Codes** — 200, 201, 404, 409 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "registration_id": "50000000-0000-4000-8000-000000000005",
  "patient_id": "20000000-0000-4000-8000-000000000002"
}
```

Success

```json
{
  "id": "10000000-0000-4000-8000-000000000001",
  "token": "VF-104",
  "visit_state": "intake",
  "revision_no": 1,
  "arrived_at": "2026-12-15T09:00:00Z",
  "estimated_wait_minutes": null
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Patient unavailable."
  }
}
```

### 7. Recover my visits after login

- **Endpoint** — /api/v1/me/visits
- **HTTP Method** — GET
- **Description** — Recover my visits after login
- **Authentication** — Session · patient
- **Authorization** — Own history only.
- **Request Body** — None
- **Query Parameters** — scope optional, active (default) or all. Active excludes completed, cancelled and no_show. Optional limit 1–100 (default 25), offset ≥0 (default 0).
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown in the success example.
- **Error Response** — 422 — Invalid visit filter. 
- **Validation Rules** — Derive patient from session. Sort most recent first. Empty results are allowed.
- **Status Codes** — 200, 422 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "id": "10000000-0000-4000-8000-000000000001",
      "token": "VF-104",
      "visit_state": "waiting",
      "revision_no": 2,
      "arrived_at": "2026-12-15T09:00:00Z",
      "estimated_wait_minutes": 15
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid visit filter."
  }
}
```

### 8. Read the patient-facing visit summary

- **Endpoint** — /api/v1/visits/{visit_id}
- **HTTP Method** — GET
- **Description** — Read the patient-facing visit summary
- **Authentication** — Session · patient or nurse
- **Authorization** — Visit owner or authorized nurse.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Return status, token, revision, arrival, estimate in whole minutes or null, and pending questions. Empty questions use [].
- **Error Response** — 404 — Visit unavailable. 
- **Validation Rules** — Enforce ownership for patients. No internal model notes, priority, staff IDs or other visits.
- **Status Codes** — 200, 404 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "id": "10000000-0000-4000-8000-000000000001",
  "token": "VF-104",
  "visit_state": "waiting",
  "revision_no": 2,
  "arrived_at": "2026-12-15T09:00:00Z",
  "estimated_wait_minutes": 15,
  "follow_up_questions": [
    {
      "key": "symptoms_changed",
      "answer_type": "boolean",
      "prompt": "Have your symptoms changed?"
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Visit unavailable."
  }
}
```

### 9. Submit confirmed symptoms or vital signs

- **Endpoint** — /api/v1/visits/{visit_id}/reports
- **HTTP Method** — POST
- **Description** — Submit confirmed symptoms or vital signs
- **Authentication** — Session · patient or nurse
- **Authorization** — Visit owner or authorized nurse.
- **Request Body** — Required request_id and input_mode. Optional language_tag (en, hi, te, default en), confirmed_text, answers object and vitals array as shown.
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 201 — Saved report and current state, not a guarantee of completed inference. Return 200 for the same submitter and identical retry. field_warnings is a string array.
- **Error Response** — 409 — Request ID reused with different content. 404 Visit unavailable. 409 Terminal visit.
- **Validation Rules** — request_id UUID. At least one complaint, follow-up answer or reading. Use voice, text or vitals. A voice report must contain the user-confirmed transcript. A vitals report must include readings. Allowlisted answer keys only. A reading needs vital_name. Missing value, time or unit may be null. Preserve raw strings and mark missing or flagged data server-side. Never coerce missing to zero. Patients cannot set validation, urgency or department. Check available danger signs before waiting for corrections.
- **Status Codes** — 200, 201, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "request_id": "50000000-0000-4000-8000-000000000005",
  "input_mode": "text",
  "language_tag": "en",
  "confirmed_text": "Breathing has become much more difficult",
  "answers": {
    "symptoms_changed": true
  },
  "vitals": [
    {
      "vital_name": "SpO2",
      "raw_value": "82",
      "unit_text": "%",
      "measured_at": "2026-12-15T09:00:00Z"
    }
  ]
}
```

Success

```json
{
  "report_id": "50000000-0000-4000-8000-000000000005",
  "visit_id": "10000000-0000-4000-8000-000000000001",
  "revision_no": 3,
  "visit_state": "emergency",
  "follow_up_questions": [],
  "field_warnings": []
}
```

Error

```json
{
  "error": {
    "code": "REQUEST_CONFLICT",
    "message": "Request ID reused with different content."
  }
}
```

## Clinical dashboard and routing · FR-04 to FR-07

### 10. Load the nurse queue and unassigned cases

- **Endpoint** — /api/v1/queue
- **HTTP Method** — GET
- **Description** — Load the nurse queue and unassigned cases
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — department_id optional UUID filtering routine waiting only.
- **Path Variables** — None
- **Success Response** — 200 — Five arrays of staff visit summaries. Load open alerts across all states separately via API 13.
- **Error Response** — 422 — Invalid department ID. 
- **Validation Rules** — Return active visits only. Keep emergency and review sections visible independently of routine sorting. Waiting order is priority_level ascending, arrived_at ascending, then id ascending. No department filter means all, including unrouted visits.
- **Status Codes** — 200, 422 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "emergency": [],
  "review": [],
  "intake": [],
  "waiting": [
    {
      "id": "10000000-0000-4000-8000-000000000001",
      "token": "VF-104",
      "visit_state": "waiting",
      "revision_no": 2,
      "arrived_at": "2026-12-15T09:00:00Z",
      "estimated_wait_minutes": 15,
      "priority_level": 3,
      "department_id": "60000000-0000-4000-8000-000000000006",
      "review_due_at": null,
      "doctor_id": null
    }
  ],
  "consulting": []
}
```

Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid department ID."
  }
}
```

### 11. View my current consultation

- **Endpoint** — /api/v1/me/assignments
- **HTTP Method** — GET
- **Description** — View my current consultation
- **Authentication** — Session · doctor
- **Authorization** — Current assignments only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Zero or one assigned case.
- **Error Response** — 403 — Doctor access required. 
- **Validation Rules** — Derive doctor from session. Never accept a doctor ID from the caller.
- **Status Codes** — 200, 403 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "id": "10000000-0000-4000-8000-000000000001",
      "token": "VF-104",
      "visit_state": "consulting",
      "revision_no": 2,
      "arrived_at": "2026-12-15T09:00:00Z",
      "estimated_wait_minutes": 15,
      "priority_level": 3,
      "department_id": "60000000-0000-4000-8000-000000000006",
      "review_due_at": null,
      "doctor_id": "30000000-0000-4000-8000-000000000003"
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "Doctor access required."
  }
}
```

### 12. Read assessment details and routing reasons

- **Endpoint** — /api/v1/visits/{visit_id}/clinical
- **HTTP Method** — GET
- **Description** — Read assessment details and routing reasons
- **Authentication** — Session · nurse or assigned doctor
- **Authorization** — Nurse or currently assigned doctor only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Staff summary, reports and assessments newest first. routing_reason is nullable and comes from the latest routing audit event. Readings include submitted fields plus validation_state (valid, flagged or missing).
- **Error Response** — 404 — Visit unavailable. 
- **Validation Rules** — Check current assignment on every doctor read. Show original measurements and validation state. Do not expose credentials.
- **Status Codes** — 200, 404 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "id": "10000000-0000-4000-8000-000000000001",
  "token": "VF-104",
  "visit_state": "waiting",
  "revision_no": 2,
  "arrived_at": "2026-12-15T09:00:00Z",
  "estimated_wait_minutes": 15,
  "priority_level": 3,
  "department_id": "60000000-0000-4000-8000-000000000006",
  "review_due_at": null,
  "doctor_id": null,
  "reports": [
    {
      "id": "50000000-0000-4000-8000-000000000005",
      "confirmed_text": "Mild discomfort",
      "reported_at": "2026-12-15T09:00:00Z",
      "answers": {},
      "vitals": []
    }
  ],
  "assessments": [
    {
      "report_id": "50000000-0000-4000-8000-000000000005",
      "source_kind": "demo",
      "suggested_level": 3,
      "outcome": "routine",
      "reason": "Synthetic scenario",
      "assessed_at": "2026-12-15T09:00:00Z"
    }
  ],
  "routing_reason": "Demo department match"
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Visit unavailable."
  }
}
```

### 13. List open alerts for nurse review

- **Endpoint** — /api/v1/alerts
- **HTTP Method** — GET
- **Description** — List open alerts for nurse review
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — visit_id optional UUID, alert_kind optional emergency, overdue, staffing or review.
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown in the success example.
- **Error Response** — 422 — Invalid alert kind. 
- **Validation Rules** — Order emergencies first, then oldest first within each group. Return unresolved alerts only.
- **Status Codes** — 200, 422 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "id": "40000000-0000-4000-8000-000000000004",
      "visit_id": "10000000-0000-4000-8000-000000000001",
      "alert_kind": "emergency",
      "reason": "Synthetic safety trigger",
      "opened_at": "2026-12-15T09:00:00Z",
      "revision_no": 3
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid alert kind."
  }
}
```

### 14. Record explicit review of one alert

- **Endpoint** — /api/v1/visits/{visit_id}/alerts/{alert_id}/resolve
- **HTTP Method** — POST
- **Description** — Record explicit review of one alert
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — expected_revision integer, reason string, next_state only for emergency.
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID), alert_id (UUID)
- **Success Response** — 200 — Record nurse, time and reason.
- **Error Response** — 409 — Refresh the visit before changing it. 404 Unknown alert. 409 Already resolved or invalid transition.
- **Validation Rules** — Match alert to visit. Require a nonblank reason. Resolve only this alert. For emergency resolution require next_state review, waiting or consulting. Waiting requires a priority and consulting requires an active assignment. Keep consulting if already assigned. Other alert kinds preserve state. For an assigned patient require consulting when resolving an emergency. Otherwise forbid consulting. Never release an active assignment here. Recalculate the review deadline when applicable.
- **Status Codes** — 200, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "expected_revision": 3,
  "reason": "Nurse reviewed the synthetic case",
  "next_state": "review"
}
```

Success

```json
{
  "alert_id": "40000000-0000-4000-8000-000000000004",
  "resolved_at": "2026-12-15T09:00:00Z",
  "visit_state": "review",
  "revision_no": 4
}
```

Error

```json
{
  "error": {
    "code": "STALE_REVISION",
    "message": "Refresh the visit before changing it."
  }
}
```

### 15. Record a nurse priority decision

- **Endpoint** — /api/v1/visits/{visit_id}/override
- **HTTP Method** — POST
- **Description** — Record a nurse priority decision
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — expected_revision, priority_level, reason (JSON, types below)
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Return the saved priority, state and revision.
- **Error Response** — 409 — Refresh the visit before changing it. 404 Unknown visit. 409 Blocked transition.
- **Validation Rules** — Level is an integer 1–5. Require a nonblank reason and an active waiting or review visit. Block unresolved emergency downgrades. Record old and new values. Move reviewed routine cases to waiting. Preserve token and arrival.
- **Status Codes** — 200, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "expected_revision": 4,
  "priority_level": 2,
  "reason": "Reassessed after symptom update"
}
```

Success

```json
{
  "visit_id": "10000000-0000-4000-8000-000000000001",
  "priority_level": 2,
  "visit_state": "waiting",
  "revision_no": 5
}
```

Error

```json
{
  "error": {
    "code": "STALE_REVISION",
    "message": "Refresh the visit before changing it."
  }
}
```

### 16. Read the visit change history

- **Endpoint** — /api/v1/visits/{visit_id}/audit
- **HTTP Method** — GET
- **Description** — Read the visit change history
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — limit optional 1–100 (default 25), offset optional ≥0 (default 0).
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Each item includes nullable actor_id for automation and nullable old and new levels.
- **Error Response** — 404 — Visit unavailable. 
- **Validation Rules** — Nurse only. Sort by event_at then id, newest first. No direct edit or delete.
- **Status Codes** — 200, 404 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "id": "40000000-0000-4000-8000-000000000004",
      "event_kind": "nurse_override",
      "actor_id": "30000000-0000-4000-8000-000000000003",
      "old_level": 3,
      "new_level": 2,
      "reason": "Reviewed",
      "event_at": "2026-12-15T09:00:00Z",
      "details": {}
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Visit unavailable."
  }
}
```

### 17. List routing departments

- **Endpoint** — /api/v1/departments
- **HTTP Method** — GET
- **Description** — List routing departments
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown in the success example.
- **Error Response** — 403 — Nurse access required. 
- **Validation Rules** — Return configured departments ordered by name.
- **Status Codes** — 200, 403 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "id": "60000000-0000-4000-8000-000000000006",
      "department_name": "Demo OPD"
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "Nurse access required."
  }
}
```

### 18. Find doctors and check availability

- **Endpoint** — /api/v1/doctors
- **HTTP Method** — GET
- **Description** — Find doctors and check availability
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — department_id optional UUID, available optional true or false.
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown in the success example.
- **Error Response** — 422 — Invalid availability filter. 
- **Validation Rules** — available means enabled, on duty and without an active assignment. An empty match never lowers urgency.
- **Status Codes** — 200, 422 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "account_id": "30000000-0000-4000-8000-000000000003",
      "department_id": "60000000-0000-4000-8000-000000000006",
      "on_duty": true,
      "available": true
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid availability filter."
  }
}
```

### 19. Set a doctor on or off duty

- **Endpoint** — /api/v1/doctors/{doctor_id}/duty
- **HTTP Method** — PATCH
- **Description** — Set a doctor on or off duty
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — on_duty (JSON, types below)
- **Query Parameters** — None
- **Path Variables** — doctor_id (UUID)
- **Success Response** — 200 — Return the fields shown in the success example.
- **Error Response** — 404 — Doctor unavailable. 
- **Validation Rules** — Boolean only. Lock doctor record. Do not release an existing consultation. Recheck pending routing and refresh availability.
- **Status Codes** — 200, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "on_duty": true
}
```

Success

```json
{
  "account_id": "30000000-0000-4000-8000-000000000003",
  "on_duty": true,
  "available": true
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Doctor unavailable."
  }
}
```

### 20. Confirm a department and doctor

- **Endpoint** — /api/v1/visits/{visit_id}/assignment
- **HTTP Method** — POST
- **Description** — Confirm a department and doctor
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — expected_revision, department_id, doctor_id, reason (JSON, types below)
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 201 — Save the active assignment and consulting state atomically.
- **Error Response** — 409 — Refresh available doctors. 404 Unknown resource. 409 Stale revision or invalid state.
- **Validation Rules** — Both IDs are UUIDs. Require a reason. Lock visit then doctor. Check department match, duty, account and slot. Allow waiting, review or emergency. Preserve unresolved alerts. Record routing in audit. A shortage leaves urgency intact and raises one staffing alert through the routing workflow.
- **Status Codes** — 201, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "expected_revision": 5,
  "department_id": "60000000-0000-4000-8000-000000000006",
  "doctor_id": "30000000-0000-4000-8000-000000000003",
  "reason": "Confirmed available doctor"
}
```

Success

```json
{
  "visit_id": "10000000-0000-4000-8000-000000000001",
  "doctor_id": "30000000-0000-4000-8000-000000000003",
  "department_id": "60000000-0000-4000-8000-000000000006",
  "assigned_at": "2026-12-15T09:00:00Z",
  "visit_state": "consulting",
  "revision_no": 6
}
```

Error

```json
{
  "error": {
    "code": "DOCTOR_BUSY",
    "message": "Refresh available doctors."
  }
}
```

### 21. Close a consultation and release its slot

- **Endpoint** — /api/v1/visits/{visit_id}/complete
- **HTTP Method** — POST
- **Description** — Close a consultation and release its slot
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — expected_revision (JSON, types below)
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Return the completed state and time.
- **Error Response** — 409 — Review outstanding alerts first. 404 Unknown visit. 409 Stale revision or invalid state.
- **Validation Rules** — Only consulting visits with an active assignment, no pending assessment and no open alerts. Record release, clear deadline, delete the active slot and keep all history in one transaction.
- **Status Codes** — 200, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "expected_revision": 6
}
```

Success

```json
{
  "visit_id": "10000000-0000-4000-8000-000000000001",
  "visit_state": "completed",
  "completed_at": "2026-12-15T09:00:00Z",
  "revision_no": 7
}
```

Error

```json
{
  "error": {
    "code": "OPEN_ALERTS",
    "message": "Review outstanding alerts first."
  }
}
```

## Live updates · FR-05, FR-07 and FR-08

### 22. Receive authorized changes

- **Endpoint** — /api/v1/live
- **HTTP Method** — GET with WebSocket upgrade over WSS.
- **Description** — Notify clients about saved changes. Use HTTP reads for current data.
- **Authentication** — Validate the browser origin before upgrade. The first message must contain a fresh ticket from POST /api/v1/auth/socket-ticket. Atomically consume it and verify its parent session. No data before authentication. Never put credentials in a URL.
- **Authorization** — Server scopes each event to the current role and assignment.
- **Request Body** — No HTTP body. Send the JSON authentication frame below immediately after connecting.
- **Query Parameters** — None.
- **Path Variables** — None.
- **Success Response** — 101 upgrades the connection. Wait for ready before treating it as authenticated. The server selects authorized subscriptions. Each visit.changed frame carries the visit ID and revision. A nurse also receives staffing.changed on availability changes. Patients with active visits receive estimates.changed without identifiers when ordering or capacity changes and refresh their own summary. On assignment removal send the doctor assignments.changed with no visit details.
- **Error Response** — 403 before upgrade for a denied origin. After upgrade, reject malformed frames with 1008. Send the error frame below and close with 1008 for invalid, expired or reused tickets or a revoked session. Use 1011 for server failure.
- **Validation Rules** — Recheck access on each event. Patients receive only their own visits, doctors only current assignments and nurses only authorized OPD records. Ignore older revisions. Fetch fresh HTTP data on ready, revision gaps and reconnect. On disconnect show stale status, obtain a new ticket and reconnect. A nurse refreshes both queue and alerts. Never put complaints in messages.
- **Status Codes** — HTTP 101, 400, 403, 503 before connection. WebSocket close codes 1000 normal, 1008 policy failure, 1011 server failure.

**Sample JSON**

First client frame

```json
{"type":"authenticate","ticket":"example-single-use"}
```

Successful server frames in order, one JSON object per message

```json
{"type":"ready"}
```

```json
{"type":"visit.changed","visit_id":"10000000-0000-4000-8000-000000000001","revision_no":3}
```

```json
{"type":"staffing.changed"}
```

```json
{"type":"assignments.changed"}
```

```json
{"type":"estimates.changed"}
```

Error frame

```json
{"type":"error","error":{"code":"INVALID_TICKET","message":"Request a fresh ticket."}}
```

## Walk-ins, closure and operator dashboard

### 23. Find one synthetic patient by exact login

- **Endpoint** — /api/v1/patients/lookup
- **HTTP Method** — GET
- **Description** — Find one synthetic patient by exact login
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — None
- **Query Parameters** — login_name required, exact normalized demo login.
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown below.
- **Error Response** — 404 — No matching patient.
- **Validation Rules** — Normalize to lowercase, 3–60 ASCII letters, digits, dots, underscores or hyphens. No wildcards or partial matches. Redact query strings from logs.
- **Status Codes** — 200, 404 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "patient_id": "20000000-0000-4000-8000-000000000002",
  "login_name": "walkin_007"
}
```

Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "No matching patient."
  }
}
```

### 24. Create a walk-in patient account

- **Endpoint** — /api/v1/patients
- **HTTP Method** — POST
- **Description** — Create a walk-in patient account
- **Authentication** — Session · nurse
- **Authorization** — nurse only.
- **Request Body** — login_name, password required, JSON types shown below.
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 201 — Return the fields shown below.
- **Error Response** — 409 — Choose another login or verify an existing account.
- **Validation Rules** — Use the lookup login rules. Require 12–128 password characters. Enter demo credentials privately. Server fixes role to patient. Never return the password. On a duplicate, verify identity by exact lookup before registration. This creates no visit.
- **Status Codes** — 201, 409 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "login_name": "walkin_007",
  "password": "ExampleOnly_0492"
}
```

Success

```json
{
  "patient_id": "20000000-0000-4000-8000-000000000002",
  "login_name": "walkin_007"
}
```

Error

```json
{
  "error": {
    "code": "LOGIN_TAKEN",
    "message": "Choose another login or verify an existing account."
  }
}
```

### 25. Cancel a visit or record a no-show

- **Endpoint** — /api/v1/visits/{visit_id}/withdraw
- **HTTP Method** — POST
- **Description** — Cancel a visit or record a no-show
- **Authentication** — Session · patient or nurse
- **Authorization** — Visit owner for cancellation or nurse for permitted closure.
- **Request Body** — expected_revision, visit_state, reason required, JSON types shown below.
- **Query Parameters** — None
- **Path Variables** — visit_id (UUID)
- **Success Response** — 200 — Return the fields shown below.
- **Error Response** — 409 — Review outstanding work before closure. Also 404 NOT_FOUND or 409 STALE_REVISION.
- **Validation Rules** — Positive integer revision and nonblank reason. Only owner or nurse can cancel intake or waiting. Only a nurse may set no_show for a waiting patient after confirming absence. Reject assignments, pending assessments, unresolved alerts and terminal visits. On success retain history and clear deadlines.
- **Status Codes** — 200, 409, 404 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "expected_revision": 2,
  "visit_state": "cancelled",
  "reason": "Leaving the demonstration queue"
}
```

Success

```json
{
  "visit_id": "10000000-0000-4000-8000-000000000001",
  "visit_state": "cancelled",
  "revision_no": 3,
  "withdrawn_at": "2026-12-15T09:12:00Z"
}
```

Error

```json
{
  "error": {
    "code": "INVALID_STATE",
    "message": "Review outstanding work before closure."
  }
}
```

### 26. List allowed synthetic simulation inputs

- **Endpoint** — /api/v1/simulations/fixtures
- **HTTP Method** — GET
- **Description** — List allowed synthetic simulation inputs
- **Authentication** — Session · operator
- **Authorization** — operator only.
- **Request Body** — None
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Return the fields shown below.
- **Error Response** — 503 — Fixture catalogue unavailable.
- **Validation Rules** — Return read-only scenario codes and labels only. No filesystem paths or live visit identifiers.
- **Status Codes** — 200, 503 plus applicable shared codes.

**Sample JSON**

Request body omitted.

Success

```json
{
  "items": [
    {
      "fixture_code": "demo_day",
      "label": "Synthetic OPD day"
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "UNAVAILABLE",
    "message": "Fixture catalogue unavailable."
  }
}
```

### 27. Compare two policies at two staffing levels

- **Endpoint** — /api/v1/simulations/compare
- **HTTP Method** — POST
- **Description** — Compare two policies at two staffing levels
- **Authentication** — Session · operator
- **Authorization** — operator only.
- **Request Body** — fixture_code, doctor_counts, seed required, JSON types shown below.
- **Query Parameters** — None
- **Path Variables** — None
- **Success Response** — 200 — Four illustrative rows. Use null when no critical case was served. Show unserved counts and suppress reduction claims if any critical cases remain unserved or the baseline is zero.
- **Error Response** — 422 — Select two different staffing counts.
- **Validation Rules** — Choose one listed fixture and exactly two distinct integer counts from 1 to 10. Seed must be an integer from 0 to 2147483647. Run four comparisons using identical synthetic inputs. No queue credentials, writes or events. Reject a concurrent run with 429. Return 503 for a failed run.
- **Status Codes** — 200, 422 plus applicable shared codes.

**Sample JSON**

Request

```json
{
  "fixture_code": "demo_day",
  "doctor_counts": [
    2,
    1
  ],
  "seed": 42
}
```

Success

```json
{
  "results": [
    {
      "doctors": 2,
      "policy": "arrival",
      "critical_mean_minutes": 20,
      "overdue_visits": 2,
      "unserved_critical": 0
    },
    {
      "doctors": 2,
      "policy": "dynamic",
      "critical_mean_minutes": 9,
      "overdue_visits": 1,
      "unserved_critical": 0
    },
    {
      "doctors": 1,
      "policy": "arrival",
      "critical_mean_minutes": 40,
      "overdue_visits": 5,
      "unserved_critical": 0
    },
    {
      "doctors": 1,
      "policy": "dynamic",
      "critical_mean_minutes": 22,
      "overdue_visits": 3,
      "unserved_critical": 0
    }
  ]
}
```

Error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Select two different staffing counts."
  }
}
```

## Implementation boundaries and approval checklist

- **Internal only.** Safety rules, triage, deadline checks, routing suggestions and audit entries run behind the authorized routes. An ordinary client cannot set priority, role, model output, audit actor or timestamps assigned by the server. Offer typed intake when transcription fails. Label demo predictions. No automatic promotion to emergency for elapsed time alone.
- **Simulation (FR-09).** Run the four comparisons through operator-only endpoints 26–27 using isolated fixtures. No HTTP endpoint may inject simulated patients into the working queue.
- **Before approval.** Review role permissions, endpoint names, field types, example errors, optional fields, review transitions and the example limits. Resolve changes in this document before writing backend code.
- **After approval only.** Generate the OpenAPI description from the approved HTTP definitions and check for drift. Test unauthorized reads and subscriptions, duplicate reports, stale edits, concurrent assignment, urgent updates during AI downtime, rollback, reconnect and consultation completion. Run the acceptance scenarios in REQUIREMENTS.md. Do not report these tests as passed until executed.


