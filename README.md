# VitalFirst 360

**Team Codex · ZE26H29 · ZENITH 2K26 · Healthcare H1 / HC-01**

At the fictional Chandrapuri District Hospital, two first-contact doctors see about 800 daily walk-ins. A first-come queue can delay emergencies, especially when symptoms change after registration. VitalFirst connects patient intake, nurse-led triage and doctor handoff in one priority queue. For each visit, it recommends a triage level from 1 (most urgent) to 5 (least urgent), a department and any detected red flags. If it cannot assess a visit reliably, it returns `ABSTAIN` for immediate nurse review.

**Synthetic teaching prototype only.** Clinicians review decisions. The system cannot diagnose, prescribe or safely triage real patients.

[Submission repository](https://github.com/dikshajaincse-sudo/VitalFirstFinal) · [Results](#results-on-the-same-3227-held-out-visits) · [Architecture diagram](#architecture-and-main-components) · [Setup](#local-setup) · [Tests](#verification-how-to-run-tests) · [Submission checklist](#submission-checklist)

## Results on the same 3,227 held-out visits

The official evaluator compared both systems against the same 117 emergencies and 3,110 other visits. [Full metrics and confusion matrices](FULL_CODE/docs/h1-validation.json) · [Verification and missed cases](FULL_CODE/docs/EVALUATION.md#verification)

|Official measure|Pack baseline|VitalFirst|
|---|---:|---:|
|Primary score|0.449513|**0.876411**|
|Normalised safety|0.403076|0.872861|
|Emergency recall including referral|62/117 (52.99%)|109/117 (93.16%)|
|Direct L1/L2 · referred · missed emergencies|59 · 3 · 55|98 · 11 · 8|
|Department accuracy|64.18%|95.54%|
|Red-flag micro F1|0.375000|0.708333|
|Total cost, lower is better|2,756|587|

The score combines 60% safety, 20% emergency recall, 10% department accuracy and 10% red-flag micro F1. Direct detection was **83.76%**. ABSTAIN sends a case to a nurse and counts towards official recall. The pack's approximate baseline references (0.46 training, 0.47 test) concern different populations. **VitalFirst's hidden-test score is unknown.**

|Check|Measured result|Evidence|
|---|---|---|
|Recorded danger signs|292/292 rule-triggered visits escalated, including symptom rules|[Preflight](FULL_CODE/ml/check_submission.py) and [rule boundaries](FULL_CODE/docs/EVALUATION.md#safety-trace)|
|Test format|8,872 exact IDs, 482 abstentions, zero missing or duplicate IDs|[CSV](submission/H1_predictions.csv)|
|Nurse clock|Two scripted API confirmations finished within 60 s. Earlier browser automation measured 9.0 s for a refill and 18.6 s for severe breathing difficulty, excluding registration. Human review time remains unverified.|[API check](FULL_CODE/backend/tests/clinical_flow_check.py) · [Browser timings](FULL_CODE/docs/clinical-flow-verification.md#h1-evidence-for-the-synthetic-opd-demo)|
|Simulated emergency mean wait|21.990 → 1.299 min, 94.09% reduction with two doctors|[SimPy replay](FULL_CODE/docs/h1-simulation.json)|
|Technical checks|72 backend tests passed. ESLint and Vite build passed directly|[Verification record](FULL_CODE/docs/EVALUATION.md#verification)|

### Dataset and scoring

The [trainer](FULL_CODE/ml/h1_train.py) sorts the official synthetic intakes by arrival time and joins labels by visit ID. August 3–21, 22–25 and 26–29, 2026 provide 15,154 fit, 3,074 tuning and 3,227 validation visits respectively. The final classifiers used all 21,455 labelled visits. August 30–September 9 supplies 8,872 unlabelled test visits. No test IDs overlap. [Shared preprocessing](FULL_CODE/backend/app/h1_features.py) combines frozen complaint embeddings with structured features. Character n-grams capture spelling variants.

The official evaluator charges 20 for a missed emergency and zero for either emergency level on a true emergency. For other visits, under-triage costs two per level and over-triage costs one per level, capped at four. Abstention is free for emergencies and unassessable visits, otherwise it costs 1.5. [Scoring details and safety thresholds](FULL_CODE/docs/EVALUATION.md) explain how cost is normalized.

## Reviewer map

| Check | Evidence |
|---|---|
| Submission | [8,872 predictions](submission/H1_predictions.csv) · [read-only validator](FULL_CODE/ml/check_submission.py) |
| Safety and scoring | [Matrix, thresholds, results and limitations](FULL_CODE/docs/EVALUATION.md) · [confusion matrices](FULL_CODE/docs/h1-validation.json) |
| Reproduction | [Pinned assets and training commands](FULL_CODE/docs/H1.md) · [training and export](FULL_CODE/ml/h1_train.py) |
| Clinical demonstration | [Workflow checks](FULL_CODE/backend/tests/clinical_flow_check.py) · [API and concurrency tests](FULL_CODE/backend/tests/test_api_postgres.py) |
| Interfaces | [API contract 1.1](FULL_CODE/docs/API_CONTRACT.md) · [Patient and nurse extension](FULL_CODE/docs/PATIENT_NURSE_EXTENSION.md) |
| Operations | [Deployment configuration](FULL_CODE/render.yaml) · [Clinical flow verification](FULL_CODE/docs/clinical-flow-verification.md) |

The approved API contract identifies the five queue lists in API 10 and open alerts in API 13. Its revision history records the approval.

## Core workflow

| Role or step | Action | Intended benefit |
|---|---|---|
| Patient | Register, submit symptoms, receive a token, track the queue and request reassessment | Bring changes in condition to staff attention |
| Assessment | Evaluate the complaint and vitals with independent safety rules and an optional model recommendation | Keep urgent review available if inference fails |
| Nurse | Verify readings, review alerts, document any override and confirm urgency and destination | Keep a clinician accountable for routing |
| Doctor | Review assigned visits, start and complete consultations | Preserve continuity across handoffs |
| Operator | Inspect queues and compare policies on identical synthetic arrivals | Measure congestion and scheduling trade-offs |

These are workflow goals. The measurements above cover synthetic data and automated checks only.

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

1. [React, Vite and Tailwind](FULL_CODE/frontend/src/) provide patient intake, nurse review, doctor consultation, admin and operator views. [API client](FULL_CODE/frontend/src/api.js) and [session](FULL_CODE/frontend/src/session.jsx) handle authenticated requests.
2. [FastAPI](FULL_CODE/backend/app/main.py) validates inputs, checks roles and serves the queue and live events. [Local inference](FULL_CODE/backend/app/h1.py) and [safety assessment](FULL_CODE/backend/app/h1_rules.py) are distinct. [SimPy](FULL_CODE/backend/app/h1_simulation.py) replays fictional arrivals outside the live queue.
3. [PostgreSQL repository](FULL_CODE/backend/app/db.py) and [Alembic migrations](FULL_CODE/backend/migrations/versions/) persist clinical events, revisions, assignments and consultations. Use one API worker for the in-process WebSocket hub.

[Visit ordering and assignment](FULL_CODE/backend/app/visits.py) use the confirmed department, doctor availability and current revision. [WebSocket notifications](FULL_CODE/backend/app/live.py) update authorized dashboards. See the [Rule 2 and Rule 12 matrix](FULL_CODE/docs/EVALUATION.md#participant-slides).

The live database uses the `opd` schema. The simulation uses separate synthetic inputs and never writes to the live queue. The diagram shows the main interfaces. Administration is also available in the React client.

## Local setup

Use a new synthetic PostgreSQL database. The verified local runtime used Windows x64, Python 3.14.6 and Node 22.24.0. For Node 22 use 22.12 or later. The commands assume PowerShell 7, PostgreSQL client tools and npm. Start in the extracted project root.

### 1. Prepare the environment and validate the CSV

Keep the extracted official H1 pack outside Git with `evaluate.py`, `baseline/`, `sample_submission.csv` and `data/` intact. Select that directory when prompted. The CSV check needs the pack, NumPy and pandas. It runs without weights or a database connection.

~~~powershell
createdb -U postgres vf_demo
cd FULL_CODE
python -m venv backend/.venv
./backend/.venv/Scripts/Activate.ps1
python -m pip install -r backend/requirements-lock.txt
python -m pip check
$env:PACK = (Resolve-Path (Read-Host 'Extracted official H1 folder containing evaluate.py')).Path
$env:PYTHONPATH = "$PWD/backend"
python ml/check_submission.py $env:PACK
~~~

The [Python lockfile](FULL_CODE/backend/requirements-lock.txt) pins 96 packages including test tools, transitive dependencies and CPU PyTorch. If the Windows pins are incompatible with another platform, use a separate environment and substitute `python -m pip install -r backend/requirements-dev.txt -r backend/requirements-models.txt` for the lockfile install from `FULL_CODE`. Run `python -m pip check` afterwards. This alternative permits version ranges.

### 2. Restore models before starting the API

If organizers permit external assets, download the [team model-output.zip](https://drive.google.com/file/d/1pgu7VCPo29iOdAeMXEj2MFB60ty-0MqC/view?usp=drive_link) and extract it in a temporary directory. Verify the [SHA-256 checksums](FULL_CODE/docs/EVALUATION.md#artifact-integrity). Place one matching schema 2 bundle under `FULL_CODE/backend/model-output/` without nesting another directory of the same name.

| Asset | Required contents |
|---|---|
| Team-trained inference | `manifest.json`, `urgency.cbm`, `department.cbm`, `lexical.npz` directly under model-output |
| MiniLM | Complete `encoder/` including weights, tokenizer, pooling configuration and `revision.txt` |
| Multilingual Whisper Base | Complete `whisper/` including `model.bin`, `tokenizer.json`, `vocabulary.txt` and `config.json` |
| Official queue replay | `h1-replay.json` generated from validation results and the arrival log |

The [H1 guide](FULL_CODE/docs/H1.md) provides pinned pretrained snapshots and separate reproduction commands. MiniLM and the submitted CSV cannot replace the custom classifiers. Without the team bundle, rebuilding requires validation, replay preparation and final fitting on the official labelled data. Numerical results can differ. Skip training and export when restoring existing assets. Export overwrites the CSV, so run it only in a disposable copy.

### 3. Configure the application

Use the [backend example](FULL_CODE/backend/.env.example) and [frontend example](FULL_CODE/frontend/.env.example) for file-based configuration or set the process variables below. Paths in this table start under `FULL_CODE/`. Keep credentials private and URL-encode passwords in connection strings.

| Setting | Location and purpose |
|---|---|
| `DATABASE_URL`, `ALLOWED_ORIGINS` | Backend environment or `backend/.env`. Use the database owner and exact browser origin. |
| `DEMO_SEED_PASSWORD`, `ADMIN_LOGIN`, `ADMIN_PASSWORD` | Private provisioning environment. Use separate strong passwords of at least 12 characters. |
| `PACK`, `PYTHONPATH` | Official pack location and backend module path for evaluation tools. |
| `MODEL_MANIFEST`, `WHISPER_MODEL_PATH` | Optional overrides for the default manifest and speech folder above. |
| `HF_HUB_OFFLINE`, `ENABLE_VF104_DEMO` | Set offline mode to 1 after restoring assets. Leave the optional fixture switch false for normal use. |
| `MODEL_TIMEOUT_SECONDS`, `REVIEW_SCAN_SECONDS` | Defaults of 15 seconds for inference and 10 seconds for review scans. |
| `REVIEW_MINUTES`, `UNSCORED_REVIEW_MINUTES`, `CONSULTATION_MINUTES` | Optional approved settings. Use five comma-separated positive integers in urgency order for the first and positive minutes for the others. Missing settings can suppress estimates and require staff review. |
| `VITE_API_URL`, `VITE_WS_URL` | Frontend environment or `frontend/.env.local`. Use matching HTTP and WebSocket origins without `/api/v1`. |
| `TEST_DATABASE_URL` | Backend tests only. Use a different empty database. |

### 4. Start the backend

Continue from `FULL_CODE` with the virtual environment active. Use port 8000 throughout this walkthrough. The H1 guide uses 8001 as an alternative. If switching, update both frontend URLs.

~~~powershell
cd backend
$env:DATABASE_URL = Read-Host 'postgresql+psycopg://USER:PASSWORD@localhost:5432/vf_demo' -MaskInput
$env:ALLOWED_ORIGINS = 'http://localhost:5173'
$env:HF_HUB_OFFLINE = '1'
$env:DEMO_SEED_PASSWORD = Read-Host 'Private synthetic password (12+ characters)' -MaskInput
$env:ADMIN_LOGIN = 'demo_admin'
$env:ADMIN_PASSWORD = Read-Host 'Separate admin password (12+ characters)' -MaskInput
python -m alembic upgrade head
python -m app.seed
python -m app.admin
python -m app.h1_intake
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
~~~

Run admin initialization once. The seed stores fictional records in PostgreSQL and preserves existing visits, passwords and duty states on repeat runs. Use `python -m alembic upgrade head` for schema upgrades. Department provisioning via `app.h1_intake` requires the manifest. Without it, skip that command and expect degraded service with deterministic checks and manual review. Verify database, model and speech readiness at http://127.0.0.1:8000/api/v1/health.

### 5. Start the frontend

In a second terminal from the project root, install the locked frontend dependencies, check the source and start Vite.

~~~powershell
cd FULL_CODE/frontend
npm ci
npm run lint
npm run build
$env:VITE_API_URL='http://127.0.0.1:8000'
$env:VITE_WS_URL='ws://127.0.0.1:8000'
npm run dev -- --host localhost --port 5173 --strictPort
~~~

If the npm launcher is incomplete and dependencies are already installed, the direct equivalents are `node node_modules/eslint/bin/eslint.js src`, `node node_modules/vite/bin/vite.js build` and `node node_modules/vite/bin/vite.js --host localhost --port 5173 --strictPort`.

Open [the local web app](http://localhost:5173) or [FastAPI Swagger UI](http://localhost:8000/docs). The frontend defaults to the local API. Use `frontend/.env.local` if your API origin differs. Use the same frontend hostname in `backend/.env` and in the browser so the socket origin matches.

## Demo roles and jury walkthrough

Open each role in a separate tab. Each tab stores its session in sessionStorage and revalidates it on reload. Use `demo_admin` with the separate admin password to configure available doctors for General Medicine and Emergency/Casualty. Seeded doctors initially belong to Demo OPD.

The seed password applies to `demo_patient`, `demo_patient_b`, `demo_nurse`, `demo_doctor`, `demo_doctor_b` and `demo_operator`.

1. **Routine visit.** Register a fictional refill complaint. Inspect the nurse assessment clock, recommendation and safety warnings. Document any override, confirm the destination and assign an eligible doctor. Complete the consultation and check patient history.
2. **Escalation.** On another waiting visit, report severe breathing difficulty. Record SpO₂ 82% with a measurement time. Show the [hard-coded rules](FULL_CODE/backend/app/h1_rules.py), L1 warning and Emergency/Casualty destination. This works independently of the VF-104 fixture. Missing or invalid measurements require attention. Critical readings still escalate during inference failure.
3. **Human decision.** In the [nurse workspace](FULL_CODE/frontend/src/nurse.jsx), distinguish raw AI output from safety warnings and the [confirmed decision](FULL_CODE/backend/app/portal.py). Verify emergency protection, the timeline, doctor handoff and admin timing summary. The clock never authorizes a downgrade.
4. **Required recall evidence.** Show the held-out results above. Explain which emergencies received L1/L2, which went to review and which were missed.
5. **Queue comparison.** As operator, compare arrival order and dynamic scheduling using the same workload. Show assumptions, emergency waits and the effect on routine patients.

## Verification (how to run tests)

### Score retained validation predictions

Run from `FULL_CODE` with `PACK` set. The original validation files are excluded from Git. Scoring requires the matching holdout truth and forecasts. Never pair the test submission with training labels.

~~~powershell
$v = 'backend/model-output/validation'
python "$env:PACK/evaluate.py" --submission "$v/baseline.csv" --truth "$v/truth.csv" --out "$env:TEMP/h1-baseline.json"
python "$env:PACK/evaluate.py" --submission "$v/combined.csv" --truth "$v/truth.csv" --out "$env:TEMP/h1-combined.json"
~~~

### Check backend and clinical workflows

From FULL_CODE/backend in a separate activated shell, use another empty database with the same model configuration. The extra workflow check requires local CREATEDB privileges and creates its own synthetic database.

~~~powershell
$env:TEST_DATABASE_URL = Read-Host 'Disposable PostgreSQL URL' -MaskInput
$env:DATABASE_URL = $env:TEST_DATABASE_URL
ruff check app migrations tests
python -m pytest -q
# Optional: uncomment to wait 61 seconds and verify that an overdue review
# stays unconfirmed and is marked over target after manual confirmation.
# $env:CHECK_REAL_OVERDUE = "1"
python tests/clinical_flow_check.py
~~~

Without TEST_DATABASE_URL integration tests skip. Without the bundle the parity test skips. There is no frontend unit-test script. Review [limitations and verification evidence](FULL_CODE/docs/EVALUATION.md) before demonstrating.

Frontend lint and production build commands appear in [Local setup](#local-setup).

## Deployment

The checked-in Render blueprint installs only the lightweight backend requirements. Expect degraded model status unless the host also has compatible CPU dependencies, adequate capacity and persistent model assets. See [deployment limitations](FULL_CODE/docs/H1.md).

1. Provision a synthetic-only Supabase project. Set the backend-only `DATABASE_URL` to its encrypted direct connection string, or its session pooler connection string if the runtime requires IPv4. The migration creates the `opd` schema. [Supabase PostgreSQL connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Connect the repository to Render and apply [render.yaml](FULL_CODE/render.yaml). Set `DATABASE_URL` and the exact frontend origin in `ALLOWED_ORIGINS`. Startup runs Alembic before starting the single Uvicorn process. Seed the synthetic test records from a trusted host with the same backend connection and a privately set demo password. Verify health and the WebSocket handshake. [Render Blueprint reference](https://render.com/docs/blueprint-spec)
3. Set the Vercel project root to `FULL_CODE/frontend` and publish the Vite `dist` directory. Set `VITE_API_URL` to the Render HTTPS origin and `VITE_WS_URL` to the corresponding WSS origin. The checked-in Vercel rewrite handles direct navigation to React Router paths. [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite)
4. On the deployed origin, rehearse login, intake, the synthetic emergency, missed reviews, reconnect, staffing, consultation completion and the operator comparison. Verify database persistence after backend restart. Use the local demo if the venue connection is unreliable.

## AI usage and disclosure

The service calls its own FastAPI endpoints. The H1 classifiers, MiniLM encoder and voice transcription run locally. PyAV handles WAV and WebM in memory. The clinical workflow uses no hosted LLM or autonomous decision agent. The team describes its development tools below.

## Originality, pre-built code and licences

The hackathon permits code written for this event, open-source libraries, starter templates and AI coding assistants, with appropriate disclosure and licences. Application code from previous projects or other hackathons and code copied from another team are not permitted.

|Component and role|Licence and source|
|---|---|
|CatBoost urgency and department classifiers|[Apache-2.0 library](https://github.com/catboost/catboost). Team-fitted weights are separate assets.|
|Complaint encoder|[Multilingual MiniLM weights](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) and Sentence Transformers library, Apache-2.0|
|Editable speech input|[Faster-Whisper software](https://github.com/SYSTRAN/faster-whisper) and [Systran multilingual Base weights](https://huggingface.co/Systran/faster-whisper-base) separately declare MIT. PyAV decoding uses BSD-3-Clause.|
|Simulation, service and storage|SimPy, FastAPI, SQLAlchemy and Alembic use MIT. Uvicorn uses BSD-3-Clause, psycopg LGPL-3.0-only and [PostgreSQL its own licence](https://www.postgresql.org/about/licence/).|
|Training and scoring|pandas and scikit-learn use BSD-3-Clause. See installed NumPy and PyTorch distributions for bundled component notices.|
|Browser interface|[npm lock](FULL_CODE/frontend/package-lock.json) lists React, React Router, Tailwind, Vite, Axios, Radix Dialog, Recharts and Motion under MIT, Lucide React and qrcode.react under ISC and Inter and Manrope under OFL-1.1.|

These are direct dependency disclosures from package metadata and upstream model cards. H1 supplies the synthetic data, rubric, baseline and scorer. No redistribution licence is inferred. The [legacy schema 1 trainer](FULL_CODE/ml/train.py) matches development commit f3c678d byte-for-byte in Git. It is outside the active H1 pipeline. The initial import also contains the UI entry point. History cannot establish authorship before import. The team provides the following declaration.

### Originality declaration

Team Codex (ZE26H29) declares that we developed VitalFirst 360 specifically for the ZENITH 2K26 hackathon. We did not copy application code from another team, a previous project or another hackathon. We used the open-source libraries, pretrained models and official H1 materials credited above. ChatGPT and OpenAI Codex assisted with development, debugging, testing and documentation. We take responsibility for the submitted implementation.

## Limitations and known issues

- Eight missed emergencies include multilingual wording and incomplete measurements. [Diagnostic findings](FULL_CODE/docs/EVALUATION.md#missed-emergency-review) explain the gaps. The prototype is unsuitable for real patient care.
- Earlier synthetic Hindi and Telugu speech checks failed language validation. Confirm editable text and keep typed fallback available. Text parity does not establish speech accuracy.
- In the [two-doctor replay](FULL_CODE/docs/h1-simulation.json), switching from FCFS to dynamic priority raised the overall mean wait from 24.060 to 24.283 minutes and the 95th percentile from 66.033 to 84.700 minutes. The simulation assumes no extra time for nurse review.
- Verification reused existing dependencies and local assets. Fresh installation on another machine and hosted deployment remain unverified. Other platforms may need different wheels. Keep a local demonstration available if the venue network fails.
- Rehearse the current deployment before the presentation. Automated tests cannot establish human assessment speed or clinical safety.

## Impact and future scope

The prototype explores how a shared, urgency-aware outpatient workflow could help staff coordinate care and evaluate queue policies. Before real-world use, it would require clinical validation, representative data, privacy and security assessment, integration testing, and prospective evaluation with healthcare professionals. It is not a substitute for clinical judgment.

## Submission checklist

The H1 scorer reads one prediction CSV and matching truth. Judges also need the complete demo and prediction-generation source and setup instructions. The official test truth is hidden.

Before cloning, verify that both lockfiles and the prediction CSV are tracked. Use a fresh clone of the reviewed commit for **ZE26H29_H1.zip**. Include README.md, .gitignore, FULL_CODE/ and the Git-tracked submission/H1_predictions.csv. Exclude datasets, weights, databases, dumps, credentials, environments, node_modules and build output. Keep only credential-free example settings.

The exact header is `visit_id,triage_level,department,red_flags,confidence`. Include each test ID once. Use 1–5 or ABSTAIN, an official department (blank allowed only on abstention), semicolon-separated official codes or blank, and confidence in [0,1] or blank. Confirmation of format does not evaluate hidden labels.
