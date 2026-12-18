# VitalFirst 360 · ZE26H29 · H1 / HC-01

Team Codex | ZENITH 2K26 | Synthetic OPD triage at Chandrapuri District Hospital

At this fictional government hospital, two first-contact doctors handle about 800 daily walk-ins. A first-come queue can delay an emergency behind routine visits. VitalFirst uses the recorded intake to suggest urgency, department and warning signs. Critical findings trigger immediate review even if inference fails. A nurse documents the clinical decision. This is a teaching prototype for fictional visits only. It cannot diagnose, prescribe or safely triage real patients.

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
|Nurse clock|Two scripted API confirmations under 60 s. Human performance unverified|[Workflow](FULL_CODE/backend/tests/clinical_flow_check.py)|
|Simulated emergency mean wait|21.990 → 1.299 min, 94.09% reduction with two doctors|[SimPy replay](FULL_CODE/docs/h1-simulation.json)|
|Technical checks|72 backend tests passed. ESLint and Vite build passed directly|[Verification record](FULL_CODE/docs/EVALUATION.md#verification)|

## Dataset and clinical decisions

The [trainer](FULL_CODE/ml/h1_train.py) sorts the official synthetic intakes by arrival time and joins labels by visit ID. August 3–21, 22–25 and 26–29, 2026 provide 15,154 fit, 3,074 tuning and 3,227 validation visits respectively. The final classifiers used all 21,455 labelled visits. August 30–September 9 supplies 8,872 unlabelled test visits. No test IDs overlap. [Shared preprocessing](FULL_CODE/backend/app/h1_features.py) combines frozen complaint embeddings with structured features. Character n-grams capture spelling variants.

**Required demo.** Show [the hard-coded rules](FULL_CODE/backend/app/h1_rules.py) and the recall table above. Inspect a recorded fall to SpO₂ 82% and the L1 warning. Invalid measurements produce warnings. Missing details or uncertain predictions can require nurse review. Critical readings still escalate when inference fails. The [nurse](FULL_CODE/frontend/src/nurse.jsx) reviews raw AI, safety findings and the human decision separately. [Confirmation](FULL_CODE/backend/app/portal.py) requires accountable review and protects unresolved emergencies. The timer never authorizes a downgrade.

## Reviewer map

| Check | Evidence |
|---|---|
| Submission | [8,872 predictions](submission/H1_predictions.csv) · [read-only validator](FULL_CODE/ml/check_submission.py) |
| Safety and scoring | [Matrix, thresholds, results and limitations](FULL_CODE/docs/EVALUATION.md) · [confusion matrices](FULL_CODE/docs/h1-validation.json) |
| Reproduction | [Pinned assets and training commands](FULL_CODE/docs/H1.md) · [training and export](FULL_CODE/ml/h1_train.py) |
| Clinical demonstration | [Workflow checks](FULL_CODE/backend/tests/clinical_flow_check.py) · [API and concurrency tests](FULL_CODE/backend/tests/test_api_postgres.py) |

The official H1 pack specifies **one** prediction file. The other required deliverables are this README and all source in FULL_CODE. Keep .gitignore alongside them in ZE26H29_H1.zip. The scorer reads only a prediction CSV and matching truth. Judges need the source and setup instructions separately.

## Architecture and features

1. [React, Vite and Tailwind](FULL_CODE/frontend/src/) provide patient intake, nurse review, doctor consultation, admin and operator views. [API client](FULL_CODE/frontend/src/api.js) and [session](FULL_CODE/frontend/src/session.jsx) handle authenticated requests.
2. [FastAPI](FULL_CODE/backend/app/main.py) validates inputs, checks roles and serves the queue and live events. [Local inference](FULL_CODE/backend/app/h1.py) and [safety assessment](FULL_CODE/backend/app/h1_rules.py) are distinct. [SimPy](FULL_CODE/backend/app/h1_simulation.py) replays fictional arrivals outside the live queue.
3. [PostgreSQL repository](FULL_CODE/backend/app/db.py) and [Alembic migrations](FULL_CODE/backend/migrations/versions/) persist clinical events, revisions, assignments and consultations. Use one API worker for the in-process WebSocket hub.

[Visit ordering and assignment](FULL_CODE/backend/app/visits.py) use the confirmed department, doctor availability and current revision. [WebSocket notifications](FULL_CODE/backend/app/live.py) update authorized dashboards. See the [Rule 2 and Rule 12 matrix](FULL_CODE/docs/EVALUATION.md#participant-slides).

## Local setup

Use PowerShell 7, Python 3.14.6 x64, Node 22.24.0 with npm and a running PostgreSQL server (tested environment, not minimum versions). Run from the extracted root. Use a new empty database owned by the application role. Do not point tests at an existing hospital database.

~~~powershell
createdb -U postgres vf_demo
cd FULL_CODE
python -m venv backend/.venv
./backend/.venv/Scripts/Activate.ps1
# From FULL_CODE with the new virtual environment active (Windows x64, Python 3.14.6).
python -m pip install -r backend/requirements-lock.txt
python -m pip check
$env:PACK = (Resolve-Path (Read-Host 'Extracted official H1 folder containing evaluate.py')).Path
$env:PYTHONPATH = "$PWD/backend"
python ml/check_submission.py $env:PACK
~~~

Restore the assets below **before** starting the model-enabled API. The CSV check needs the official pack, NumPy and pandas, but no weights or database. Never score the test CSV against train_labels.csv.

### Restore models

Leave the H1 dataset outside Git. Use the [pinned snapshot instructions](FULL_CODE/docs/H1.md) from FULL_CODE for MiniLM and Whisper. Place the four custom files listed in the [integrity table](FULL_CODE/docs/EVALUATION.md#artifact-integrity) directly in backend/model-output, plus h1-replay.json for replay. These files are excluded. If the organizers permit external assets, download the [team model-output.zip](https://drive.google.com/file/d/1pgu7VCPo29iOdAeMXEj2MFB60ty-0MqC/view?usp=drive_link). Extract it to a temporary folder and verify the custom files against the SHA-256 table before use. The final manifest path must be `FULL_CODE/backend/model-output/manifest.json`. Avoid nesting a second `model-output` folder. Use the pinned snapshot instructions for any missing pretrained assets. Without the team bundle, the documented validate → simulation → final phases rebuild from official labelled data, with possible numerical differences. Run export only in a disposable copy because it replaces the CSV. A fresh clone alone cannot reproduce live ML.

### Backend

From FULL_CODE with the environment active, set these process variables or use the [backend example](FULL_CODE/backend/.env.example). Use a URL-encoded password in the database URI. Keep all secrets local.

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

Run admin initialization only once. Department provisioning via app.h1_intake requires the restored manifest. If assets are unavailable, omit that step and expect degraded service with manual review. Check http://127.0.0.1:8000/api/v1/health for database, models and whisper readiness. Optional MODEL_MANIFEST and WHISPER_MODEL_PATH override default locations. REVIEW_MINUTES (five comma-separated positive integers), UNSCORED_REVIEW_MINUTES and CONSULTATION_MINUTES control review intervals and estimates. Leave unset without agreed demo settings. REVIEW_SCAN_SECONDS and MODEL_TIMEOUT_SECONDS configure scanning and inference. ENABLE_VF104_DEMO is optional and unnecessary for general escalation.

### Frontend and walkthrough

In another terminal from the project root run these commands. [Frontend settings](FULL_CODE/frontend/.env.example) override API and socket addresses.

~~~powershell
cd FULL_CODE/frontend
npm ci
npm run lint
npm run build
$env:VITE_API_URL='http://127.0.0.1:8000'
$env:VITE_WS_URL='ws://127.0.0.1:8000'
npm run dev -- --host localhost --port 5173 --strictPort
~~~

If an incomplete npm launcher fails after dependencies are present, use node node_modules/eslint/bin/eslint.js src, node node_modules/vite/bin/vite.js build and node node_modules/vite/bin/vite.js --host localhost --port 5173 --strictPort.

Open http://localhost:5173 in separate tabs. Use demo_admin with its own password to configure available doctors for General Medicine and Emergency/Casualty. The seeded doctors initially belong to Demo OPD. Use the seed password for demo_patient, demo_patient_b, demo_nurse, demo_doctor, demo_doctor_b and demo_operator.

1. Register a fictional refill complaint. Inspect the nurse recommendation, safety panel and clock. Confirm the priority with a reason for any override. Assign an eligible doctor, review and complete the consultation. Check patient history.
2. On a second waiting visit report severe breathing difficulty. Have the nurse record SpO₂ 82% with measurement time. Show [assess](FULL_CODE/backend/app/h1_rules.py), the urgent warning and protected queue. Confirm safely and review the timeline. Show emergency recall including abstentions and direct recall separately.
3. Compare [arrival and dynamic schedules](FULL_CODE/docs/h1-simulation.json). These are simulated waits.

## Validation and testing

For official scoring, use the original validation artifacts under backend/model-output/validation. These are excluded. If unavailable, see the [separate reproduction steps](FULL_CODE/docs/H1.md). Rebuilding validation requires training. The commands below only score retained outputs. Run from FULL_CODE with PACK set. Use a disposable checkout for the export command documented in H1.md.

~~~powershell
$v = 'backend/model-output/validation'
python "$env:PACK/evaluate.py" --submission "$v/baseline.csv" --truth "$v/truth.csv" --out "$env:TEMP/h1-baseline.json"
python "$env:PACK/evaluate.py" --submission "$v/combined.csv" --truth "$v/truth.csv" --out "$env:TEMP/h1-combined.json"
~~~

From FULL_CODE/backend in a separate activated shell, use another empty database with the same model configuration. The extra workflow check requires local CREATEDB privileges and creates its own synthetic database.

~~~powershell
$env:TEST_DATABASE_URL = Read-Host 'Disposable PostgreSQL URL' -MaskInput
$env:DATABASE_URL = $env:TEST_DATABASE_URL
python -m pytest -q
python tests/clinical_flow_check.py
~~~

Without TEST_DATABASE_URL integration tests skip. Without the bundle the parity test skips. There is no frontend unit-test script. Review [limitations and verification evidence](FULL_CODE/docs/EVALUATION.md) before demonstrating.

## AI usage, originality and licences

ChatGPT and Codex assisted with implementation, debugging, tests, documentation and packaging. They do not make live clinical decisions. The application calls its own FastAPI endpoints. It uses local models without a hosted LLM or autonomous clinical agent.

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
- The simulation increased overall mean wait from 24.060 to 24.283 minutes. It assumes no extra time for nurse review.
- Verification reused installed dependencies and local assets. The [Python lockfile](FULL_CODE/backend/requirements-lock.txt) pins the working Windows environment, including test tools, transitive dependencies and CPU PyTorch. Other platforms may require different wheels. A clean installation on another computer remains unverified. Separate custom model delivery needs organizer confirmation.

## Submission checklist

Use a fresh clone of the reviewed commit for **ZE26H29_H1.zip**. Include README.md, .gitignore, FULL_CODE/ and the Git-tracked submission/H1_predictions.csv. Exclude datasets, weights, databases, dumps, credentials, environments, node_modules and build output. Keep only credential-free example settings.

The exact header is `visit_id,triage_level,department,red_flags,confidence`. Include each test ID once. Use 1–5 or ABSTAIN, an official department (blank allowed only on abstention), semicolon-separated official codes or blank, and confidence in [0,1] or blank. Confirmation of format does not evaluate hidden labels.
