# Clinical workflow verification

## H1 evidence for the synthetic OPD demo

| Requirement | Implementation | Reproducible check |
|---|---|---|
| Human review within 60 seconds | `visits.py` records start and decision timestamps and unrounded elapsed seconds in PostgreSQL audit events. `admin.py` counts durations ≤60 s. `admin.jsx` displays the percentage, denominator and mean. | Open a fresh nurse review, confirm with a reason and refresh. The same elapsed time must remain visible. Compare admin in a separate session. Incomplete reviews never enter the percentage. |
| Primer §§3 and 8 | `h1_rules.py` checks oxygen, severe distress, age-specific systolic pressure and pulse, temperature, pregnancy BP, amber bands and infant minimum level. `h1_intake.py` formats the evidence. `visits.py` preserves age in months and pregnancy for subsequent readings. | `tests/test_h1.py` checks edges, missing readings, 0/0, reversed BP, Fahrenheit, duplicate oxygen and invalid SpO₂. Policy tests supply controlled probabilities for uncertainty and disagreement. |
| Mandatory escalation and human decision | `portal.py` enforces the unresolved emergency limit. `snapshot.jsx` separates raw AI, measured triggers and confirmation. `nurse-intake.jsx` requires explicit submission with a reason. | `tests/clinical_flow_check.py` exercises real models, PostgreSQL, WebSocket, role access, failed inference, handover, duplicate timer reads, blocked downgrades and cross-dashboard totals. |

Run from `backend` with the existing environment. The second command needs local PostgreSQL database creation permission, the configured model manifest and synthetic seed support. It creates a separate database. Set `CHECK_REAL_OVERDUE=1` to include the 61-second wait.

```powershell
.venv/Scripts/python.exe -B -m pytest -q tests/test_h1.py
$env:CHECK_REAL_OVERDUE = "1"
.venv/Scripts/python.exe -B tests/clinical_flow_check.py
```

Observed on 2026-12-18 with isolated synthetic records

- 60 automated tests passed. In the real-model flow, the 82% SpO₂ case had raw Level 4 and mandatory Level 1 review. A 61.12 s overdue review remained unconfirmed until submitted. The emergency alert remained active. The two API cycles averaged 30.6 s with 1/2 within target, including the deliberate delay.
- Browser automation measured 9.0 s for a refill and 18.6 s for severe breathing difficulty. Admin updated live to 13.8 s and 2/2 within 60 s. Refresh preserved the emergency decision. These timings exclude registration and do not establish human performance. For a human benchmark, have staff review fresh synthetic visits and report all completed and unfinished cycles.
- A read-only comparison against the saved 8,872-row CSV found all 44 Level 1 and 248 Level 2 rule triggers preserved with Emergency/Casualty routing. This measures consistency with implemented rules only. Hidden labels, universal symptom recognition and real clinical safety are unverified.

## Earlier checks

- Start at cae4e74, tagged codex/pre-clinical-flow-cae4e74. Checkpoint 58566f0 covers inference retry, assignment validation and assessment timing.
- Apply Alembic 0006_doctor_specialty for the nullable doctor field. Department and duty determine eligibility. Specialty is a display field for nurse selection. New doctors start off duty.
- Opening nurse review starts one shared server clock per visit review cycle. A nurse confirmation or priority override stops it. Acknowledgement and handover leave it running. Admin totals count completed timed decisions only.
- Isolated Edge tests measured 1.497, 60.790 and 1.489 seconds. These are automation timings. Five official synthetic examples produced L1 by rule and L2 through L5 by model. The L1 walk-in form cannot reproduce ambulance arrival mode. These examples do not measure general accuracy.
- Separate patient, nurse, admin and doctor sessions verified creation, duty, chart delivery, start and completion. Wrong department assignment returned 409. Hindi and Telugu typed complaints reached inference. Synthetic English voice returned 200, Hindi and Telugu returned 503. Browser teardown logged Windows connection resets.
- 41 backend tests passed. Frontend lint and build passed. No model changes. No live test records. Remaining checks include genuine speech, clinical validation and concurrent multi-nurse review.
