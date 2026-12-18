# VitalFirst 360

**AI-assisted outpatient triage, dynamic prioritization and coordinated care.**

ZENITH 2K26 | Healthcare prototype | Team Codex | ZE26H29 | H1

**Synthetic H1 educational prototype. Requires clinician review. Unsuitable for clinical diagnosis.** See [H1 setup, results and submission](FULL_CODE/docs/H1.md) for the model-enabled build. In the team archive, start in FULL_CODE/ and see FULL_CODE/docs/H1.md.

## Project overview and problem statement

Outpatient departments must balance patient urgency, changing symptoms, limited staff availability and waiting times. A static queue can fail to reflect a patient's changing condition, while fragmented handoffs can delay staff review.

VitalFirst 360 demonstrates a connected outpatient workflow from patient intake to consultation completion. It combines model-assisted assessment, deterministic safety rules, staff confirmation and a separate simulation for comparing queue policies.

### Why VitalFirst 360 stands out

| Challenge | Proposed approach | Intended benefit |
| --- | --- | --- |
| Changing patient urgency | Reassessment and triage confirmation | Earlier recognition of deterioration |
| Fragmented handoffs | Shared patient, nurse and doctor workflow | Better continuity of care |
| Department assignment | Staff-reviewed priority and routing | More appropriate allocation of care |
| Uncertain model availability | Deterministic rules and manual review | A safer fallback when AI is unavailable |
| Queue congestion | SimPy comparison using identical synthetic events | Evidence-based evaluation of queue policies |

These are intended benefits, not measured clinical outcomes.

### Core workflow

1. **Patient:** Register, submit symptoms, receive a token, track the queue and request reassessment.
2. **Assessment:** Evaluate the report using safety rules and, when configured, the H1 model pipeline.
3. **Nurse:** Review alerts, verify information and confirm triage and destination.
4. **Doctor:** Review the assigned visit and complete the consultation.
5. **Operator:** Inspect queues and compare queue policies through the separate simulation.

### Reviewer quick links

- [Model setup, results and submission evidence](FULL_CODE/docs/H1.md)
- [API contract](FULL_CODE/docs/API_CONTRACT.md)
- [Patient and nurse workflow](FULL_CODE/docs/PATIENT_NURSE_EXTENSION.md)
- [Deployment configuration](FULL_CODE/render.yaml)

Antra approved API contract 1.1 draft on 15 December 2026. API 10 returns five queue lists. API 13 returns open alerts. [Approved API contract](FULL_CODE/docs/API_CONTRACT.md)

The [Patient/Nurse extension](FULL_CODE/docs/PATIENT_NURSE_EXTENSION.md) adds registration details, the patient token and queue tracker, reassessment requests, and nurse verification and triage confirmation. Run `alembic upgrade head` when upgrading an existing database.

## Architecture and main components

```mermaid
flowchart TD
    P[Patient] --> F[React frontend]
    N[Nurse] <--> F
    D[Doctor] <--> F
    O[Operator] <--> F
    F <-->|REST APIs and WebSockets| B[FastAPI backend]
    B <--> DB[(PostgreSQL)]
    B <--> A[H1 model assessment when configured]
    B --> R[Deterministic safety rules and staff review workflow]
    S[Synthetic input events] --> Q[SimPy queue policy comparison]
```

The diagram is a conceptual component view; the simulation is separate from live visit processing.

- **Frontend (`frontend/`):** React, Vite and React Router; patient, nurse, doctor and operator interfaces.
- **Backend (`backend/`):** Python and FastAPI; visit workflow, triage, routing, alerts and staff coordination through APIs and WebSockets.
- **Database:** PostgreSQL (`opd` schema in the deployed configuration), with Alembic migrations and synthetic demo records.
- **AI/ML:** H1 schema 2 model pipeline, deterministic safety rules and clinician review.
- **Simulation:** SimPy experiment comparing queue policies using identical synthetic input events.

The frontend communicates with the backend through APIs and WebSockets; the backend manages the database and model-enabled assessment workflow.

## Submission and reproducibility

The scored file is [submission/H1_predictions.csv](submission/H1_predictions.csv). It covers 8,872 synthetic visits. Run the setup blocks below from the extracted root in separate terminals. All source-relative paths elsewhere in this guide start under `FULL_CODE/`. Keep the official pack external. Set `PACK` to the absolute directory containing the supplied evaluate.py and data folder. No test truth is distributed.

**Restore assets before starting the API.** Copy the team's existing schema-2 bundle into `FULL_CODE/backend/model-output/`. Required files are manifest.json, urgency.cbm, department.cbm, lexical.npz and the complete encoder/ including revision.txt, tokenizer and pooling configuration. For voice, copy whisper/ including model.bin, tokenizer.json, vocabulary.txt and config.json. Restore h1-replay.json there for the official SimPy workload. Preserve filenames and use one matching build. Neither standalone MiniLM nor the submission CSV replaces the fitted classifiers. If the bundle is unavailable, the [H1 guide](FULL_CODE/docs/H1.md) gives pinned encoder and Whisper sources and the original reproduction commands. Skip training and export for an existing bundle. The submitted predictions are already final.

**Configuration.** Use a new empty synthetic PostgreSQL database. Copy backend/.env.example to backend/.env, set DATABASE_URL and ALLOWED_ORIGINS, and leave ENABLE_VF104_DEMO false. Supply DEMO_SEED_PASSWORD, ADMIN_LOGIN and ADMIN_PASSWORD privately before running the provisioning commands. Use distinct strong passwords. Keep a single API worker. MODEL_MANIFEST and WHISPER_MODEL_PATH default to the paths above. Set HF_HUB_OFFLINE=1 when using restored assets. MODEL_TIMEOUT_SECONDS defaults to 15 and REVIEW_SCAN_SECONDS to 10. For the optional synthetic scheduling demo, REVIEW_MINUTES takes five comma-separated positive minute values in priority order. UNSCORED_REVIEW_MINUTES and CONSULTATION_MINUTES are positive minutes. Use approved settings only. In frontend/.env.local, VITE_API_URL and VITE_WS_URL point to the same API origin with http and ws respectively, without /api/v1. Check /api/v1/health for model and speech readiness.

**Jury walkthrough.** Show [the rule layer](FULL_CODE/backend/app/h1_rules.py) and the nurse warning for SpO2 82% alongside the original AI output. Record an explicit nurse decision and check the admin timing summary. Show [held-out evidence](FULL_CODE/docs/h1-validation.json) including 109/117 emergency detections counting review (93.16%), 98 direct and 8 missed. These are historical validation results. See [workflow evidence](FULL_CODE/docs/clinical-flow-verification.md) for automated timings and limitations.

## Local setup

Use Python 3.14 (tested locally on Windows), Node 22.12 or later within the Node 22 release line, and a disposable PostgreSQL database. Start the API from `backend/` and the web app from `frontend/`.

```sh
cd FULL_CODE/backend
python -m venv .venv
# Activate the environment for your shell.
python -m pip install -r requirements-dev.txt -r requirements-models.txt
python -m pip check
# Copy .env.example to .env and set DATABASE_URL.
alembic upgrade head
# Set DEMO_SEED_PASSWORD privately in the environment.
python -m app.seed
python -m app.h1_intake
python -m app.admin
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
cd FULL_CODE/frontend
npm ci
npm run dev
```

Open [the local web app](http://localhost:5173) or [FastAPI Swagger UI](http://localhost:8000/docs). The frontend defaults to the local API. Use `frontend/.env.local` if your API origin differs. Use the same frontend hostname in `backend/.env` and in the browser so the socket origin matches.

### Environment variables and data location

| Location | Variables |
| --- | --- |
| `backend/.env` | `DATABASE_URL`, `ALLOWED_ORIGINS` |
| Private seeding environment | `DEMO_SEED_PASSWORD` |
| Backend test environment | `TEST_DATABASE_URL` |
| `frontend/.env.local` or deployment environment | `VITE_API_URL`, `VITE_WS_URL` when overriding local defaults |
| Backend configuration, when approved | `REVIEW_MINUTES`, `UNSCORED_REVIEW_MINUTES`, `CONSULTATION_MINUTES` |

Use `backend/.env.example` as the configuration reference. Do not commit passwords or database credentials. Synthetic demo records are created using `python -m app.seed` and stored in the configured PostgreSQL database. For model assets, input data and replay validation artifacts, follow [the H1 guide](FULL_CODE/docs/H1.md); the weights and replay are intentionally excluded.

### Demo roles and VF-104

The seed creates `demo_patient`, `demo_patient_b`, `demo_nurse`, `demo_doctor`, `demo_doctor_b`, and `demo_operator`. Use the private password supplied when seeding. Use separate browser tabs because the session token is kept in sessionStorage for that tab and revalidated on reload. The seed is repeatable and preserves existing visits, passwords and duty states.

1. Start the model-enabled API per the H1 guide. Open a patient and a nurse in separate tabs.
2. Submit a synthetic report with severe breathing difficulty and SpO2 82%, including the measurement time. Check the nurse alert and Emergency/Casualty destination. Any patient can trigger this rule. No fixture switch is needed.
3. Review and document the decision, then use an available doctor assigned to that department. For routine reports, inspect the separate model assessment and confirm the priority and department. Complete the consultation in the doctor dashboard.
4. Compare queues as the operator. The official replay requires the validation artifacts described in the guide.

### Model assets

The H1 pipeline uses schema 2. The H1 entry point is ml/h1_train.py. The legacy schema 1 trainer is unused. PyAV handles WAV and WebM in memory. Missing assets leave deterministic rules and manual review available.

Configure approved `REVIEW_MINUTES`, `UNSCORED_REVIEW_MINUTES`, and `CONSULTATION_MINUTES` only when agreed. The fallback refers unresolved reports to staff and suppresses unavailable estimates.

## AI usage and disclosure

- **Models:** H1 schema 2 model-enabled assessment; see [H1 setup, results and submission](FULL_CODE/docs/H1.md) for the model configuration and results. Deterministic rules and manual review remain available when model assets are missing.
- **APIs and agents:** The application uses its FastAPI backend. The H1 classifiers, embedding encoder and voice transcription run locally. The clinical pipeline does not require a hosted LLM.
- **Coding assistants:** OpenAI ChatGPT and Codex assisted with implementation, debugging, UI integration, tests, documentation and archive preparation. Clinical confirmation remains with staff.

## Originality, pre-built code and licences

The hackathon permits code written for this event, open-source libraries, starter templates and AI coding assistants, with appropriate disclosure and licences. Application code from previous projects or other hackathons and code copied from another team are not permitted.

| Component | Licence / provenance |
| --- | --- |
| React, React Router, Vite, FastAPI, Alembic | MIT (verify installed versions) |
| PostgreSQL | PostgreSQL License |
| SimPy | MIT |
| PyAV | BSD-3-Clause |
| Legacy schema 1 trainer (`ml/train.py`) | Included in the original project history (f3c678d). Not used for H1 inference or export. |

The above is a non-exhaustive dependency disclosure. Confirm licences against the actual installed dependencies, including transitive dependencies where applicable. Disclose any additional starter templates, pre-built code, snippets, model/data sources and their licences. The team must verify that no prohibited prior application code or other team's code is included before declaring originality. This README does not certify that verification has been completed.

## Evaluation and demonstration evidence

The project separates workflow verification from model evaluation and queue-policy evaluation. See [the H1 guide](FULL_CODE/docs/H1.md) for the official model results and replay requirements. No numerical performance claim is made here without supporting artifacts.

| Reviewer check | Evidence to demonstrate |
| --- | --- |
| Safety rules | Synthetic emergency report produces the expected alert and destination |
| Model integration | Separate model assessment is visible with H1 assets configured |
| Human oversight | Nurse reviews and confirms the assessment |
| Care coordination | Assigned doctor receives the visit and completes consultation |
| Queue comparison | Replay competing policies using identical synthetic inputs |
| Reliability | Run backend tests, frontend lint/build and deployed workflow checks |

These are demonstration targets, not a declaration that the checks have passed. For the queue comparison, report only metrics actually produced by the replay, with the input scenario and policy definitions. For model evaluation, report the actual held-out results and dataset provenance from the H1 evidence.

## Verification (how to run tests)

```sh
# Run from backend/. Use a clean, disposable PostgreSQL test database.
ruff check app migrations tests
python -m pytest -q
# Set TEST_DATABASE_URL to include the PostgreSQL integration cases.
```

```sh
# Run from frontend/
npm run lint
npm run build
```

## Deployment

1. Provision a synthetic-only Supabase project. Set the backend-only `DATABASE_URL` to its encrypted direct connection string, or its session pooler connection string if the runtime requires IPv4. The migration creates the `opd` schema. [Supabase PostgreSQL connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Connect the repository to Render and apply [render.yaml](FULL_CODE/render.yaml). Set `DATABASE_URL` and the exact frontend origin in `ALLOWED_ORIGINS`. Startup runs Alembic before starting the single Uvicorn process. Seed the synthetic test records from a trusted host with the same backend connection and a privately set demo password. Verify health and the WebSocket handshake. [Render Blueprint reference](https://render.com/docs/blueprint-spec)
3. Set the Vercel project root to `FULL_CODE/frontend` and publish the Vite `dist` directory. Set `VITE_API_URL` to the Render HTTPS origin and `VITE_WS_URL` to the corresponding WSS origin. The checked-in Vercel rewrite handles direct navigation to React Router paths. [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite)
4. On the deployed origin, rehearse login, intake, the synthetic emergency, missed reviews, reconnect, staffing, consultation completion and the operator comparison. Verify database persistence after backend restart. Use the local demo if the venue connection is unreliable.

## Limitations and known issues

- Educational prototype using synthetic data only; not suitable for clinical diagnosis or autonomous clinical decisions. Clinician review is required.
- Model-enabled assessment depends on the H1 assets being available and correctly configured. Missing assets leave deterministic rules and manual review available.
- Unresolved reports are referred to staff, and unavailable time estimates are suppressed.
- Official queue-policy replay requires the validation artifacts described in the H1 guide.
- Hosted demonstrations depend on network and service availability; a local demonstration is recommended as a fallback.
- Current end-to-end feature status and test results must be verified by the team before submission; the README alone does not establish that every workflow passes.

## Impact and future scope

The prototype explores how a shared, urgency-aware outpatient workflow could help staff coordinate care and evaluate queue policies. Before real-world use, it would require clinical validation, representative data, privacy and security assessment, integration testing, and prospective evaluation with healthcare professionals. It is not a substitute for clinical judgment.
