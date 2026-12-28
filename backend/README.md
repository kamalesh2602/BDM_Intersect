# Backend — Outlet Visit Manager API

FastAPI + SQLite (stdlib `sqlite3`, WAL mode) service for the Outlet Visit Manager.
For full project overview, business rules, assumptions and end-to-end instructions, see the root [README.md](../README.md) and [DATA_ANALYSIS.md](../DATA_ANALYSIS.md).

> All imported CSV data is simulated/anonymized for this assignment. There is **no authentication or RBAC**. BDM codes recorded on visits/audit events are application context, not verified operator identity.

## Requirements and setup

- Python **3.10+** (developed and verified on Python **3.12**).
- Dependencies (`requirements.txt`): `fastapi==0.115.6`, `uvicorn==0.34.0` (standard library `sqlite3`, `csv` and `unittest` are built into Python — no Pandas or ORM required).

From the **repository root** (PowerShell on Windows):

```powershell
python -m venv .venv
& .\.venv\Scripts\Activate.ps1   # or call .\.venv\Scripts\python.exe directly
pip install -r backend\requirements.txt
```

## Initialize and import CSV data

Run from `backend/` (or pass `--data-dir` and `--db-path` explicitly):

```powershell
Set-Location backend
python scripts\import_csv.py
# Custom paths:
# python scripts\import_csv.py --data-dir C:\path\to\data --db-path C:\path\to\custom.db
```

Defaults inside `scripts/import_csv.py` are resolved relative to the script location:
- `--data-dir` → `<repo>/data`
- `--db-path` → `<repo>/backend/outlet_visit_manager.db`

The script:
- Creates schema (`init_db`) non-destructively.
- Reads `bdms.csv`, `outlets.csv`, `billing-monthly.csv`, `visit-log.csv` with `utf-8-sig` and never modifies them.
- Upserts via `INSERT ... ON CONFLICT (...) DO UPDATE` — safe to run repeatedly.
- **Never modifies** `field_visits`, `field_visit_checklist` or `visit_audit_log`.
- Appends one row to `import_runs` per execution and writes `backend/import_summary.json` (gitignored).

Expected imported counts: `bdms = 12`, `outlets = 820`, `monthly_billing = 2142`, `visits = 5904`.

## Environment variable

| Variable | Default | Notes |
|---|---|---|
| `OVM_DB_PATH` | `<repo>/backend/outlet_visit_manager.db` | Set **before** starting Uvicorn (`$env:OVM_DB_PATH = 'C:\full\path\to.db'` in PowerShell; `export OVM_DB_PATH=...` in bash). `get_conn()` runs `init_db()` (CREATE IF NOT EXISTS only), so tables auto-create, **but CSVs are NOT auto-imported** — run `import_csv.py` on a new DB path. Check `/health` → `database` to confirm the exact DB file being served. |

## Running the server

From `backend/`:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health: `http://localhost:8000/health` → `{"status":"ok","database":"...","table_counts":{"bdms":12,"outlets":820,"monthly_billing":2142,"visits":5904}}`
- Swagger UI: `http://localhost:8000/docs` (`/openapi.json`, `/redoc` also enabled)
- **CORS allowed origins** (`app/main.py`): `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:4173`, `http://127.0.0.1:4173` (`allow_methods=["*"]`, `allow_headers=["*"]`, `allow_credentials=True`). Ports like `5174` will be rejected by browser CORS.

## REST endpoints (all 16)

| Method & path | Behavior / status codes |
|---|---|
| `GET /health` | `status`, absolute `database` path, imported `table_counts` (4 imported tables) |
| `GET /bdms` | `{count, items}` — 12 BDMs |
| `GET /outlets` | `{count, total, limit, offset, items}` with `prioritisation` per row. Query params: `q` (name/code search), `town`, `outlet_type` (e.g. `multi-yard` or `Multi-Yard`), `status` (`active`, `dormant`, `hold`, `inactive`, or `__BLANK__` for blank status), `priority` (`active`/`declining`/`inactive`/`never_billed`; invalid → `400`), `assigned_bdm` (BDM code; unknown → `400`), `limit` (1–200, default 50), `offset` (≥0) |
| `GET /outlets/{outlet_code}` | Outlet master fields (`*_raw` + normalized), `town_canonical`, `summary`, `prioritisation`; `404` unknown code |
| `GET /outlets/{outlet_code}/billing` | Billing rows for outlet; `404` unknown outlet |
| `GET /outlets/{outlet_code}/visits` | **Imported** CSV visit history (`visits` table only); `404` unknown outlet |
| `GET /outlets-meta/filters` | `town_options` (`key`, `label`, `count`, `variants`), `type_options`, `status_options`, `status_has_blank`, etc. |
| `GET /outlets-meta/prioritisation` | Prioritisation metadata (`billing_months`, `recent_months`, `rules`, category counts) |
| `GET /dashboard?bdm_code=BDM006` | BDM dashboard: `bdm`, `overview`, `today` (IST day bounds), `attention`, examples, quick actions. `400` missing `bdm_code`, `404` unknown BDM |
| `GET /management/overview` | Company summary cards, 12 BDM performance rows, consolidated attention summary |
| `POST /field-visits` | Start visit. JSON body `{"outlet_code":"...","bdm_code":"..."}` → `201` (`status: "in_progress"`, server `check_in_at` UTC); `400` missing/unknown codes; `409` active visit already exists (`detail` includes `active_visit_id`) |
| `GET /field-visits/{visit_id}` | Field visit fields + saved `checklist` rows + `checklist_template` + `is_completed`; `404` unknown ID |
| `PUT /field-visits/{visit_id}` | Partial save while `in_progress`: omitted scalar fields preserved, submitted checklist items upserted. `400` validation/client timestamps; `409` completed or invalid `status` change |
| `POST /field-visits/{visit_id}/complete` | Merges saved + submitted values, requires non-empty `main_issue` & `agreed_action`, valid numeric/date ranges and all 5 template checklist items answered; sets server `check_out_at` (UTC) and `duration_minutes`. `400` returns `detail.message` + `detail.errors` (atomic — nothing saved, no audit row); `409` already completed |
| `GET /field-visits/{visit_id}/audit` | `{source, note, count, items}` append-only audit events (`GET` only; `PUT`/`DELETE` → `405`) |
| `GET /outlets/{outlet_code}/field-visits` | `{count, items}` newly recorded app visits for the outlet (kept separate from `/visits`); `404` unknown outlet |

Audit event types: `visit_started`, `details_updated`, `checklist_updated`, `visit_completed`, `transition_rejected` (written on lifecycle `409` rejections; `400` validation rejections write no audit rows).

## Module responsibilities

- `app/main.py` — FastAPI app, CORS middleware, connection lifecycle, HTTP mapping of domain errors (`LifecycleRejected` → `409`, validation errors → `400`), Explorer filter alias map (`TOWN_ALIAS_TO_CANONICAL`), thin route handlers.
- `app/db.py` — `get_db_path()` (`OVM_DB_PATH`), `connect()` (WAL, `foreign_keys=ON`, `busy_timeout=15000`), `SCHEMA_SQL` (8 tables, indexes including partial unique index `idx_field_visits_one_active_per_bdm_outlet`, and 11 enforcement triggers), `init_db()`, `immediate_transaction()` (`BEGIN IMMEDIATE` write serialization).
- `app/utils.py` — CSV parsing: date formats (`DD/MM/YYYY`, `YYYY-MM-DD`, `DD-Mon-YY`), `HH:MM` times, `YYYY-MM` months, credit days (`COD` preserved with `credit_days_numeric = None`), phones, towns, status.
- `app/prioritisation.py` — `compute_prioritisation(conn)` (read-only categorisation into `never_billed`/`inactive`/`declining`/`active`, anchored to last 2 dataset billing months, missing months excluded).
- `app/dashboard_service.py` — `TERRITORY_TOWN_ALIASES` (`canonical_territory_town`), `build_assignment` (town↔territory mapping), `local_day_bounds_utc` (`Asia/Kolkata` fixed `UTC+05:30` half-open UTC bounds), `get_bdm_dashboard`, `get_management_dashboard`.
- `app/visit_service.py` — `CHECKLIST_TEMPLATES` (max 5 per outlet type), `get_checklist_template`, `ALLOWED_RESPONSES` (`completed`, `not_completed`, `not_applicable`), scalar/checklist payload validation (`main_issue`/`agreed_action` ≤ 1000 chars, non-negative amounts, integer units ≥ 0, `follow_up_date` `YYYY-MM-DD` ≥ UTC check-in date).
- `app/visit_integrity.py` — `SCALAR_VISIT_FIELDS`, field-level merge on save/complete, completion preconditions, status/timestamp validation (`validate_request_status_and_timestamps`), checklist ownership checks, `fetch_visit_audit` and audit event insertion helpers.

## Database tables and triggers

- Imported: `bdms`, `outlets`, `monthly_billing`, `visits`, `import_runs`.
- App-recorded: `field_visits`, `field_visit_checklist` (`UNIQUE(field_visit_id, item_key)`), `visit_audit_log`.
- 11 SQLite triggers enforce: completed visits cannot be updated/deleted; only `in_progress → completed` status transition is allowed; `bdm_code`/`outlet_code` never change and `check_in_at` is immutable once a visit leaves `in_progress`; `check_out_at >= check_in_at` when set; checklist rows can only be inserted/updated on `in_progress` visits and deleted never on completed visits; `visit_audit_log` is append-only (no `UPDATE`/`DELETE`).

## Running tests

From `backend/` with the virtualenv active (PowerShell):
```powershell
python -m unittest discover -s tests -v
```
All tests use temporary databases (and read-only SQLite online backup of the live DB in `test_14` Part B — the live DB is never modified).

Current suite (**31 tests**):
- `tests/test_dashboard_date_boundaries.py` — **4 tests** (IST day boundary, `2026-12-27T18:30:00Z` etc.)
- `tests/test_management_dashboard.py` — **7 tests** (BDM/management metrics, completion deltas, remaining rules)
- `tests/test_town_aliases.py` — **5 tests** (town alias → territory mapping and validation)
- `tests/test_visit_integrity.py` — **15 tests** (`test_01`–`test_15`, including `test_11b` concurrent partial checklists, multi-threaded duplicate-start and double-complete races, audit atomicity, direct-SQL trigger enforcement, and `test_14` migration + live-DB read-only backup checks)

Expected output ends with `Ran 31 tests` and `OK`.

## Backup and restore

See **Section 9** of the root [README.md](../README.md#9-database-initialization-sample-data-and-backup--restore) for the tested `sqlite3.Connection.backup()` online backup snippet (safe while Uvicorn is running and using WAL), integrity/hash verification, non-destructive `OVM_DB_PATH` restore, and in-place restore rules (stop Uvicorn and remove stale `-wal`/`-shm` before replacing `.db` files).
