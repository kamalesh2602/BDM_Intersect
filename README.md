# Outlet Visit Manager (BDM-First Field Visit System)

## Quick Start (One Command)

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

Run the command above **from the repository root** (the folder containing `run.ps1`). It works regardless of what your current terminal directory is, because `run.ps1` resolves every path relative to its own location.

### Prerequisites
- **Windows PowerShell 5.1+** (or PowerShell 7+) on **Windows**. `run.ps1` is a Windows launcher (uses `.venv\Scripts\python.exe` and `taskkill`). On macOS/Linux, use the [manual startup fallback](#manual-startup-fallback) below.
- **Python 3.10 or newer** on `PATH` (`python`, or the `py -3` launcher). Verified on **Python 3.12.0**. If `python` is the Microsoft Store alias, either disable that App Execution Alias or install Python from https://www.python.org/downloads/ with **"Add python.exe to PATH"** checked.
- **Node.js 18+ and npm** on `PATH` (npm ships with Node.js). Verified on **Node v24.21.0, npm 11.19.0**. Install LTS from https://nodejs.org/ if missing.
- **Internet access on the first run** to download pip and npm packages. **No `.env` file, API keys, Docker, or external database server is needed.**

### What `run.ps1` installs and starts
1. Verifies Python (3.10+), Node.js (18+) and npm versions, and checks that **ports `8000` and `5173` are free**. If either port is occupied, it prints the occupying PID(s) and process name(s) and exits with code `1` — **it never kills unrelated processes** and never changes files in that check.
2. Creates a Python virtual environment at `<repo>\.venv` **if missing** and runs `pip install -r backend/requirements.txt` (`fastapi==0.115.6`, `uvicorn==0.34.0`).
3. Runs `npm ci` in `frontend/` **only when frontend dependencies are missing** (`node_modules` or Vite absent).
4. Resolves the database path from `OVM_DB_PATH` if set, otherwise `backend\outlet_visit_manager.db`. **Only if that database file does not exist**, it runs the existing `backend/scripts/import_csv.py` (which calls `init_db` and upserts the four CSVs: `12` BDMs, `820` outlets, `2,142` billing rows, `5,904` historical visits). **If the database already exists, CSV import is skipped and the database is never overwritten, reset, or modified by startup.** App startup itself only runs non-destructive `CREATE ... IF NOT EXISTS`.
5. Starts **FastAPI** (`uvicorn app.main:app`) on `http://127.0.0.1:8000` and **Vite** on `http://127.0.0.1:5173` (`--strictPort`), waits for `/health` and the frontend to respond, and **opens `http://localhost:5173` in your default browser**.
6. Keeps both servers running until you stop the launcher.

### Expected startup time
- **First run (clean checkout, no `.venv`, `node_modules` or database):** measured end-to-end with `run.ps1` on this machine to the `"Application is running!"` banner in **47.11 s** (with pip/npm package download caches already populated on this machine). On a fully uncached machine downloading packages over the internet, allow roughly **2–4 minutes** (Phase 14 measured `pip install` 84.8 s and `npm ci` 21.5 s even with partial caching). Both are well under the **15-minute** target. See Section 6 for details.
- **Subsequent runs (`.venv`, `node_modules` and database present):** measured **9.19 s** on this machine (`pip` checks already-satisfied requirements, `npm ci` and CSV import are skipped, existing database is opened without modification, then servers start and the browser opens).

### How to stop the application
- Click/focus the PowerShell window running `run.ps1` and press **`Ctrl+C`** (or close the launcher's console window).
- `run.ps1` handles console stop signals through its `try/finally` cleanup, stopping both child process trees and printing `Shutdown complete. Ports 8000 and 5173 released.` It also places both child processes in a Windows **Job Object** with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so if the launcher process itself is terminated forcibly or its console window is closed, both servers are still terminated by the OS.
- The launcher never stops processes it did not start. (If you used manual startup instead, press `Ctrl+C` in each server terminal.)

### Manual startup fallback
Use this on non-Windows machines, if you prefer two separate terminal windows, or if `run.ps1` is blocked by local policy:

**First-time setup (PowerShell, from repo root):**
```powershell
python -m venv .venv
# Call the venv Python directly (no Activate.ps1 / execution-policy step required):
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# Import CSVs ONCE for a new database (do not delete or re-import over a DB you want to keep):
.\.venv\Scripts\python.exe backend\scripts\import_csv.py --data-dir .\data --db-path .\backend\outlet_visit_manager.db

Push-Location frontend
npm ci
Pop-Location
```
bash equivalent:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
(cd backend && ../.venv/bin/python scripts/import_csv.py)
(cd frontend && npm ci)
```

**Start both servers (two terminals, or two background processes):**
```powershell
# Terminal 1 — FastAPI on port 8000
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Vite dev server on port 5173 (CORS allows 5173, NOT 5174)
Set-Location frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```
Open `http://localhost:5173` (or `http://127.0.0.1:5173`). Verify API health at `http://localhost:8000/health` and Swagger docs at `http://localhost:8000/docs`. To stop, press **`Ctrl+C`** in each server terminal.

### Existing limitations and assumptions (summary)
- All CSV data is **simulated/anonymized** for this assignment. **No authentication or RBAC** exists: BDM selection is application context, not verified identity, and audit logs record application activity — **not** physical proof that an outlet was visited.
- **GPS, route optimisation, push notifications and offline sync are not implemented** (deliberate omissions).
- **Single-instance SQLite assumption:** run **one** backend instance against the DB file. Do not run two launchers/backends against the same SQLite file concurrently.
- `run.ps1` uses fixed ports **8000** (backend) and **5173** (frontend) to match the backend's CORS allowlist (`5173` and `4173`). If you already have this app (or another program) running on `8000` or `5173` — for example a previously started dev server — stop it first or use its already-open browser tab.
- First run requires internet access for `pip`/`npm`; `run.ps1` runs Vite in **dev mode** (`npm run dev` equivalent via Vite's binary), so it does not require a prior `npm run build`.
- Other known limitations (Explorer `Nellai`/`Tirunelveli` filter split, no in-app audit panel, `npm run lint` pre-existing findings, etc.) are listed in full in [Sections 10 and 11](#11-known-limitations).

---


A full-stack web application for Business Development Managers (BDMs) distributing Apple iPhones across Tamil Nadu retail outlets, with a secondary visibility view for management.

- **Primary user:** BDM in the field — find assigned outlets that need attention, review billing and past visit context before talking to the retailer, record a structured visit with minimal typing, and resume unfinished visits.
- **Secondary user:** Management — monitor field-visit coverage, BDM-wise completion, outlets needing attention, and billing trends without confusing imported logs with new app-recorded visits.

> **Data provenance & identity notice (read first)**
> - All data in `data/` (`bdms.csv`, `outlets.csv`, `billing-monthly.csv`, `visit-log.csv`) is **simulated / anonymized data supplied for this assignment**. Names, phone numbers, codes and figures are dataset fixtures, not live production business records.
> - **No authentication and no role-based access control (RBAC)** are implemented. Anyone who can reach the server can use every screen and endpoint.
> - Selecting a BDM in the top bar sets **application context only — it is not a verified identity** and does not prove who submitted a visit.
> - Audit logs (`visit_audit_log`) record **application activity and BDM context, not physical proof that an outlet was visited**. Field visits are explicitly labelled *"BDM-submitted visit record. This is not independently verified."*

---

## 1. Business Problem and What This Application Does

A distributor manages ~800 retail outlets (820 rows in the supplied master) through 12 BDMs across Tamil Nadu. Historically, BDMs submitted manual visit logs that management could not confidently interpret. Inspection of the supplied `visit-log.csv` confirms why (see [DATA_ANALYSIS.md](DATA_ANALYSIS.md)):

- 811 / 5,904 imported visit rows (13.7%) have **no duration**, and recorded durations are coarse 5-minute buckets.
- 2,262 / 5,904 rows (38.3%) have **no remarks**, and non-blank remarks use only **8 distinct short phrases** (e.g. `owner not available`, `shop closed`, `discussed scheme`).
- 534 rows lack a purpose and 14 rows lack a check-in time.
- Billing status alone is misleading: 328 outlets have **no billing rows** yet many carry `Active` status.

**What this application does:**

1. Separates **imported historical CSV logs** (`visits`, 5,904 rows, May–Jul 2026) from **newly recorded app visits** (`field_visits`, recorded through the UI/API from deployment onward) everywhere they are shown.
2. Assigns every outlet to a responsible BDM via a **validated territory ↔ town mapping** (820/820 mapped, 0 unmapped), while documenting where town aliases differ.
3. Computes transparent, dataset-anchored **outlet prioritisation** (`declining`, `inactive`, `never_billed`, `active`) from 6 months of billing (`2026-02` to `2026-07`), without treating missing months as zero sales.
4. Gives the BDM a **single guided visit workflow**: check-in timestamp from the server, a maximum-5-item checklist tailored to outlet type, main issue, agreed action, payment collected, next-order interest and follow-up date — with **partial progress saves** and **resume** from dashboard or outlet profile.
5. Protects record integrity after submission: completed visits become **immutable** (enforced both in FastAPI and in SQLite triggers), audit events are **append-only**, and concurrent duplicate starts for the same BDM + outlet are blocked atomically.

---

## 2. Target Users and How Each Uses the App

### Primary: BDM (field user)
- Opens **BDM Dashboard** (selecting their BDM code in the top bar, e.g. `BDM006 — Jegan R (Thanjavur)`).
- Sees assigned outlet count, today's completed visits, in-progress visits (including carried-over visits from earlier days), remaining assigned outlets, and outlets needing attention.
- Opens an outlet from **Outlet Explorer** (optionally restricted with **Assigned to selected BDM**) to review owner contact, credit terms (shown verbatim), billing trend and past visits before starting a conversation.
- Records and saves visit progress during or right after the discussion; returns later via **Continue visit** to complete it.

### Secondary: Management
- Opens **Management Overview** (the default landing view) for cross-territory visibility:
  - Six headline cards: Total BDMs, Total assigned outlets, Completed visits today, In-progress visits, Remaining assigned outlets, Outlets requiring attention.
  - 12-row BDM performance table (clicking any row opens that BDM's **BDM Dashboard**).
  - Consolidated outlets requiring attention grouped by existing billing priority and responsible BDM.

There is **no login screen** and **no role separation**; switching between Management Overview and a BDM workspace is just top-bar navigation.

---

## 3. Features and Workflows

### 3.1 Top-bar context and navigation
Three views: **Management Overview**, **BDM Dashboard**, **Outlet Explorer**, plus a global `#global-bdm` selector (`All BDMs` / 12 `BDMxxx — Name (Territory)` options). The selected BDM is application context shared across BDM Dashboard, Outlet Explorer's "Assigned to selected BDM" checkbox, and the visit start form (whose BDM dropdown defaults to the selected BDM and can be changed).

### 3.2 Outlet Explorer and filters
- **Search** by outlet name or code (`q`, case-insensitive, 300 ms debounce in UI). Example: `OA0415` returns 1 outlet (`Jeyam Electronics`); `jeyam electronics` matches by name.
- **Filters:** Town (13 grouped town options + All towns), Outlet type (`General Trade` 444, `Mobile Specialist` 222, `Premium Reseller` 111, `Multi-Yard` 43), Status (`Active` 421, `Dormant`, `Hold`, `Inactive`, `Not recorded (blank)` 77 — raw casing collapsed for filtering), Priority (`Declining (94)`, `Inactive (200)`, `Never billed (328)`, `Active (198)`).
- **Assigned to selected BDM** checkbox (filters by validated territory mapping; requires a BDM selected in the top bar).
- **Clear** resets filters; pagination is 25 rows per page in the UI (`Previous` / `Next`). API supports `limit` (1–200, default 50) and `offset`.
- Filter metadata strip shows priority category counts and definitions. Clicking a row opens the **Outlet Profile**.

### 3.3 Outlet Profile (pre-visit briefing)
For an outlet (for example `OA0415`):
- **Outlet details:** outlet code, name (falls back to code/raw handling when blank), type, canonical town (`town_canonical`, e.g. `Thanjavur` for raw `Tanjore`), owner name, phone (raw preserved), **Credit days (original value)** via `displayCreditDays` (`COD` → `COD`, `0` → `0`, blank → `Not recorded`), status, coordinates (`Not recorded` when missing — 108 outlets lack coordinates). Summary line shows imported counts, e.g. `10 visit(s) • 6 billing record(s)`.
- **Billing priority:** category badge and human-readable reason, plus units/value % change and baseline vs comparison months when computed.
- **Record field visit:** opens the visit workflow panel (see 3.4).
- **Monthly billing history:** month-by-month units, value, and month-over-month change for the 6 billing months (`2026-02`..`2026-07` for `OA0415`).
- **Newly recorded field visits:** app-created visits only (`field_visits`), with separate status badges (`In progress` / `Completed`), `Continue` button for in-progress rows, outcomes (main issue, agreed action, payment, next order, follow-up), and checklist responses rendered as `[Done]`, `[Not done]`, `[N/A]`.
- **Historical visits:** imported CSV rows from `visit-log.csv` (read-only, never modified by the app), showing normalized date (with original date retained in DB), check-in, duration, purpose and remarks — including messy real rows such as `V00617` (`27/07/2026`, purpose `Order`, remarks `shop closed`) and `V02941` (missing duration, remarks `will order next week`).

### 3.4 Visit workflow (core MVP)
1. **Start visit:** `Start visit` → `Start visit (record check-in)`. Server records `check_in_at` in **UTC ISO-8601** (`POST /field-visits`). Client-supplied `check_in_at` or `check_out_at` in save/complete payloads is rejected (`400`). Duplicate active start for the same BDM + outlet returns `409` with `detail.active_visit_id`; the UI catches this and **automatically loads the existing in-progress visit** with the message *"An in-progress visit already exists for this BDM and outlet ... Loaded it so you can continue."*
2. **Outlet-specific checklist (maximum 5 items):** each item has a response dropdown (`completed`, `not_completed`, `not_applicable`) and an optional short note.
   - The UI pre-selects `'not_applicable'` in dropdowns for not-yet-saved items (`App.jsx` `makeVisitForm`) and submits all 5 template items on Save/Complete.
   - The backend stores only submitted checklist items and treats `not_applicable` as an answered item. Via the **API**, a partial checklist save is allowed (omitted items stay untouched), but **completion requires every template item to have a saved or submitted response** after merging.
   - Items vary by `outlet_type` (exact templates):

   | Outlet type | Item keys (`item_key`) |
   |---|---|
   | General Trade | `owner_available`, `stock_review`, `sales_discussion`, `payment_followup`, `next_action` |
   | Multi-Yard | `owner_available`, `stock_review`, `sales_discussion`, `payment_followup`, `next_action` (wording refers to account status / product lines) |
   | Mobile Specialist | `owner_available`, `stock_review`, `sales_discussion`, `scheme_discussion` (replaces `payment_followup`), `next_action` |
   | Premium Reseller | `owner_available`, `display_review`, `stock_review`, `sales_discussion`, `next_action` |

3. **Record discussion outcomes (optional while in progress):**
   - `main_issue` (Main issue / concern discussed), `agreed_action` (Agreed action / support required), `remarks` (Additional remarks)
   - `payment_collected` (number ≥ 0, rupees), `next_order_units` (integer ≥ 0), `next_order_value` (number ≥ 0)
   - `follow_up_date` (`YYYY-MM-DD`, must be ≥ the **UTC calendar date** of `check_in_at`)
   - Text fields max length **1000 characters**.
4. **Save progress (`PUT /field-visits/{id}`):** partial saves are supported — omitted scalar fields keep their saved values, and only submitted checklist items are upserted. Success message: `Visit progress saved.`
5. **Resume an in-progress visit:** from BDM Dashboard → *Today's activity* `Continue visit` or Quick actions `Continue visit (<code>)`, from Outlet Profile → `Newly recorded field visits` `Continue`, or automatically after a duplicate-start `409`. Survives full page reload (persisted in SQLite).
6. **Owner unavailable / shop closed:** the BDM is not forced to pretend a discussion happened — checklist items can be set to `not_applicable` (or `not_completed`) and notes/remarks can state *owner not available / shop closed*. To **complete** the record, the API requires non-empty `main_issue` and `agreed_action` (for an owner-unavailable visit, record factual context such as `main_issue`: `"Owner unavailable; shop closed at visit time (no business discussion held)"` and `agreed_action`: `"Revisit next week on weekday morning; confirm owner availability by phone"`). No other field is mandatory for completion.
7. **Complete visit (`POST /field-visits/{id}/complete`):**
   - Browser shows confirmation dialog `Complete this visit? After completion it cannot be edited.` (cancelling keeps the visit `in_progress` and sends no request).
   - Server re-validates the **merged** state (previously saved values + new payload): non-empty `main_issue` and `agreed_action`, non-negative payment/order amounts, valid non-negative integer units, `follow_up_date` ≥ UTC check-in date, and all 5 template checklist items answered. Failures return **HTTP 400** with `detail.message` and a `detail.errors` list (rendered in the UI) and **write no partial state and no audit rows**.
   - Server sets `check_out_at` (UTC) and computes integer `duration_minutes` (floored, non-negative). Success message: `Visit completed. Duration: X minute(s).`
   - **Locking:** status becomes `completed`; UI shows `This visit is completed and locked.`, disables all form controls, Save and Complete buttons, and removes `Continue`. Any subsequent update, re-completion, or status reopen via API returns **409** and writes a `transition_rejected` audit row; SQLite triggers also block direct SQL updates/deletes on completed rows.

### 3.5 Dashboards and metrics (exact definitions)
- **Timezone rule:** "Today" on BDM Dashboard and Management Overview is the **`Asia/Kolkata` (IST, fixed `UTC+05:30`) calendar date**. The day window is the half-open interval `[start_utc, next_day_start_utc)` in UTC. Example: `2026-12-27T18:30:00Z` is `2026-12-28 00:00:00` IST and counts as `2026-12-28`, whereas `2026-12-27T18:29:59Z` counts as `2026-12-27`. (Unit-tested in `test_dashboard_date_boundaries.py`.)
- **Completed today:** `field_visits` with `status = 'completed'` and `check_in_at` within today's IST bounds. (Counted by check-in day, not check-out day.)
- **In-progress visits:** all `field_visits` with `status = 'in_progress'` for that BDM regardless of start date (`in_progress_started_today` is the subset started in today's IST window).
- **Remaining assigned outlets:** `assigned_outlet_count` minus **distinct assigned outlets** completed today by the assigned BDM. Completed visits recorded for an outlet *outside* that BDM's mapped territory are tracked separately (`completed_outside_assignment`) and do not reduce another BDM's `remaining` count.
- **Attention outlets:** `Declining + Inactive + Never billed` among the relevant assigned scope (622 company-wide on supplied data; `Active` = 198).

### 3.6 Outlet prioritisation rules (dataset-anchored)
Computed read-only by `backend/app/prioritisation.py` from `monthly_billing`:

- **Recent window:** the last **2 distinct months present in the dataset** (`RECENT_MONTH_COUNT = 2`), which for the supplied CSV is **`2026-06` and `2026-07`**. It is **anchored to dataset months, not the wall-clock date** — running the app in December 2026 does not make outlets inactive just because Aug–Dec billing is not in the CSV.
- **Positive month:** a recorded month with `units > 0` or `value > 0`.
- **Missing months ≠ zero:** months with no row for an outlet are excluded from averages and never imputed as zero. Explicit `0/0` billing rows are not positive activity.

| Priority (precedence order) | Exact rule | Count on supplied CSV |
|---|---|---|
| **Never billed** (`never_billed`) | Zero rows in `monthly_billing` for the outlet (distinguished from explicit zero-value rows). | 328 |
| **Inactive** (`inactive`) | Has billing rows, but no positive billing in the recent 2 months (`2026-06`, `2026-07`), including records that are all explicit zeros. | 200 |
| **Declining** (`declining`) | Has positive billing in recent months AND has ≥ **4** positive months (`MIN_POSITIVE_MONTHS_FOR_TREND = 4`); average units or average value of the **last 2 positive months** is **≥ 30% below** (`<= -30.0%`, `DECLINE_THRESHOLD_PCT = 30.0`) the **first 2 positive months** (non-overlapping baseline vs comparison windows). Units and value % changes are computed and displayed separately. | 94 |
| **Active** (`active`) | Positive billing in recent months and not declining. Includes outlets with `< 4` positive months, labelled with `trend_status: "insufficient_data"` and an explicit "trend not assessed" reason instead of a guessed trend. | 198 |

Each category carries a plain-language `reason` shown on the outlet profile (e.g. for `OA0415`: units `-30.8%` vs baseline, value `-6.9%`, triggering Declining via the units driver).

### 3.7 Imported history vs new field visits vs audit trail
- `visits` (5,904 rows, `V00001`-style IDs) = **imported CSV history**. Never updated or deleted by visit APIs or CSV re-import (upsert by original `visit_id`).
- `field_visits` (auto-increment integer `id`) = **newly recorded app visits**. Links to `bdm_code` and `outlet_code` via foreign keys; BDM and outlet attribution cannot be changed after creation.
- `field_visit_checklist` = checklist items for `field_visits` (`UNIQUE(field_visit_id, item_key)`).
- `visit_audit_log` = **append-only** event log per field visit (`visit_started`, `details_updated`, `checklist_updated`, `visit_completed`, `transition_rejected`) recording timestamps, field-level old/new values, BDM context and event reasons. `PUT`/`DELETE` on `/field-visits/{id}/audit` return **405**, and SQLite triggers block SQL `UPDATE`/`DELETE` on the table.
- **Audit viewing:** there is **no dedicated audit-log screen inside the React UI**. View audit events via `GET /field-visits/{id}/audit` (open directly in a browser tab or through Swagger UI at `http://localhost:8000/docs`). The JSON response includes `source: "field_visits (application-recorded)"` and `note`: *"Events record BDM context and application activity, not verified operator identity (no authentication). Separate from imported historical visits."*
- **SQLite trigger enforcement (11 triggers):** even a direct SQL client connected to the database cannot:
  - update or delete a `completed` field visit (`trg_field_visits_completed_immutable_update` / `_delete`);
  - transition status to anything other than `in_progress → completed` (`trg_field_visits_valid_status_transition`);
  - change `bdm_code`, `outlet_code`, or change `check_in_at` once a visit is no longer `in_progress` (`trg_field_visits_attribution_immutable`);
  - set `check_out_at < check_in_at` on insert or update (`trg_field_visits_checkout_sequence_insert` / `_update`);
  - insert or update checklist rows on a non-`in_progress` visit, move checklist rows to another visit, or delete checklist rows of a completed visit (`trg_checklist_active_visit_insert` / `_update`, `trg_checklist_completed_no_delete`);
  - update or delete `visit_audit_log` rows (`trg_visit_audit_log_no_update` / `_delete`).
  - A partial unique index `idx_field_visits_one_active_per_bdm_outlet` on `(bdm_code, outlet_code) WHERE status = 'in_progress'` prevents two simultaneous active visits for the same BDM and outlet even under concurrent requests (verified with an 8-way concurrent start test: one `201`, seven `409`).

---

## 4. Architecture and Technology Stack

### What is actually used (exact stack)
| Layer | Technology (verified versions in repo) |
|---|---|
| Frontend | React `^18.3.1`, plain JSX in a single-page view (`frontend/src/App.jsx`) |
| Build tool | Vite `^5.4.10` (`@vitejs/plugin-react` `^4.3.3`); `package-lock.json` lockfileVersion 3 |
| Styling | Tailwind CSS `^3.4.19` + PostCSS + Autoprefixer (utility classes in JSX; no component library) |
| Backend | Python 3 (verified on Python **3.12**), FastAPI `==0.115.6`, Uvicorn `==0.34.0` |
| Database | SQLite via Python standard library `sqlite3` (WAL mode, `foreign_keys=ON`, `busy_timeout=15000`) |
| CSV processing | Python standard library `csv` (`backend/scripts/import_csv.py`, `app/utils.py` parsing) |
| Testing | Python standard library `unittest` (31 tests); browser-based end-to-end checks and HTTP API checks |

**Deliberately not used / not present in this repo:** Pandas, SQLAlchemy/ORM, Alembic migrations, Leaflet or any map library, Docker/Docker Compose files, Redux or React Router (view state is managed in `App.jsx`), and authentication libraries. Setup is therefore a plain local Python + Node process startup — no containers required.

### Request flow
```
Browser (React 18 + Tailwind)
  App.jsx  ──>  api.js (fetch to VITE_API_BASE, default http://localhost:8000)
                    │  JSON over HTTP (CORS restricted to localhost/127.0.0.1 ports 5173 & 4173)
                    ▼
FastAPI (app/main.py — HTTP routes, validation error mapping, CORS)
   ├── dashboard_service.py  (territory mapping, IST day bounds, BDM & management metrics)
   ├── prioritisation.py     (read-only billing categorisation)
   ├── visit_service.py      (checklist templates, field validation, lifecycle rules)
   └── visit_integrity.py    (merge semantics, transition rules, audit event writer)
                    │  sqlite3 (parameterised SQL, BEGIN IMMEDIATE for writes)
                    ▼
SQLite database (default backend/outlet_visit_manager.db, or OVM_DB_PATH)
   Imported tables: bdms, outlets, monthly_billing, visits, import_runs
   App tables:      field_visits, field_visit_checklist, visit_audit_log (protected by triggers)
```
Business rules live in the service modules (`dashboard_service.py`, `prioritisation.py`, `visit_service.py`, `visit_integrity.py`); `main.py` keeps route handlers thin and translates domain errors into HTTP `400` / `404` / `409` responses.

### Why SQLite
For an 8-hour prototype serving 12 BDMs with deterministic CSV import, SQLite is zero-install, transactional, supports atomic `BEGIN IMMEDIATE` write serialization, partial unique indexes and enforcing triggers. It is explicitly chosen for a **single-instance deployment** (one backend process owning the DB file), not multi-node horizontal scaling.

---

## 5. Project Structure

```text
BDM_Intersect/
├── Agents.md                         # Original project brief and scope rules (tracked as Agents.md in repo)
├── README.md                         # This file — setup, workflows, rules, backup/restore, assumptions
├── AI-USAGE.md                       # Honest disclosure of AI tools, tasks, verification and mistakes
├── DEMO_SCRIPT.md                    # Timed ~5-minute demo script using actual CSV rows (OA0415 / BDM006)
├── DATA_ANALYSIS.md                  # Phase 1 inspection of the 4 CSVs (quality issues, aliases, relationships)
├── run.ps1                           # One-command Windows launcher (setup, DB-if-missing import, FastAPI 8000 + Vite 5173)
├── .gitignore                        # Excludes env files, venvs, node_modules, dist, DBs/WAL, logs, backups
├── backups/                          # (gitignored, created on demand) verified SQLite backup files
├── data/                             # Supplied CSVs — treated as read-only source of truth, never modified
│   ├── bdms.csv                      # 12 BDMs
│   ├── outlets.csv                   # 820 retail outlets
│   ├── billing-monthly.csv           # 2,142 monthly billing rows (2026-02 .. 2026-07)
│   └── visit-log.csv                 # 5,904 historical visit rows (2026-05-01 .. 2026-07-31)
├── backend/
│   ├── README.md                     # Backend-specific API, schema and test reference
│   ├── requirements.txt              # fastapi==0.115.6, uvicorn==0.34.0
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                   # FastAPI app, CORS, 16 REST endpoints, Explorer filter alias map
│   │   ├── db.py                     # OVM_DB_PATH resolution, connect(), SCHEMA_SQL, 11 triggers, init_db()
│   │   ├── utils.py                  # CSV field parsing (dates, credit days, phones, towns, status)
│   │   ├── prioritisation.py         # Outlet prioritisation rules (read-only, dataset-anchored)
│   │   ├── dashboard_service.py      # Territory assignment, IST day bounds, BDM & Management dashboards
│   │   ├── visit_service.py          # Checklist templates, validation, field-visit domain rules
│   │   └── visit_integrity.py        # Save/complete merge logic, transition guards, audit trail logic
│   ├── scripts/
│   │   └── import_csv.py             # Repeatable CSV import CLI (upserts; writes import_summary.json)
│   ├── tests/                        # unittest suite (runs against temporary DBs, never live DB)
│   │   ├── test_dashboard_date_boundaries.py  # 4 tests (IST midnight boundaries)
│   │   ├── test_management_dashboard.py       # 7 tests (dashboard/management metrics)
│   │   ├── test_town_aliases.py               # 5 tests (territory-town alias mapping)
│   │   └── test_visit_integrity.py            # 15 tests (lifecycle, immutability, audit, concurrency)
│   └── outlet_visit_manager.db       # (gitignored) default SQLite database created on import/startup
└── frontend/
    ├── README.md                     # Frontend-specific run/build and VITE_API_BASE reference
    ├── .gitignore                    # Ignores node_modules, dist, *.local, logs
    ├── package.json / package-lock.json
    ├── index.html / vite.config.js / tailwind.config.js / postcss.config.js / eslint.config.js
    ├── public/vite.svg
    └── src/
        ├── main.jsx                  # React entry point
        ├── App.jsx                   # Management Overview, BDM Dashboard, Outlet Explorer, Profile, Visit UI
        ├── api.js                    # Thin fetch wrapper reading VITE_API_BASE
        ├── utils.js                  # Display helpers (credit days verbatim, dates, durations, currency)
        └── index.css                 # Tailwind directives and base styles
```

---

## 6. Prerequisites and Clean Setup

### Prerequisites
- **Python 3.10+** (developed and verified on **Python 3.12**; `db.py` uses `Path | None` union syntax, requiring Python 3.10+). On Windows: `python` or full path such as `C:\Users\ELCOT\AppData\Local\Programs\Python\Python312\python.exe`.
- **Node.js 18+ and npm 9+** (verified on **Node v24.21.0, npm 11.19.0**; Vite 5 requires Node 18+).
- No `.env` file is required. No Docker, PostgreSQL, Redis or external API keys are needed. No internet access is needed after Python/npm packages are installed (no external map tiles or font CDNs are loaded at runtime).

### Clean setup (< 15 minutes; verified in an isolated clean copy)

The commands below were executed from a fresh copy containing only source files and CSVs (no `.venv`, `node_modules`, `dist` or `.db`), in an isolated temporary directory. Measured times on this machine:
- **One-command `run.ps1` (Phase 15 final script, fresh clean copy, launched from a non-repo working directory as well as repo root):** **47.11 s** cold to `"Application is running!"` (warm pip/npm download caches) and **9.19 s** warm restart on an existing DB (skips `npm ci` and CSV import; all 8 tables byte-identical before/after startup). Full details in [Quick Start](#quick-start-one-command).
- Fresh venv + `pip install -r requirements.txt` (Phase 14 manual steps): **84.8 s**
- `npm ci`: **21.5 s** (exit 0)
- CSV import (run twice to confirm idempotency): a few seconds per run
- Frontend production build: **~2.05 s**

#### PowerShell (Windows — exact commands verified)

From the repository root (`C:\...\BDM_Intersect`):

**1. Python virtual environment and backend dependencies**
```powershell
python -m venv .venv
# Option A: activate (if PowerShell execution policy allows scripts)
& .\.venv\Scripts\Activate.ps1
# Option B (no activation needed, bypasses execution-policy issues): call the venv python directly
# Use .\.venv\Scripts\python.exe in place of `python` in steps 2–4 if you did not activate.
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```
*(Tip: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` also works for a single terminal session if `Activate.ps1` is blocked.)*

**2. Initialize the database and import CSV data (repeatable)**
Run from `backend/` so defaults resolve identically to the README:
```powershell
Set-Location backend
python scripts\import_csv.py
Set-Location ..
```
This creates `backend\outlet_visit_manager.db` (if missing), creates all tables and triggers non-destructively, upserts the 4 CSVs, appends one `import_runs` audit row per run, and writes a summary to `backend\import_summary.json` (gitignored). Expected imported counts:
`bdms = 12`, `outlets = 820`, `monthly_billing = 2142`, `visits = 5904` (plus 0 `import_runs` before first import, +1 per import run; 0 `field_visits` on a brand-new DB).

**3. Frontend dependencies**
```powershell
Set-Location frontend
npm ci
Set-Location ..
```

#### bash / macOS / Linux equivalents
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

(cd backend && python scripts/import_csv.py)

(cd frontend && npm ci)
```

### Running automated tests before starting servers
From `backend/` with the virtualenv active (tests create isolated temp databases and never touch `backend/outlet_visit_manager.db`):
```powershell
Set-Location backend
python -m unittest discover -s tests
Set-Location ..
```
Expected output ends with: `Ran 31 tests` ... `OK`.

---

## 7. Environment Variables and Configuration

Only **two environment variables** are read anywhere in application code (verified by searching `os.getenv` / `os.environ` / `import.meta.env`):

| Variable | Used by | Default | Purpose & important behavior |
|---|---|---|---|
| `OVM_DB_PATH` | Backend (`backend/app/db.py`) | `<repo>/backend/outlet_visit_manager.db` (absolute path derived from `db.py` location, independent of current working directory) | SQLite file location. Parent directories are created automatically. Read at call time, so set it **before starting Uvicorn**. |
| `VITE_API_BASE` | Frontend (`frontend/src/api.js`) | `http://localhost:8000` | Base URL of the FastAPI server. Read from `import.meta.env`. For `npm run dev` it is picked up from the dev-server process environment; for `npm run build` / `npm run preview` it is **baked into the bundle at build time**, so you must set it **before** running `npm run build` if your API is not on `http://localhost:8000`. |

**Startup and auto-initialization behavior (important):**
- FastAPI's `get_conn()` calls `init_db(conn)` on connection — `init_db` uses only `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS` and `CREATE TRIGGER IF NOT EXISTS`, so it is **safe and non-destructive on every startup**.
- **However, `init_db` creates empty tables only — it does not import CSVs.** If you start the API on a fresh `OVM_DB_PATH` without running `scripts/import_csv.py`, `/health` returns `"status": "ok"` with `table_counts` of `0` and the UI will show 0 outlets and 0 BDMs. Always run the CSV import script for a usable dataset.
- `VITE_API_BASE` pointing to an unreachable host produces an explicit UI error banner: *"Cannot reach the backend server. Check that the API is running and try again."*

**CORS configuration (hardcoded in `backend/app/main.py`):**
Allowed origins are exactly:
- `http://localhost:5173`
- `http://127.0.0.1:5173`
- `http://localhost:4173`
- `http://127.0.0.1:4173`

with `allow_methods=["*"]`, `allow_headers=["*"]`, `allow_credentials=True`.
Consequence: **use port `5173` for `npm run dev` and port `4173` for `npm run preview`**. Vite auto-increments ports when a port is busy (e.g. to `5174`), and `5174` is **not** CORS-allowed — browser API calls from `5174` would be blocked by CORS. Use `--strictPort` or free port 5173/4173 if that happens.

---

## 8. Running the Backend and Frontend

### Option A — Development mode (two terminals)

**Terminal 1 — FastAPI backend on port 8000:**
```powershell
Set-Location backend
# Activate venv first (or use ..\.venv\Scripts\python.exe -m uvicorn ...)
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Verify:
```powershell
Invoke-RestMethod http://localhost:8000/health
# Expected: status = ok, database = C:\...\backend\outlet_visit_manager.db,
#           table_counts = @{ bdms = 12; outlets = 820; monthly_billing = 2142; visits = 5904 }
```
Interactive Swagger docs: `http://localhost:8000/docs` (also `/redoc`).

**Terminal 2 — React dev server on port 5173:**
```powershell
Set-Location frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```
Open **`http://127.0.0.1:5173`** (or `http://localhost:5173`) in a browser.

### Option B — Production build preview (verified during Phase 14 clean-environment check)

Build first, passing `VITE_API_BASE` explicitly when the API is not on the default `http://localhost:8000`:
```powershell
Set-Location frontend
# PowerShell:
$env:VITE_API_BASE = 'http://localhost:8000'
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```
```bash
# bash equivalent:
VITE_API_BASE=http://localhost:8000 npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```
Open **`http://127.0.0.1:4173`**. (Clear `$env:VITE_API_BASE` or unset it in later shells if you want the default.)

### REST API summary (16 endpoints; full schemas at `/docs`)

| Method & path | Purpose |
|---|---|
| `GET /health` | Service status, absolute `database` path in use, imported `table_counts` |
| `GET /bdms` | All 12 BDMs (`{count, items}`) |
| `GET /outlets` | Paginated outlet list with prioritisation; query params `q`, `town`, `outlet_type`, `status` (`__BLANK__` for blank), `priority` (`active`/`declining`/`inactive`/`never_billed`), `assigned_bdm` (BDM code), `limit` (1–200), `offset` |
| `GET /outlets/{outlet_code}` | Outlet master details + `prioritisation` block; `404` if unknown |
| `GET /outlets/{outlet_code}/billing` | Monthly billing rows ordered by month |
| `GET /outlets/{outlet_code}/visits` | Imported historical `visits` rows (CSV history only) |
| `GET /outlets-meta/filters` | Town/type/status filter options, labels, raw variants and counts |
| `GET /outlets-meta/prioritisation` | Prioritisation metadata (months, rules, category counts) |
| `GET /dashboard?bdm_code=BDM006` | BDM dashboard payload (`400` if `bdm_code` missing, `404` if unknown BDM) |
| `GET /management/overview` | Company-wide summary cards + 12-row BDM performance + attention summary |
| `POST /field-visits` | Start visit. Body: `{"outlet_code": "OA0415", "bdm_code": "BDM006"}` → `201` or `409` if active visit exists |
| `GET /field-visits/{visit_id}` | Field visit details + saved `checklist` + `checklist_template` + `is_completed` |
| `PUT /field-visits/{visit_id}` | Save progress (partial allowed while `in_progress`); `409` if completed |
| `POST /field-visits/{visit_id}/complete` | Validate merged data + checklist, set checkout/duration; `400` validation / `409` already completed |
| `GET /field-visits/{visit_id}/audit` | Append-only audit events + `source` and identity disclaimer `note` |
| `GET /outlets/{outlet_code}/field-visits` | Newly recorded app visits for an outlet (separate from `/visits`) |

Example API lifecycle with `curl` (replace `<id>` with the `id` returned by POST):
```bash
curl -X POST http://localhost:8000/field-visits -H "Content-Type: application/json" -d '{"outlet_code":"OA0415","bdm_code":"BDM006"}'
curl -X PUT http://localhost:8000/field-visits/<id> -H "Content-Type: application/json" -d '{"main_issue":"Units down 30.8% vs baseline","payment_collected":0,"follow_up_date":"2026-12-30","checklist":[{"item_key":"owner_available","response":"completed","note":"Met Vijay R"}]}'
curl -X POST http://localhost:8000/field-visits/<id>/complete -H "Content-Type: application/json" -d '{"agreed_action":"Weekly stock review and reorder plan","checklist":[{"item_key":"stock_review","response":"completed"},{"item_key":"sales_discussion","response":"completed"},{"item_key":"payment_followup","response":"not_applicable"},{"item_key":"next_action","response":"completed"}]}'
curl http://localhost:8000/field-visits/<id>/audit
```

---

## 9. Database Initialization, Sample Data, and Backup / Restore

### Schema overview (8 tables)
| Table | Rows after CSV import | Contents |
|---|---:|---|
| `bdms` | 12 | Imported BDM master (`bdm_code` PK, territory, phone raw/normalized, joined dates) |
| `outlets` | 820 | Imported outlet master (`outlet_code` PK, raw + normalized town/status/phone/credit, raw coordinates) |
| `monthly_billing` | 2,142 | Monthly billing (`UNIQUE(outlet_code, month)`), raw month/units/value + parsed values |
| `visits` | 5,904 | Imported historical visits (`visit_id` PK, raw + ISO dates, durations, purpose, remarks, source row number) |
| `import_runs` | +1 per import run | Audit of each CSV import execution (`ran_at`, `db_path`, `summary_json`) |
| `field_visits` | 0 (until app visits created) | App-recorded visits (`id` integer PK, FK to `bdms` and `outlets`, UTC `check_in_at`/`check_out_at`, `status` `in_progress`/`completed`, discussion/payment/order fields) |
| `field_visit_checklist` | 0 (rows added on save/complete) | Checklist responses per field visit (`item_key`, `response`, `note`, `sort_order`, `UNIQUE(field_visit_id, item_key)`) |
| `visit_audit_log` | 0 (appended on app visit events) | Append-only audit log (`field_visit_id`, `event_type`, `field_changed`, `old_value`, `new_value`, `actor_bdm_code`, `event_at`, `details`) |

(`field_visits`, `field_visit_checklist` and `visit_audit_log` are brand-new tables added alongside — never merged into or overwriting — the imported `visits` table.)

### Import script guarantees
- **CSV files are never modified.** All four files are read with `utf-8-sig` (handles BOM) and `csv.DictReader`.
- **Repeatable upserts:** uses `INSERT ... ON CONFLICT (...) DO UPDATE` on `bdms` (`bdm_code`), `outlets` (`outlet_code`), `monthly_billing` (`outlet_code, month`), and `visits` (`visit_id`).
- **App data is never touched by import or `init_db`:** verified by running `import_csv.py` against a backup copy of a live database containing 7 `field_visits`, 35 `field_visit_checklist` rows and 39 `visit_audit_log` rows — all three tables' row counts **and full row-content SHA-256 hashes were byte-identical afterwards**, while `import_runs` increased by exactly 1 and `visits` stayed 5,904 with an identical hash.
- **IDs and foreign keys:** all 5,904 imported visits reference valid `outlet_code` and `bdm_code` values (verified 0 orphan references). New `field_visits` IDs are SQLite auto-increment integers and validated against real `bdm_code`/`outlet_code` pairs (`400` on unknown BDM or outlet).

### Data cleaning without destroying originals
Original raw values are preserved in `*_raw` columns alongside normalized columns, so nothing suspicious is silently discarded:
- **Dates:** `DD/MM/YYYY` (`4,155` visit rows; `423` onboarded dates), `YYYY-MM-DD` (`1,749` visit rows; `215` onboarded dates) and `DD-Mon-YY` (`182` onboarded dates, e.g. `22-Jul-21`) are parsed to ISO `YYYY-MM-DD` in normalized columns while `*_raw` keeps the original text. Unparseable values fall back to raw display in the UI (`formatDate(iso, raw)`).
- **Credit days:** kept verbatim for display (`displayCreditDays`): `COD` displays `COD`, `0` displays `0`, `30 days` displays `30 days`, blank displays `Not recorded`. Numeric parsing for `credit_days_numeric` (`"30 days"` → `30`, numeric strings → integer, `COD` → `None`) never equates `COD`, `0` and blank.
- **Status:** raw casing preserved (`status_raw`); `status_normalized` lowercases for filtering (`Active`/`ACTIVE`/`active` all filter under `Active` = 421).
- **Phones:** `phone_raw` preserved, `phone_normalized` stored where derivable; odd values like `0` or `62215-26210` are kept, not invented.
- **Missing values:** 9 blank outlet names, 108 blank credit-days and 108 paired blank lat/long rows, 77 blank statuses, 811 missing visit durations, 14 missing check-ins, 534 missing purposes, 2,262 blank remarks are all stored as `NULL` and shown with `—` or `Not recorded`, never fabricated. Blank outlet names display with code fallback so the row is never dropped.
- **Suspected duplicate entities:** 18 rows sharing normalized `name+town+owner` and 13 sharing `owner+phone` are **retained as separate outlets** because branch vs duplicate cannot be decided from CSV data alone (documented in `DATA_ANALYSIS.md`).

### Backup procedure (safe while backend is running)

Do **not** copy `outlet_visit_manager.db` alone with File Explorer / `Copy-Item` while the app is writing: the database runs in **WAL mode**, so recent committed transactions may live in `outlet_visit_manager.db-wal` and `-shm` sidecar files rather than the main `.db` file.

Use SQLite's online backup API, which produces a consistent single-file snapshot and works concurrently with a running server. Run from the repository root (this exact snippet was executed and verified in Phase 14):

```powershell
@'
import sqlite3
from datetime import datetime
from pathlib import Path

src_path = Path("backend/outlet_visit_manager.db").resolve()
out_dir = Path("backups")
out_dir.mkdir(exist_ok=True)
dst_path = out_dir / f"outlet_visit_manager_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
src = sqlite3.connect(f"{src_path.as_uri()}?mode=ro", uri=True)
dst = sqlite3.connect(str(dst_path))
src.backup(dst)
dst.close()
src.close()
print("Backup created:", dst_path.resolve())
'@ | python -
```
(The source connection is opened `mode=ro` — strictly read-only.) Verify any backup immediately:
```powershell
python -c "import sqlite3; c=sqlite3.connect(r'backups\<your-backup-file>.db'); print('integrity:', c.execute('PRAGMA integrity_check').fetchone()[0]); print('fk issues:', len(c.execute('PRAGMA foreign_key_check').fetchall())); print('counts:', {t: c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ['bdms','outlets','monthly_billing','visits','field_visits','field_visit_checklist','visit_audit_log']}); c.close()"
```
Expected `integrity: ok`, `fk issues: 0`. Note that if a tool later opens the backup in write mode (for example running `init_db` via `app.db.connect`, which sets `journal_mode=WAL`), SQLite may create `-wal`/`-shm` files beside it — keep or checkpoint those before moving the `.db` file, or run `PRAGMA wal_checkpoint(TRUNCATE);` and `PRAGMA journal_mode=DELETE;` on a clean connection to return it to a single standalone file.

`backups/` is gitignored so backup files are never committed to Git.

### Restore procedure (two safe methods)

**Method 1 — Restore to a new DB path via `OVM_DB_PATH` (zero risk to the current DB; recommended)**
1. Copy the backup file to a working location, e.g. `restored_data\outlet_visit_manager.db`, ensuring no stale `.db-wal` / `.db-shm` files sit next to it (if the backup itself came with `-wal`/`-shm` files from a WAL-mode connection, copy all three together — never leave old sidecars from an unrelated DB next to a restored `.db`).
2. Start the backend pointing at that file:
   ```powershell
   Set-Location backend
   $env:OVM_DB_PATH = 'C:\full\path\to\restored_data\outlet_visit_manager.db'
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Verify `Invoke-RestMethod http://localhost:8000/health` — confirm `database` equals the exact restored path and `table_counts` shows `12 / 820 / 2142 / 5904`. Spot-check a restored field visit: `Invoke-RestMethod http://localhost:8000/outlets/OA0001/field-visits` or `/field-visits/<id>` and `/field-visits/<id>/audit`. Triggers and immutability apply automatically on restored databases (verified in Phase 14 by serving a restored backup on a separate port and comparing API responses and `409` re-completion rejection against the live server).

**Method 2 — In-place restore over `backend/outlet_visit_manager.db`**
1. **Stop all backend Uvicorn processes** using this DB (and any scripts connected to it). Confirm port 8000 is closed.
2. Optionally rename the current `backend\outlet_visit_manager.db` to `outlet_visit_manager.before_restore.db` as a safety net.
3. Delete stale `backend\outlet_visit_manager.db-wal` and `backend\outlet_visit_manager.db-shm` files **only after confirming every backend process is stopped**. (Leaving stale WAL/SHM files next to a replaced `.db` can corrupt or override restored data.)
4. Copy your verified backup `.db` to `backend\outlet_visit_manager.db`.
5. Restart Uvicorn and run the `/health` and data checks above.

---

## 10. Assumptions and Deliberate Omissions

### Explicitly stated constraints and assumptions
1. **Simulated/anonymized assignment data:** All four CSVs contain simulated or anonymized records supplied for this assignment, not verified live business transactions. Phone numbers, names and values are handled as given dataset strings.
2. **No authentication / RBAC:** There is no login, password, session token, OAuth or role permission system. The UI and API trust any caller on the network. CORS restricts browser origins to local dev/preview ports (`5173` and `4173`), which is **not** security against direct HTTP clients.
3. **BDM selection is context, not identity:** Choosing `BDM006` in the top bar or in the visit form's BDM dropdown sets `field_visits.bdm_code` (`actor_bdm_code` in audit events) as declared application context. It does **not** prove Jegan R personally used the app, and an operator can select a different BDM.
4. **Audit logs record app activity, not physical presence:** `visit_audit_log` proves only that specific API actions happened at recorded server timestamps. Server-set `check_in_at` / `check_out_at` and non-editable completed records reduce back-dating and post-completion tampering, **but they cannot prove the BDM physically entered a particular shop** or spoke to its owner.
5. **Territory-to-BDM mapping rule:** Every outlet is mapped to the BDM whose `territory` (case/whitespace-normalized) equals the outlet's canonical town, using `TERRITORY_TOWN_ALIASES` in `dashboard_service.py`: `madras→chennai`, `cbe→coimbatore`, `tiruchirappalli→trichy`, `mdu→madurai`, `nellai→tirunelveli`, `tanjore→thanjavur`, `tiruppur→tirupur`.
   - This maps **820/820 outlets with 0 unmapped**. Historical validation against `visit-log.csv` shows **87.4%–99.6%** of each BDM's historical visits fall in their mapped town (**95.2% overall**).
   - Assumption: town-based assignment is the *responsible BDM* for dashboard ownership and attention lists, **not** a claim that BDMs never visit cross-territory outlets (the dataset has real cross-territory visits, which `completed_outside_assignment` accounts for).
6. **Credit terms:** `COD`, `0` and blank are **not** assumed equivalent. Raw strings are displayed as recorded (`Credit days (original value)`); no outstanding-balance calculation is attempted because the dataset contains monthly billing values only, not invoices or receivables ledger entries.
7. **Prioritisation anchored to billing data, not wall clock:** The supplied billing ends at `2026-07` and historical visits span `2026-05-01` to `2026-07-31`, whereas the app is run in December 2026. Prioritisation deliberately uses the last 2 months *in the billing dataset* (`2026-06`, `2026-07`) so prioritisation labels reflect the dataset rather than the passage of calendar time since CSV export. By contrast, "Completed today" / "Remaining" are **operational metrics for new app visits** and therefore use the current IST calendar day.
8. **"Completed today" keyed to `check_in_at`:** A visit started at 23:50 IST and completed at 00:20 IST counts on the IST day of check-in, not check-out. Deliberate choice so check-out time edits (not allowed anyway after start/completion) cannot shift daily counts.
9. **UI pre-fills checklist dropdowns with `not_applicable`:** In the React form, unsaved checklist dropdowns display `not_applicable`, and Save/Complete submits all 5 items. So completing a visit in the UI with untouched dropdowns records them as `not_applicable` (answered) rather than blank. The stricter "all 5 answered" rule still protects API callers that omit items, and `main_issue` + `agreed_action` are never pre-filled or guessed.

### Features deliberately omitted (and why)
- **Authentication and RBAC** — out of scope for the assignment's 8-hour BDM-first MVP; avoided fake security that would only add friction.
- **GPS check-in and GPS-based verification** — not implemented anywhere in frontend or backend (no geolocation calls, no GPS columns). Rationale: supplied coordinates are missing for 108 outlets, and GPS cannot reliably distinguish multiple shops sharing a building — plus capturing coordinates could create a false impression of "verified" visits when no verification actually exists. `Coordinates` on the outlet profile only displays the CSV's master lat/long (`Not recorded` when blank).
- **Route optimisation** — not implemented; would require reliable travel-time/geo inputs and optimizes travel order rather than conversation quality.
- **Push notifications / reminders / WhatsApp integration** — not implemented; follow-up dates are stored and displayed on visit records, with no background scheduler or external messaging.
- **Offline synchronisation / PWA caching** — not implemented; the app requires connectivity to the FastAPI server and surfaces a clear error banner when unreachable.
- **In-app audit-log viewer panel** — audit data is exposed cleanly via `GET /field-visits/{id}/audit` (and Swagger UI); building a separate audit UI screen was traded off in favor of completing and hardening the visit workflow and server-side immutability guarantees.
- **Payment gateway or receivables accounting** — `payment_collected` is an informational field recorded by the BDM; no money movement, invoice reconciliation or credit-limit enforcement occurs.
- **AI sales forecasting** — not implemented; prioritisation uses simple, explainable rules that a BDM can read and challenge.

---

## 11. Known Limitations

1. **Single-instance SQLite deployment assumption.** SQLite in WAL mode supports one writer at a time. The backend serializes writes with `BEGIN IMMEDIATE`, `busy_timeout = 15000` and a partial unique index, which worked in an 8-way concurrent-start test — but this design is intended for **one Uvicorn instance on one machine** sharing the DB file. Running multiple Uvicorn workers/containers on separate hosts against network-mounted SQLite files is unsupported. Concurrent writes beyond a few simultaneous users can queue or hit `database is locked` after the 15-second busy timeout.
2. **No auth means anyone can act as any BDM.** Because BDM selection is context, a user can submit visits under another BDM's code (provided no active visit already exists for that BDM + outlet). Audit rows cannot be cryptographically attributed to a person.
3. **Explorer town filter vs territory alias inconsistency (intentionally documented, not hidden):** `dashboard_service.py` (territory assignment) and `main.py` (`TOWN_ALIAS_TO_CANONICAL` for Explorer filters) use slightly different alias tables:
   - **Nellai vs Tirunelveli:** Territory assignment maps `nellai→tirunelveli` (so BDM010 has **66** assigned outlets = 47 `Tirunelveli` + 19 `Nellai`). Explorer's `TOWN_ALIAS_TO_CANONICAL` **omits `nellai`**, so the Town dropdown shows `Tirunelveli` (**47**) and `Nellai` (**19**) as separate options. To find all of BDM010's territory in Explorer, use the **Assigned to selected BDM** checkbox (66 outlets) rather than a single town filter.
   - **Tiruppur label grouping:** Territory mapping canonicalizes `tiruppur→tirupur` (matching BDM004's `Territory = Tirupur`), whereas Explorer canonicalizes `tirupur→tiruppur` so the dropdown label reads **`Tiruppur` (55 outlets)**. The count is identical to BDM004's assigned 55 outlets (includes raw `Tirupur`, `tirupur`, `Tiruppur`, `TIRUPUR` variants), only the displayed label differs from BDM004's `territory` string `Tirupur`.
   - In total, 11 of the 13 Explorer town options have counts equal to a specific BDM's assigned count: 10 straightforward ones (`Chennai` 61 = BDM001, `Madurai` 67 = BDM002, `Karur` 81 = BDM003, `Vellore` 80 = BDM005, `Thanjavur` 51 = BDM006, `Dindigul` 64 = BDM007, `Coimbatore` 85 = BDM008, `Trichy` 73 = BDM009, `Erode` 70 = BDM011, `Salem` 67 = BDM012) plus `Tiruppur` (55 = BDM004). The remaining two Explorer options (`Nellai` 19 + `Tirunelveli` 47) together equal BDM010's 66 assigned outlets (all 13 options sum to 820).
4. **Audit trail not surfaced in React screens:** Reviewers must open `/field-visits/{id}/audit` or Swagger UI to read audit events; the React UI shows current visit status, timestamps, outcomes and checklist results, not the audit event list.
5. **Profile canonical town vs raw town:** Outlet Profile displays canonical `town_canonical` (e.g. `Thanjavur` for raw `Tanjore`) as its Town label, while raw variants such as `Tanjore` remain visible in BDM Dashboard outlet rows and `town_raw` in API responses. Both are stored; nothing is overwritten.
6. **`follow_up_date` compared against UTC check-in date, not IST date:** Validation compares `follow_up_date >= parse_utc_iso(check_in_at).date()`. Between `18:30` UTC and `23:59` UTC (00:00–05:30 IST next day), the UTC date is one calendar day behind the IST local date, so a follow-up date of "today in IST" (tomorrow's UTC date) is accepted, and an early-morning IST follow-up date could appear one day "earlier" than local wall-clock intuition relative to IST, though never before the UTC check-in date. For typical daytime field visits (09:00–18:00 IST = 03:30–12:30 UTC) UTC and IST calendar dates are identical.
7. **SPA state is not URL-routed:** Refreshing the page returns to Management Overview with no selected outlet or active visit form open (selected BDM also resets to none — data in SQLite is unaffected, and in-progress visits are resumed from Dashboard or Outlet Profile, verified in browser regression). Back/forward browser buttons do not navigate between internal views.
8. **Single-threaded UI state / stale background data if left open:** Management Overview and BDM Dashboard refetch when you switch views or change BDM. Leaving a dashboard idle in a background tab does not live-poll other BDMs' completions; switching tabs/views refreshes counts.
9. **Imported visit data quality is surfaced, not repaired:** Historical visits have 811 missing durations, 14 missing check-ins, 534 missing purposes and repetitive remarks (only 8 distinct non-blank remarks). The app displays them honestly (`—` for missing duration) rather than fabricating durations or normalizing purpose labels. Also `DATA_ANALYSIS.md` was written at Phase 1 and includes exploratory notes (e.g. a manual alias experiment on line 127 that summed to 560); the authoritative runtime mappings are in `dashboard_service.py` (820/820 mapped) and `main.py` (13 Explorer town options summing to 820).
10. **Supply/demand insight limit of monthly billing:** `billing-monthly.csv` only covers 492 of 820 outlets (328 never billed) and drops from 466 billed outlets in Feb to 285 in Jul. Declining/Inactive/Active labels describe recorded billing rows only, not market demand or financial solvency.
11. **npm dependency warnings on clean install (non-blocking, unchanged):** `npm ci` on Node 24/npm 11 succeeded (exit 0) but printed: a deprecation warning for transitive `eslint@9.39.5`, an npm `allowScripts` notice regarding `esbuild@0.21.5` postinstall script (Vite build still succeeded and produced a working bundle), and `npm audit` reporting **2 vulnerabilities in the dev/build dependency chain (1 moderate, 1 critical)**. Dependencies were intentionally **not** changed with `npm audit fix --force` in order to keep the tested lockfile intact. `npm run build` (Vite 5.4) and `vite preview` work normally.
12. **ESLint (`npm run lint`) currently reports 21 findings (exit code 1):** Running `eslint .` in Phase 14 reported **16 `react/prop-types`** (components don't declare `propTypes`), **1 `no-unused-vars`** (`dashboardLoading` destructured at `App.jsx:117` and never rendered — the dashboard loading indicator is handled by other state), and **4 `react/no-unescaped-entities`** (raw apostrophes inside JSX text at lines 566, 622, 850, 966). These are static lint-style issues only: `npm run build` runs `vite build` (without ESLint) and succeeds, and the full UI browser regression passed with zero unexpected console errors. They were intentionally not refactored during final-acceptance Phase 14.

---

## 12. Future Improvements

Listed in priority order if development continues beyond the assignment budget:

1. **Real operator identity and role-based access (first priority before any real deployment):** Add authentication (e.g., SSO / OIDC or session-based auth with hashed passwords), bind `actor_bdm_code` and audit attribution to the authenticated principal on the server (ignore client-supplied identity claims), and enforce management-vs-BDM permissions server-side. Pair with TLS and restricted CORS origins.
2. **Honest supporting evidence (opt-in, non-overclaiming GPS / photo):** If GPS is added later, record optional device coordinates + accuracy radius + timestamp alongside the visit as *supporting evidence only*, handle denied permissions gracefully, and never label a visit "verified" from proximity alone (especially given 108 outlets lacking master coordinates and co-located shops).
3. **In-app audit timeline and outcome dashboards:** Add a collapsible per-visit audit timeline in Outlet Profile using the existing `/field-visits/{id}/audit` endpoint, plus trend/outcome aggregations of structured field-visit data (main issue categories, payment collected totals, order interest vs subsequent billing months once new billing months exist).
4. **Follow-up worklist on BDM Dashboard:** Surface upcoming and overdue `follow_up_date` items from `field_visits` so agreed actions actually drive the next day's outlet selection, without external push-notification infrastructure.
5. **Controlled master-data maintenance and reference-data governance:** Admin-managed town alias table shared by both territory assignment and Explorer filters (eliminating the `Nellai`/`Tirunelveli` split and `Tiruppur` label mismatch), plus an explicit reviewed workflow for suspected duplicate outlet entities (the 18 name+town+owner groups).
6. **Better field resilience (lightweight draft queue, not complex sync):** Local browser draft backup of an unsaved in-progress visit form so a lost mobile connection doesn't discard typed notes, with explicit user confirmation before submitting a queued draft when back online.
7. **Scaling the database only if concurrency demands it:** If multiple regional offices must share one live database concurrently, migrate from SQLite to PostgreSQL (keeping the service-layer separation and trigger-equivalent constraints) and add Alembic-style versioned migrations instead of `CREATE IF NOT EXISTS`.
8. **Reproducible packaging and CI:** Add a Dockerfile / Docker Compose setup and a GitHub Actions workflow running the 31 `unittest` tests and `npm run build` on every push, plus pin/upgrade Vite and ESLint dev dependencies in a tested maintenance pass to clear `npm audit` findings.

---

## Related documentation

- [AI-USAGE.md](AI-USAGE.md) — AI tools used, delegated tasks, human/developer review decisions, verification methods, and concrete mistakes caught and corrected.
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — ~5-minute timed demo walkthrough using real rows from the supplied CSVs (`OA0415` / `BDM006` and `V00617`).
- [DATA_ANALYSIS.md](DATA_ANALYSIS.md) — Phase 1 full inspection of the supplied CSVs (columns, missing values, duplicate analysis, date/credit/town formats, territory findings).
- [Agents.md](Agents.md) — Original project requirements and development rules.
- Backend and frontend specifics: [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md).
