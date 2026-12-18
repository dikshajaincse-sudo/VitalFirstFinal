# VitalFirst 360 patient and nurse extension

Antra approved the additive extension on 16 December 2026. The original API 1.1 routes and response formats continue to apply, including separate queue and alert endpoints. Apply Alembic revision `0002_patient_portal` before starting the updated API.

| Method and path under `/api/v1` | Access | Result |
| --- | --- | --- |
| `POST /portal/registrations` | Patient for self or nurse for a verified patient | Accepts the original registration ID plus name, age, sex, and optional contact and caregiver. Returns the existing visit summary format. Replays return the original visit. |
| `GET /portal/history` | Patient for self | Paginated visit summaries with the confirmed department, when available. Accepts `limit` and `offset`. |
| `GET /visits/{id}/portal` | Visit owner | Patient ID, confirmed department, aggregate count ahead where applicable, and urgent review and reassessment indicators. |
| `POST /visits/{id}/portal-report` | Visit owner or nurse | Accepts the original report request plus optional duration, conditions, medications, and allergies under `context`. Returns the original report result format. |
| `POST /visits/{id}/reassessment-requests` | Visit owner | Accepts an idempotency UUID. Creates a nurse review alert and moves eligible visits into staff review. Active consultations and emergency states are retained. |
| `GET /visits/{id}/nurse-intake` | Nurse | Registration details, report language and context, original reading and source, and any nurse verification. |
| `PUT /visits/{id}/vitals/{vital_id}/verification` | Nurse | Accepts the current revision, reading, and reason. Saves the checked value separately from the original. |
| `POST /visits/{id}/triage-confirmation` | Nurse | Accepts current revision, priority, a department for routine visits, and a reason. Updates priority and department together. A nurse-confirmed level 1 creates an emergency alert and bypasses routine waiting. |

The QR contains the display token. The emergency assistance page is public and offers immediate in-person directions. Sending a reassessment request for a specific record requires a signed-in visit owner.

Use synthetic records for the demonstration. The source clinical primer, model assets, and evaluation results were unavailable. This extension uses the existing VF-104 fixture and explicit nurse confirmation. It keeps the original complaint for staff review and does not generate an unverified translation.

## Clinical workflow

Apply Alembic revision `0003_clinical_workflow` to an existing database. The nurse notification feed includes the visit and report identifiers for a reported change. Keep alert acknowledgement, clinical handover, and resolution as separate actions.

| Method and path under `/api/v1` | Purpose |
| --- | --- |
| `GET /nurse/notifications` | Nurse-only alert feed with the linked report and acknowledgement and handover details. Accepts optional `visit_id`. |
| `POST /visits/{id}/alerts/{alert_id}/staff-action` | Acknowledge an alert or record an emergency handover. |
| `PUT /visits/{id}/nurse-intake` | Save a nurse correction and observations alongside the original intake. |
| `POST /visits/{id}/model-review` | Request an advisory assessment using original complaint text and verified readings. |
| `GET /doctor/department` | Return a doctor’s authorized department queues and workload. |
| `POST /doctor/call-next` | Claim the first eligible routine patient in department priority order. |
| `GET /doctor/visits/{id}/assessment` | Return intake and assessment details to the assigned doctor. |
| `GET /doctor/visits/{id}/transfer-departments` | List receiving departments for an assigned visit. |
| `POST /doctor/visits/{id}/actions` | Start, complete, add a note, request reassessment, or transfer a consultation. |
| `GET /analytics` | Nurse-only operational measures, with date and department filters. Queue comparisons use labelled synthetic simulations. |

The HC-01 presentation describes the five-level approach and the VF-104 example. The organizer dataset, clinical primer, and supplied scoring script were not available for training or validation. The configured model can return a recommendation, which must be reviewed by a nurse. Emergency directions remain public. Sending a record-specific request requires an authorized visit.
