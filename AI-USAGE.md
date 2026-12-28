# AI-USAGE.md — AI Tool Disclosure

This project was built with an AI coding agent working directly in the developer's local repository, under human task specifications, phase-by-phase review, and automated/browser verification. This document records what was delegated to AI, what was decided by the developer, how AI-generated changes were tested, and concrete mistakes the AI made that were caught and corrected. Nothing below is fabricated.

---

## 1. AI tools used

| Tool | Model / runtime identifier | How it was used |
|---|---|---|
| **OpenCode** (AI coding agent harness) | Agent model name reported by runtime: **Big Pickle** (`providerID: opencode`, `modelID: big-pickle`) | Primary development agent across Phases 1–15: repository inspection, CSV profiling, Python/FastAPI/SQLite backend, React/Tailwind frontend, unit tests, HTTP & browser regression scripts, SQLite backup/restore verification, one-command launcher (`run.ps1`), and documentation (`README.md`, `backend/README.md`, `frontend/README.md`, `DEMO_SCRIPT.md`, `AI-USAGE.md` itself, and updates to analysis notes). |

- **Where it ran:** locally on the developer's Windows machine (`C:\Users\ELCOT\Desktop\BDM_Intersect`), using OpenCode's file (`read`, `write`, `edit`, `grep`, `glob`), PowerShell shell, Python execution, and in-app Chromium browser tools. Subagent/browser/network tools were used for verification and inspection.
- **What was NOT used:** no separate ChatGPT/Claude/Cursor accounts, no external AI code-generation SaaS, and no AI forecasting/ML models inside the application itself. `Agents.md` is the human/assignment-authored product brief (read by the AI as its specification).

---

## 2. What the AI assisted with (delegated task categories)

1. **Phase 1 — Dataset inspection and profiling (`DATA_ANALYSIS.md`):**
   - AI wrote and ran read-only Python CSV profiling scripts to count rows, blank values, duplicate keys, date-format patterns (`DD/MM/YYYY`, `YYYY-MM-DD`, `DD-Mon-YY`), credit-day variants (`COD` 103, `0` 99, `30 days` 105, numeric, blank 108), status casings, and town/territory overlap against `visit-log.csv`, and drafted `DATA_ANALYSIS.md`.
2. **Phases 2–3 — Backend database and CSV import:**
   - AI designed and implemented `backend/app/db.py` (`SCHEMA_SQL` with raw `*_raw` + normalized columns, indexes, `connect()` WAL/foreign-key/busy-timeout pragmas, `init_db()`), `backend/app/utils.py` (format-tolerant parsers), and `backend/scripts/import_csv.py` (idempotent `ON CONFLICT DO UPDATE` upserts plus `import_runs` logging and `import_summary.json`).
   - AI implemented core REST endpoints in `backend/app/main.py` and prioritisation in `backend/app/prioritisation.py`.
3. **Phases 4–9 — Dashboards, town aliases, visit workflow, prioritisation and React UI:**
   - AI implemented `backend/app/dashboard_service.py` (territory mapping, IST day-boundary helper `local_day_bounds_utc`, BDM dashboard and Management overview aggregations) and `backend/app/visit_service.py` (checklist templates per outlet type, scalar and checklist validation, visit service logic).
   - AI built the React single-page UI (`frontend/src/App.jsx`, `api.js`, `utils.js`, Tailwind styling): Management Overview, BDM Dashboard, Outlet Explorer with filters/pagination/search, Outlet Profile, and the Record Field Visit panel.
4. **Phase 13 — Visit integrity, immutability and audit trail:**
   - AI implemented merge-based partial saves and completion validation (`visit_integrity.py`), `visit_audit_log` and its append-only writers, `transition_rejected` logging on lifecycle `409` rejections, 11 SQLite triggers, partial unique index `idx_field_visits_one_active_per_bdm_outlet`, `BEGIN IMMEDIATE` write transactions, and the 15-test `backend/tests/test_visit_integrity.py` suite (along with the earlier 16 tests in `test_dashboard_date_boundaries.py`, `test_management_dashboard.py`, `test_town_aliases.py` — 31 tests total).
   - AI updated `frontend/src/App.jsx` so completed visits render locked (`disabled` controls, lock message), server `400` validation details are shown in the UI, and duplicate-start `409` auto-loads the existing open visit.
5. **Phase 14 — Final acceptance, regression, clean-environment proof, backup/restore and docs:**
   - AI wrote and executed isolated clean-copy verification scripts (`venv` + `pip install`, `npm ci`, repeatable CSV import, non-live ports), a 66-check HTTP regression script, browser-automation scripts run via OpenCode browser tools, and non-destructive SQLite backup/restore verification (online `Connection.backup()`, content-hash comparison, restore serving on port `8011`).
   - AI drafted all project documentation files listed in Section 1.
6. **Phase 15 — One-command launcher, Quick Start and clean-machine acceptance:**
   - AI implemented root `run.ps1` (Windows PowerShell 5.1 compatible): prerequisite checks (Python ≥3.10, Node ≥18, npm), occupied-port checks on `8000`/`5173` reporting owner PID(s) without killing other processes, script-relative path resolution, `.venv` creation + `pip install`, `npm ci` only when frontend dependencies are missing, CSV import via existing `backend/scripts/import_csv.py` **only when the configured DB file does not exist**, starting FastAPI (`8000`) and Vite (`5173`, `--strictPort`), readiness polling, opening `http://localhost:5173` in the default browser, and layered shutdown cleanup (`try/finally` process-tree `taskkill` + Windows Job Object `KILL_ON_JOB_CLOSE` + `Console.CancelKeyPress` stop flag).
   - AI ran isolated clean-machine acceptance tests, verified non-overwrite on restart and live DB/CSV integrity, updated README Quick Start and Section 6 with measured timings, and appended this Phase 15 disclosure. No application features or existing architecture were changed.

---

## 3. Decisions made or specified by the developer (and reviewed across phase gates)

The developer/assignment owner set direction through `Agents.md` and detailed phase-by-phase task instructions, acceptance criteria and reviews. Distinguishing these from AI implementation choices is important:

### Developer-specified / assignment-mandated decisions
- **Product scope and priorities:** BDM-first philosophy (build for the person travelling between shops, not a management feature checklist), module priorities P0–P3, maximum five checklist items varying by outlet type, owner-unavailable visits recordable without pretending a discussion happened, and minimal typing.
- **Technology stack family:** React, Vite, Tailwind CSS, Python FastAPI, SQLite (specified in `Agents.md`).
- **Explicit exclusions (out of scope):** complex authentication/RBAC, real-time employee tracking, AI sales forecasting, route optimisation, WhatsApp integration, push notifications, payment gateways, advanced BI reporting and complicated offline sync — plus explicit rules against modifying source CSVs or overwriting imported historical visits.
- **Phase-gated workflow and acceptance rules:** each phase was given by the developer with explicit goals and verification requirements. Examples from developer instructions:
  - Preserve pre-existing live QA records and imported history; never reset the live database or silently drop suspicious CSV rows.
  - Reject post-completion updates/re-completion/reopen with `409` (Phase 13 explicit rule — not returning an idempotent `200` on repeat complete) and protect integrity with both application checks and database-level enforcement, backed by an audit trail.
  - Run Phase 14 verification without adding new features or refactoring working architecture, using a clean isolated environment and reporting only checks actually performed.

### AI-proposed technical choices that the developer accepted through review
- **Standard-library `sqlite3`, `csv` and `unittest` instead of Pandas/SQLAlchemy:** `Agents.md` listed Python/Pandas under data processing, but for four clean-structured CSV files with `ON CONFLICT` upserts and only 2 runtime dependencies, AI proposed stdlib `sqlite3` + `csv` to avoid heavy dependencies and ORM complexity. Kept after review — documented honestly in `README.md` (no Pandas claim).
- **Separate tables for new visits vs imported history:** `field_visits` (+ `field_visit_checklist`, `visit_audit_log`) kept strictly separate from imported `visits` (`V00001` string IDs) rather than overloading one table with a `source` flag — preventing accidental mutation of historical logs by schema or trigger design.
- **Territory mapping rule chosen by empirical validation, not guesswork:** AI inspected `visit-log.csv` against town names, found cross-territory visits and alias variants, and proposed explicit `TERRITORY_TOWN_ALIASES` in `dashboard_service.py` mapping all 820 outlets (verified 87.4%–99.6% historical visit alignment per BDM, 95.2% overall), while flagging ambiguity in `DATA_ANALYSIS.md` rather than asserting town = exclusive geography.
- **Credit terms and missing data policy:** AI proposed storing both `*_raw` and normalized columns and displaying credit terms verbatim (`displayCreditDays` returns `COD` or `0` as-is, never equating them or blank) — directly implementing `Agents.md`'s "preserve original data" instruction.
- **Prioritisation anchored to dataset months with explicit precedence:** AI designed `never_billed` → `inactive` → `declining` → `active` rules (`2026-06`/`2026-07` recent window from data, ≥ 4 positive months, first-2 vs last-2 positive-month averages, −30% threshold on units OR value, missing months never treated as zero) and surfaced `reason` strings so a BDM can see the calculation logic.

---

## 4. How AI-generated changes were tested

### 4.1 Backend unit tests (automated, temp DBs)
Command run from `backend/` with the virtualenv Python:
```
python -m unittest discover -s tests
```
- **Result (Phase 14 clean venv AND workspace `.venv`):** `Ran 31 tests` — **OK**, exit code `0` (also re-run inside the fresh clean-room `.venv`).
- Breakdown verified from source: **4** in `test_dashboard_date_boundaries.py` (IST `UTC+05:30` half-open day bounds, including `2026-12-27T18:30:00Z` → IST `2026-12-28`), **7** in `test_management_dashboard.py` (metrics, completion deltas, remaining rules), **5** in `test_town_aliases.py` (territory aliases), **15** in `test_visit_integrity.py` (start, duplicate 409, 10-thread concurrent duplicate starts creating exactly 1 active visit, partial saves, partial checklist upserts, invalid checklist IDs/keys, completion preserving saved data, double-complete and post-complete rejection with no corruption, invalid status/timestamp rejection, concurrent completions producing one winner, concurrent partial checklist updates preserving all items, audit trail success/failure atomicity and SQL immutability, migration preserving legacy rows/triggers/partial index + live-DB read-only backup check, and imported-history/dashboard separation).

### 4.2 Phase 14 isolated clean-environment test (no touch to live DB)
Ran in `C:\Users\ELCOT\AppData\Local\Temp\opencode\ovm_phase14_clean` (clean source copy, default DB path inside that copy, `OVM_DB_PATH` not set):
- Fresh `python -m venv .venv` + `pip install -r backend/requirements.txt` → **succeeded in 84.8 s**.
- `python scripts/import_csv.py` run **twice** with default args → exit `0`, identical counts (`bdms=12, outlets=820, monthly_billing=2142, visits=5904`), 0 import issues.
- `npm ci` → exit `0` in **21.5 s** (warnings noted honestly in README: eslint deprecation, esbuild `allowScripts` notice, 2 dev-chain audit advisories).
- Production build with `VITE_API_BASE='http://127.0.0.1:8010' npm run build` → exit `0` (**2.05 s**); backend on `8010` and `vite preview` on `4173` (ports chosen to be inside backend's CORS allowlist). Workspace `npm run build` re-run at end of Phase 14 → exit `0`. Dev server HTTP smoke on `5174` also returned 200 HTML + `/src/main.jsx` (HTTP smoke only; not browser-tested on 5174 because 5174 is not CORS-allowed).
- ESLint (`npm run lint`) was also run in Phase 14 (read-only, no `--fix`) → **exit `1` with 21 findings**: 16 `react/prop-types`, 1 `no-unused-vars` (`dashboardLoading`), 4 `react/no-unescaped-entities`. These pre-existing static lint findings were documented in `README.md` (Section 11, item 12) and `frontend/README.md` rather than silently fixed via refactoring outside Phase 14 scope. They do not affect `vite build` or runtime (browser regression had 0 unexpected console errors).
- **66-check HTTP regression script** against `127.0.0.1:8010` (clean DB) → **66/66 PASSED** (full results saved to `phase14_clean_api_regression.json` in temp). Covered `/health` exact DB path, BDM list, pagination, all Explorer filter types/aliases including `Nellai` vs `Tirunelveli` behavior, invalid `priority` → 400, `OA0415` master/billing/10 imported visits + 404s, row-by-row match between `/management/overview` and each of the 12 `/dashboard` payloads, IST boundary checks, full visit lifecycle on API, 12 invalid `400` payloads leaving state and audit untouched, `409` transitions, partial-save merge, complete with partial checklist merge, post-complete immutability (`409`), audit ordering and disclaimer, `405` on PUT/DELETE audit route, **6 direct-SQL trigger blocks verified**, and an **8-way concurrent HTTP start** test yielding `1 × 201` and `7 × 409` followed by completing the winner.

### 4.3 Browser end-to-end regression (real Chromium via OpenCode browser tools)
Run against production preview `http://127.0.0.1:4173` talking to `http://127.0.0.1:8010` (clean temp DB only):
- **Management Overview & BDM Dashboard:** verified 12 BDM rows, metric cards matching `/management/overview` `summary` (`Total BDMs` 12, `Total assigned outlets` 820, `Completed visits today` matching API, `In-progress visits`, `Remaining assigned outlets`, `Outlets requiring attention` 622), global selector option `BDM006 — Jegan R (Thanjavur)`, BDM006 dashboard showing `OA0415` completed, attention and quick actions.
- **Outlet Explorer & `OA0415` profile:** **25/25** scripted assertions passed — initial `820 outlets` / 25 rows/page, Town `thanjavur` = 51, combined Town `thanjavur` + Outlet type `multi-yard` = 3 (matched API), Clear restores 820, Priority `declining` = 94, Status `__BLANK__` = 77, Type `mobile specialist` = 222, Assigned-to-BDM006 checkbox = 51, Next pagination button, code search `OA0415` = 1, name search `jeyam electronics` = 3 (matched API), and full `OA0415` profile assertions (`Thanjavur` canonical display, `COD`, `Not recorded` coordinates, `10 visit(s) • 6 billing record(s)`, `-30.8%` units and `-6.9%` value, `Newly recorded field visits` separate from and above `Historical visits`, `V00617` `shop closed` + `Order`, `V02941` `will order next week`, 6 monthly billing rows).
- **Full visit lifecycle in UI on `OA0044` (`Muthu Mobiles`, General Trade, credit `0`, blank status, Never billed, 13 imported visits) as BDM006 (visit ID `3`):**
  - Panel BDM pre-filled from global context (`BDM006`); start recorded check-in, `In progress` badge, disclaimer text, 5 General Trade checklist dropdowns; UI initially renders `'not_applicable'` in dropdowns while DB `checklist` has 0 rows until first save.
  - Completing with empty `main_issue`/`agreed_action` displayed server `Validation failed` + both `... is required to complete the visit` messages and left visit `in_progress`, `check_out_at` null and **0** `visit_completed` audit rows.
  - Partial save (`Visit progress saved.`) persisted `main_issue`, `payment_collected = 2500`, `follow_up_date = 2026-12-30` and checklist item 0 (`completed` + note `Met Arun M at counter`) in API.
  - `window.confirm = () => false` cancel path sent no completion request and kept `status = in_progress` without committing unsaved form text.
  - Resume via BDM Dashboard `Continue visit` restored all form values; full **page reload** (`browser.reload`) followed by duplicate `Start visit (record check-in)` triggered the expected `409` and UI auto-resumed the same visit ID with saved values and only 1 active visit.
  - Negative payment `-50` rejected by server (`payment_collected cannot be negative` shown in UI, saved payment unchanged at `2500`); completing with valid values (`payment_collected = 3500`, `next_order_units = 6`, `next_order_value = 312000`, checklist notes/responses updated) produced `Visit completed. Duration: ...`, `This visit is completed and locked.`, `Completed` badge, **all** `textarea, input, select` elements disabled plus disabled Save/Complete buttons, and field-history card rendering `[Done]`, `[Not done]` and `[N/A]` tags with no `Continue` button, while `Historical visits` stayed at `13 record(s)`.
  - Dashboard and Management Overview metric cards refreshed and matched API (`BDM006` completed 2 today, remaining 49 on the clean test DB after IDs 1 and 3 completed on BDM006 territory).
  - Opened `/field-visits/3/audit` directly in a browser tab (parsed JSON: `count = 20`, event types `visit_started`, `details_updated`, `checklist_updated`, `visit_completed`, disclaimer note) and `/docs` Swagger UI in a browser tab (`.swagger-ui` loaded, all 16 routes listed).
  - Console check: the **only** console entries were Chromium's automatic network status logs for the deliberate negative tests (`Failed to load resource: ... 400` on `/complete` and `409` on `/field-visits`); **zero unexpected JavaScript errors**.
- **What was NOT claimed from browser testing:** these checks were programmatic DOM/API assertions and event dispatches in Chromium — **no screenshot visual/pixel design review and no mobile viewport resize test were performed**, and they are not claimed here or in `README.md`.

### 4.4 Database backup / restore and non-mutation verification (Phase 14)
- Non-destructive live DB online backup via `sqlite3` `Connection.backup()` from a read-only (`mode=ro`) connection to `backups/outlet_visit_manager_backup_20261228_182058.db` (later checkpointed and set to `journal_mode=DELETE` so it is a single clean standalone file, `integrity_check = ok`, `foreign_key_check` 0 violations, SHA-256 `a15476f3d1a0023d948e7c2c4bcc53cf808a57d1f50f43c1858e4cb50e4ceff9`).
- **15/15** backup/restore checks passed:
  - Backup counts and SHA-256 hashes of deterministic row dumps for all 7 main tables identical to the pre-Phase-14 live baseline.
  - Re-running `init_db` 3 times preserved all rows and hashes.
  - Running `scripts/import_csv.py` on a **copy** of the backup exited `0`, preserved imported counts/hashes (`12/820/2142/5904`) and preserved **byte-identical** `field_visits` (7), `field_visit_checklist` (35) and `visit_audit_log` (39) content hashes, adding exactly 1 `import_runs` row.
  - Restoring a clean file copy (no stale `-wal`/`-shm`) into a fresh directory and serving it via Uvicorn on port `8011` (`OVM_DB_PATH` set to the restored path) returned `/health` with that exact DB path, and `GET` responses for BDM001 dashboard, Management Overview, `OA0001` field visits, visit 4 and visit 4 audit were **identical to the live server on port 8000**; re-completing completed visit 5 on the restored server still returned `409` (triggers/constraints intact). The port `8011` server was stopped afterwards.
  - Live DB itself matched the pre-Phase-14 baseline counts and hashes before and after all backup/restore work; pre-Phase-13 snapshot rows (original field visits IDs 1–4 and their 20 checklist rows) matched **4/4** and **20/20**, and all four CSV files' SHA-256 hashes were unchanged:
    - `bdms.csv` → `1647e504bf58eba1...`
    - `billing-monthly.csv` → `982156716c8f816d...`
    - `outlets.csv` → `8b7abdd127aa2d72...`
    - `visit-log.csv` → `cdbf62ce5ab4a917...`

### 4.5 Phase 15 one-command launcher and clean-machine acceptance (isolated copies only)

All launcher tests ran against isolated copies under `C:\Users\ELCOT\AppData\Local\Temp\opencode\` (never against the workspace live DB); the live DB was only ever opened `mode=ro` for before/after count and SHA-256 hash comparisons.

- **Cold start on final `run.ps1` (fresh copy with no `.venv`, `node_modules` or `.db`):** exact command `powershell -ExecutionPolicy Bypass -File .\run.ps1` reached `"Application is running!"` in **47.11 s** (pip/npm caches already warm on this machine; target <15 min). Created `<clean>\.venv` and `<clean>\frontend\node_modules`, imported CSVs into the clean DB only, and `/health` returned `status=ok`, exact clean DB path, and counts `{bdms:12, outlets:820, monthly_billing:2142, visits:5904}`. `http://localhost:5173/` returned HTTP 200 and CORS allowed `http://localhost:5173`.
- **Occupied-port protection (two tests):**
  - Against live workspace servers initially on `8000`/`5173`, launching `run.ps1` from `$env:TEMP` exited with code `1`, printed `Port 8000` and `Port 5173` and the occupying PID(s)/process info, did not kill any process, created no `.venv` in the workspace root, and left the live DB SHA-256 unchanged.
  - While final clean Run 1 was running, launching a **second** `run.ps1` (pointing at its own path from a non-repo CWD) exited `1` with clear port error messages while Run 1 stayed healthy.
- **CSV import data idempotency (clean DB only):** manually re-running `import_csv.py` on the populated clean DB exited `0`. Row counts and content SHA-256 hashes of `bdms`, `outlets`, `monthly_billing`, `visits`, `field_visits`, `field_visit_checklist` and `visit_audit_log` were **unchanged when `updated_at` is excluded**, and the new field visit remained intact. Honest nuance: `import_csv.py` re-stamps `updated_at` on upserted rows and appends one audit row to `import_runs` (`1` → `2`) on an explicit manual re-run — pre-existing import-script behavior, not silent data loss. `run.ps1` never triggers this on restart because it skips import entirely when the DB exists.
- **Warm restart non-overwrite (final clean Run 2, launched from a non-repo CWD):** ready in **9.19 s**; log confirmed `skipping npm ci` and `Skipping CSV import - existing database will NOT be reset`; `import_summary.json` mtime unchanged; **all 8 tables (including `updated_at` and `import_runs`) byte-identical** before vs after `run.ps1` startup; the completed QA field visit (`field_visits` count = 1) persisted.
- **Browser smoke + visit workflow on final clean instance (`http://localhost:5173` ↔ `http://localhost:8000`, clean DB only):**
  - Management Overview rendered live API data (`12` BDMs, `820` outlets, `622` requiring attention).
  - Outlet Explorer search `OA0415` opened `Jeyam Electronics` (`COD` credit term, `Declining`, `-30.8%` units trend, 6 billing records, 10 imported historical visits).
  - Visit form correctly **refused to start until a BDM was chosen** (`Select a BDM before starting the visit.`), then started check-in for `BDM006` (`Jegan R`), set the 5-item Multi-Yard checklist to `completed`, `completed`, `not_completed`, `not_applicable`, `completed` (verified exact in `field_visit_checklist.response`), filled main issue, agreed action, payment ₹15,000, next order 2 units / ₹1,58,000 and follow-up `2027-01-05`, and completed the visit.
  - Verified persisted in clean SQLite (`field_visits` ID `1`, `outlet_code='OA0415'`, `bdm_code='BDM006'`, `status='completed'`, `duration_minutes=3`, all amounts/dates matching). Reopening `OA0415` in a **fresh browser tab** displayed it under `Newly recorded field visits` (`1 record(s)`, `Completed`, `₹15,000`, `2 units / ₹1,58,000`, `2027-01-05`). **Console errors: 0.** Test tab closed afterward.
  - Same as Phase 14: these are DOM/API assertions and event dispatches in Chromium — **no pixel/visual screenshot review or mobile viewport resize test was performed here**.
- **Shutdown and cleanup verification (executed, with honest test-harness caveat):**
  - **Console-signal graceful shutdown:** sending `CTRL_BREAK_EVENT` (`GenerateConsoleCtrlEvent(1, 0)`) to the launcher's console triggered `run.ps1` cleanup: it logged `Shutdown complete. Ports 8000 and 5173 released.`, the launcher process exited (Run 2 `p.wait()` returned exit code `2` from console-break propagation), and `Get-NetTCPConnection` showed **0 listeners on ports 8000 and 5173**. All child PIDs were gone.
  - **Forced kill of launcher only:** running `taskkill /PID <launcher_pid> /F` **without `/T`** (so the launcher cannot run `finally` and no parent tree-kill is sent) still terminated **both** FastAPI and Vite automatically because of the Windows Job Object `KILL_ON_JOB_CLOSE` limit — verified 0 listeners on `8000`/`5173` and 0 surviving child PIDs.
  - **Caveat on synthetic `CTRL_C_EVENT`:** in this agent's non-interactive Windows session, synthetic `CTRL_C_EVENT` (`GenerateConsoleCtrlEvent(0, 0)`, group-PID variants, and `WriteConsoleInputW` of `0x03`) never reached PowerShell's Ctrl+C handler, so **physical keyboard Ctrl+C could not be keystroke-simulated in this environment and is not claimed as keystroke-tested**. `run.ps1` handles real Ctrl+C via `[Console]::CancelKeyPress` (sets a volatile stop flag and `$eventArgs.Cancel = $true`) plus `try/finally` cleanup, backed by the Job Object if the process is killed outright; Ctrl+C-interrupted PowerShell loops also unwind through `finally`.
- **Workspace regression (after restoring workspace dev servers on live DB):**
  - `backend`: `python -m unittest discover -s tests` → **Ran 31 tests — OK, exit code `0`** (4.971 s; live DB only opened `mode=ro` for online backup check).
  - `frontend`: `npm run build` → **exit code `0`** (`vite v5.4.21`, `✓ built in 3.33s`). `npm run lint` and `npm audit fix` were **not** run to modify anything; pre-existing lint/audit status is unchanged and documented in README.
- **Live DB and CSV integrity after all Phase 15 work:** live DB `PRAGMA integrity_check = ok`, all 8 table counts and row-dump SHA-256 hashes identical to the pre-Phase-15 baseline (`bdms:12, outlets:820, monthly_billing:2142, visits:5904, field_visits:7, field_visit_checklist:35, visit_audit_log:39, import_runs:3`), and all four CSV SHA-256 prefixes unchanged (`1647e504bf58eba1`, `982156716c8f816d`, `8b7abdd127aa2d72`, `cdbf62ce5ab4a917`). Workspace dev servers were restarted after testing (`/health` serving `C:\Users\ELCOT\Desktop\BDM_Intersect\backend\outlet_visit_manager.db`, Vite on `127.0.0.1:5173` and `::1:5173` returning HTTP 200).

---

## 5. Specific AI-generated mistakes caught and corrected (real examples)

Below are actual mistakes made by the AI during this project, how they were detected, and how they were fixed. Evidence is verifiable in the current code and files.

### Mistake 1 — Hand-written "legacy schema" test fixture drifted from real schema and leaked SQLite handles on Windows (Phase 13, `backend/tests/test_visit_integrity.py`)

- **What the AI wrote (initial `test_14` attempt):**
  1. Hand-wrote simplified `CREATE TABLE` DDL to simulate a pre-Phase-13 database instead of deriving from `SCHEMA_SQL`. The hand-written `outlets` DDL omitted the `status_normalized` column.
  2. Opened `sqlite3` connections (`connect(...)`) inside `tempfile.TemporaryDirectory()` blocks without reliably closing them in `finally` blocks before directory cleanup.
  3. Wrote audit-trail assertions in the legacy-DB portion of the test that queried the default test database (`self.db_path`) instead of the legacy database file (`legacy_path`).
- **How it was caught:**
  - Running the full `python -m unittest discover -s tests` failed — it did not pass silently:
    - `sqlite3.OperationalError: no such column: status_normalized` — raised when `init_db()` tried to execute `CREATE INDEX IF NOT EXISTS idx_outlets_status ON outlets(status_normalized)` against the hand-written legacy table, because the index did not yet exist so SQLite tried to build it on a missing column. A real pre-existing DB built from `SCHEMA_SQL` has that column; the AI's hand-typed fixture did not. That proved the test fixture — not just the migration — was unrealistic.
    - On Windows, `TemporaryDirectory` cleanup raised `PermissionError: [WinError 32]` (`The process cannot access the file because it is being used by another process`) because SQLite connections still held open file handles on `legacy.db` (and its WAL files).
    - Audit assertions read events from the wrong database file and failed to find the expected legacy-visit events.
- **How it was fixed (visible at `backend/tests/test_visit_integrity.py` lines 802–896):**
  - Derived the simulated pre-Phase-13 schema from `SCHEMA_SQL` itself (`init_db(raw)` at line 809), then dropped all triggers (`DROP TRIGGER IF EXISTS`) and `visit_audit_log` (`DROP TABLE visit_audit_log`, lines 810–813) to recreate the pre-trigger/pre-audit-table state. Comment on line 803 records this explicitly: `# Part A: exact pre-Phase-13 schema (all tables/indexes from SCHEMA_SQL, Phase 13 triggers/table removed).`
  - Wrapped every connection (`raw`, `conn`, `conn2`) in `try: ... finally: ...close()` (lines 807–848, 851–870, 880–893) and restored `os.environ["OVM_DB_PATH"]` back to `self.db_path` (line 894) before `legacy_dir.cleanup()` (line 896).
  - Queried `conn2 = connect(legacy_path)` for legacy audit assertions (`legacy_evs`, lines 880–889).
  - Re-ran the full test suite until all tests passed cleanly with zero temp-file cleanup errors.

### Mistake 2 — `check_in_at` immutability trigger written too broadly, breaking a legitimate in-progress test fixture (Phase 13, `backend/app/db.py`)

- **What the AI wrote:** In `trg_field_visits_attribution_immutable`, the AI initially made `check_in_at` immutable on **every** `UPDATE` to `field_visits` (condition equivalent to `OR NEW.check_in_at <> OLD.check_in_at` with no status guard), treating check-in timestamp like `bdm_code`/`outlet_code` from the moment of creation. The trigger's `RAISE(ABORT, ...)` message text still shows the original intent: `'Visit attribution cannot be modified and check_in_at is immutable once completed'`.
- **How it was caught:**
  - Running the existing `test_management_dashboard.py` suite failed on a pre-existing fixture at `backend/tests/test_management_dashboard.py` line 269:
    `conn.execute("UPDATE field_visits SET check_in_at=? WHERE id=?", (now_iso, vid))`
    That fixture intentionally moves an **`in_progress`** visit's check-in into the current IST day so that completing "now" lands in today's IST window regardless of what clock time the developer runs the test. The overly broad trigger aborted that `UPDATE` with `sqlite3.IntegrityError` and broke the test run.
  - This also highlighted a real design question: while `check_in_at` is server-set at visit creation via the API (client-supplied `check_in_at` is rejected with `400`), blocking corrections to still-open `in_progress` records at the SQL level was stricter than the stated rule ("immutable once completed") and incompatible with legitimate in-progress adjustments.
- **How it was fixed (visible in `backend/app/db.py` lines 206–212):**
  - Changed the trigger `WHEN` clause to scope `check_in_at` immutability to visits that have already left `in_progress`:
    ```sql
    WHEN NEW.bdm_code <> OLD.bdm_code OR NEW.outlet_code <> OLD.outlet_code
      OR (OLD.status <> 'in_progress' AND NEW.check_in_at <> OLD.check_in_at)
    ```
    And aligned the error text: `'Visit attribution cannot be modified and check_in_at is immutable once completed'`.
  - `bdm_code` and `outlet_code` remain immutable at **all** times (unconditional `NEW.bdm_code <> OLD.bdm_code OR NEW.outlet_code <> OLD.outlet_code` guard). Re-ran `test_management_dashboard.py` and the full suite — all 31 tests passed.

### Mistake 3 — Windows shell quoting bugs in verification commands (Phase 13/14 environment checks)

- **What the AI wrote:**
  1. Used `cmd /c set OVM_DB_PATH=C:\path\to\test.db && python -m uvicorn ...` to launch a test backend on a custom DB path. Because `cmd.exe` includes everything up to `&&` (including the trailing space before `&&`) in `set VAR=...`, the environment variable value became `C:\path\to\test.db ` **with a trailing space**. The server started, but resolved a database filename ending in a space (an unintended path), while tests expected the clean path.
  2. In PowerShell scripts written during verification, wrote strings interpolating `$var:` directly (e.g. `"$p:..."`), which PowerShell parses as a scoped/drive variable reference (`$env:PATH` style) and rejects at parse time (`Variable reference is not valid. ':' was not followed by a valid variable name character` / parser error).
  3. In Phase 14 clean-tree staging, issued parallel tool calls that both ran `New-Item -ItemType Directory -Path <same-parent>` without `-Force`, producing a `New-Item ... already exists` error from one of the parallel calls.
- **How it was caught and corrected:**
  - Bug 1 was caught because the AI **checked `GET /health` and compared its `"database"` field to the expected exact path** rather than trusting that the server started on port 8000/8010. Once the trailing-space path mismatch was visible in `/health`, AI switched to native PowerShell environment assignment `$env:OVM_DB_PATH = 'C:\path\to\test.db'` (which does not append trailing whitespace) and added exact `/health` `database` path assertions into the clean regression suite (which passed `h["database"] == str(restored_db)` and default-path equality checks). When restoring port 8011 in Phase 14, AI also ran `env["OVM_DB_PATH"] = str(restored_db)` via `subprocess.Popen(env=env)` — completely avoiding shell `set` quoting — and verified exact path equality in `/health`.
  - Bug 2 was caught immediately by PowerShell's parser error on script execution and fixed by wrapping variable names in braces (`${p}:`) or using `Join-Path`.
  - Bug 3 was caught by the failed `New-Item` command output and fixed by creating directories sequentially with `New-Item -ItemType Directory -Force`.

### Mistake 4 — Unverified assumptions about alias parity and `<select>` option values (caught during Phase 14 code/API and browser verification)

- **What the AI assumed (wrongly):**
  1. Assumed the Outlet Explorer town filter and BDM territory assignment shared the same alias mapping. Checking `backend/app/main.py` vs `backend/app/dashboard_service.py` directly proved they differ:
     - Explorer's `TOWN_ALIAS_TO_CANONICAL` (`main.py`) has **7 entries** including `tirupur → tiruppur` and `tiruchirapalli → trichy` (misspelling variant), and **omits `nellai`**.
     - Territory mapping's `TERRITORY_TOWN_ALIASES` (`dashboard_service.py`) also has 7 entries but includes `nellai → tirunelveli` and maps `tiruppur → tirupur` (the reverse direction for `tirupur`/`tiruppur`).
     - Consequence: BDM010 (`Tirunelveli`) has 66 assigned outlets, but Explorer lists `Tirunelveli` (47) and `Nellai` (19) separately. Explorer's `Tiruppur` label groups 55 outlets (including `Tirupur` variants) under label `Tiruppur` rather than `Tirupur`.
  2. In a browser test script, assumed `<select>` option values equaled their display labels and tried to set Outlet type dropdown value to `'Multi-Yard'`. DOM inspection showed `<option value="multi-yard">Multi-Yard</option>` (slugs/lowercase keys, and `mobile specialist`, `general trade`, `premium reseller` with spaces in lowercase). Setting `'Multi-Yard'` matched no option, so the select stayed `''` (all types) and the UI correctly continued showing `51 outlets` (town filter only) while the assertion script queried API with `multi-yard` and expected `3`.
- **How they were caught and corrected:**
  - Assumption 1 was disproved by grepping both maps and calling `/outlets-meta/filters` and `/outlets?town=...&assigned_bdm=...` to compare live counts. Instead of hiding the discrepancy or changing working alias logic late in Phase 14 (which the phase instructions forbade), AI documented it explicitly as a **known limitation** in `README.md` (Section 11, item 3) with exact counts and advised using the **Assigned to selected BDM** checkbox for full territory filtering.
  - Assumption 2 was caught immediately by the browser test's own assertion comparing UI total text against API `total` (`FAIL combined_town_type_filter_matches_api :: {"ui":"51 outlets","api":3}`), followed by inspecting `select.options` and `s.value` in the DOM. The test helper was fixed to set the actual option value (`'multi-yard'`, `'mobile specialist'`) and confirm `el.value` after dispatching `change`; the combined filter check then passed (`ui: "3 outlets", api: 3, selectVal: "multi-yard"`).
  - Two smaller AI test-script assertion bugs were also caught and corrected during that same browser run: (a) matching an exact concatenated string `'Newly recorded field visits0 record(s)'` that omitted the card's subtitle text between the heading and count (the app itself rendered `0 record(s)` correctly, `fv0Count: true`), and (b) a loop asserting `v === true` for every profile/completion flag including string fields like `apiStatus: "completed"` (so `apiStatus` failed the `=== true` check even though its value was exactly `"completed"`). Fixing the test assertions — not changing application code to satisfy broken assertions — returned the checks to green. Similarly, CSS-uppercase labels required reading `textContent` rather than `innerText` when comparing label casing.

### Mistake 5 — Windows Job Object `LimitFlags` set on a temporary struct copy, so `KILL_ON_JOB_CLOSE` was never actually applied (Phase 15, `run.ps1`)

- **What the AI wrote:** In `Initialize-LauncherJobObject`, the AI wrote `$info.BasicLimitInformation.LimitFlags = $info.BasicLimitInformation.LimitFlags -bor 0x2000` and passed `$info` to `SetInformationJobObject`, returning success without checking what the kernel had stored. Because `BasicLimitInformation` is a nested value-type `struct`, PowerShell unboxes it into a **temporary copy**; mutating a field on that temporary copy never wrote back to `$info.BasicLimitInformation`. `SetInformationJobObject` therefore received `LimitFlags = 0x0`, and `Initialize-LauncherJobObject` reported the guard as active.
- **How it was caught:**
  1. The AI did not trust `SetInformationJobObject`'s success return value — it queried the job back from the kernel with `QueryInformationJobObject` and found `LimitFlags = 0x0` instead of `0x2000` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`).
  2. Force-kill isolation testing (`taskkill /PID <launcher_pid> /F` **without `/T`**, bypassing PowerShell `finally` and parent tree-kill) confirmed child servers survived unless the Job Object flag was genuinely applied in the kernel.
- **How it was fixed:**
  - Assigned to a local struct variable first and wrote it back onto the parent struct:
    `$bl = $info.BasicLimitInformation; $bl.LimitFlags = $bl.LimitFlags -bor 0x2000; $info.BasicLimitInformation = $bl`
  - Added a `SetInformationJobObject` return check **plus a `QueryInformationJobObject` readback** inside `Initialize-LauncherJobObject` that verifies `(LimitFlags -band 0x2000)` is non-zero before the handle is accepted (throws otherwise).
  - Re-ran the force-kill test on the launcher only: both servers died immediately and ports `8000`/`5173` dropped to 0 listeners, proving OS-level cleanup works independently of PowerShell `finally`.

### Mistake 6 — Synthetic console-API test harness gave false "Ctrl+C broken" results and an `edit` merge swallowed a variable assignment (Phase 15 verification)

- **What the AI did wrong:**
  1. Assumed that calling `GenerateConsoleCtrlEvent(0, 0)` (and later `GenerateConsoleCtrlEvent(0, <pid>)`) or writing a `0x03` keystroke via `WriteConsoleInputW` into `CONIN$` from a helper process reproduces a human pressing **Ctrl+C** in an interactive PowerShell window. When the launcher did not stop, the AI initially treated it as a bug in `run.ps1`'s shutdown logic and changed shutdown code repeatedly.
  2. In a separate PowerShell edit on `run.ps1`, the replacement string omitted a trailing newline, accidentally merging `Write-Step ...` and `$pythonExe = $null` onto one line and swallowing the assignment (only caught because the AI ran AST parse and line-by-line inspection afterward and restored `$pythonExe = $null` on its own line).
- **How the console test mistake was diagnosed (using OS evidence instead of guesswork):**
  - Calling `AttachConsole(launcherPid)` succeeded and `GetConsoleProcessList` listed 6 PIDs on that console, proving the helper really was attached to the right console (not a cross-session permission issue).
  - `GenerateConsoleCtrlEvent(0, 15356)` returned `err = 87` (`ERROR_INVALID_PARAMETER`), revealing `15356` was not a process-group ID, while `node` and backend PIDs started via PowerShell `Start-Process` **were** group IDs (`.NET`/`Start-Process` creates new process groups, in which `CTRL_C_EVENT` is disabled by default until explicitly enabled — explaining why node/uvicorn ignored targeted `CTRL_C_EVENT` too).
  - Reading `GetNumberOfConsoleInputEvents` on `CONIN$` showed injected `WriteConsoleInputW` records sitting **unread** in the input queue (PowerShell was in `Start-Sleep`, not reading console input), whereas `GenerateConsoleCtrlEvent(1, 0)` (`CTRL_BREAK_EVENT`) was delivered immediately and cleanly exercised `run.ps1`'s `try/finally` shutdown to completion.
  - Confirmed separately that force-killing the launcher also cleans up both servers via the fixed Job Object.
- **How it was fixed:**
  - Added explicit `[Console]::CancelKeyPress` handling in `run.ps1` (sets a volatile `[LauncherSignal]::StopRequested = $true` flag and `$eventArgs.Cancel = $true`, polled every 400 ms by the main loop, exiting via `break` into `finally` rather than abrupt interruption).
  - Corrected the **test methodology** to report only what was actually executed: verified console-signal shutdown via `CTRL_BREAK_EVENT` and verified Job Object shutdown via forced launcher kill, and explicitly documented that synthetic `CTRL_C_EVENT` could not be keystroke-simulated in this non-interactive environment rather than claiming an untested Ctrl+C test passed.
  - Fixed the merged-line edit and verified every subsequent `run.ps1` revision with `[System.Management.Automation.Language.Parser]::ParseFile` (`0` errors) plus pure-ASCII check and live execution tests.

---

## 6. What a reviewer should take from this

- AI accelerated boilerplate, repetitive CRUD/SQL/test code, React forms and verification scripting, but **did make real errors**: schema drift in test fixtures, overly broad SQL trigger predicates, shell quoting mistakes, unverified assumptions about existing alias maps, nested-struct mutation on a temporary PowerShell value-type copy, and false assumptions about synthetic Windows console-control test APIs.
- Those mistakes were caught because changes were **tested by execution** — unit suites run on temp DBs, clean-room installs from scratch, assertions comparing UI text against live API responses, direct-SQL trigger tests, SQLite online backup/restore hash comparisons, and exact `/health` database path checks — **not** assumed to work because the code looked plausible.
- Where behavior is imperfect or surprising (no authentication, BDM selection as context only, audit logs not proving physical presence, Explorer's `Nellai` filter split, no in-app audit UI panel, single-instance SQLite assumption), it is stated explicitly in [README.md](README.md) rather than papered over.
