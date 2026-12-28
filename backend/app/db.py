import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "outlet_visit_manager.db"


def get_db_path() -> Path:
    env = os.getenv("OVM_DB_PATH")
    if env:
        return Path(env)
    return DEFAULT_DB_PATH


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Explicit busy timeout so concurrent writers wait for the active write transaction
    # instead of failing immediately with 'database is locked'.
    conn = sqlite3.connect(str(path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 15000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bdms (
    bdm_code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    territory TEXT,
    phone_raw TEXT,
    phone_normalized TEXT,
    joined_raw TEXT,
    joined_date TEXT,
    source_row_number INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS outlets (
    outlet_code TEXT PRIMARY KEY,
    outlet_name TEXT,
    outlet_type TEXT,
    town_raw TEXT,
    town_normalized TEXT,
    owner_name TEXT,
    phone_raw TEXT,
    phone_normalized TEXT,
    onboarded_raw TEXT,
    onboarded_date TEXT,
    credit_days_raw TEXT,
    credit_days_numeric INTEGER,
    latitude_raw TEXT,
    longitude_raw TEXT,
    latitude REAL,
    longitude REAL,
    status_raw TEXT,
    status_normalized TEXT,
    source_row_number INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS monthly_billing (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outlet_code TEXT NOT NULL,
    month_raw TEXT,
    month TEXT NOT NULL,
    units_raw TEXT,
    units INTEGER,
    value_raw TEXT,
    value INTEGER,
    source_row_number INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(outlet_code, month),
    FOREIGN KEY(outlet_code) REFERENCES outlets(outlet_code)
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id TEXT PRIMARY KEY,
    bdm_code TEXT NOT NULL,
    bdm_name_raw TEXT,
    outlet_code TEXT NOT NULL,
    outlet_name_raw TEXT,
    visit_date_raw TEXT,
    visit_date TEXT,
    check_in_raw TEXT,
    check_in_time TEXT,
    duration_raw TEXT,
    duration_mins INTEGER,
    purpose_raw TEXT,
    purpose_normalized TEXT,
    remarks TEXT,
    source_row_number INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(bdm_code) REFERENCES bdms(bdm_code),
    FOREIGN KEY(outlet_code) REFERENCES outlets(outlet_code)
);

CREATE INDEX IF NOT EXISTS idx_outlets_name ON outlets(outlet_name);
CREATE INDEX IF NOT EXISTS idx_outlets_town ON outlets(town_normalized);
CREATE INDEX IF NOT EXISTS idx_outlets_status ON outlets(status_normalized);
CREATE INDEX IF NOT EXISTS idx_billing_outlet_month ON monthly_billing(outlet_code, month);
CREATE INDEX IF NOT EXISTS idx_visits_outlet_date ON visits(outlet_code, visit_date);
CREATE INDEX IF NOT EXISTS idx_visits_bdm_date ON visits(bdm_code, visit_date);

-- New BDM-submitted field visits (separate from imported historical visits).
-- Timestamps are stored as UTC ISO-8601 strings (e.g. 2026-05-15T09:30:00+00:00).
CREATE TABLE IF NOT EXISTS field_visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outlet_code TEXT NOT NULL,
    bdm_code TEXT NOT NULL,
    bdm_name TEXT,
    status TEXT NOT NULL CHECK (status IN ('in_progress', 'completed')),
    check_in_at TEXT NOT NULL,
    check_out_at TEXT,
    duration_minutes INTEGER,
    main_issue TEXT,
    agreed_action TEXT,
    payment_collected REAL,
    next_order_units INTEGER,
    next_order_value REAL,
    follow_up_date TEXT,
    remarks TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(outlet_code) REFERENCES outlets(outlet_code),
    FOREIGN KEY(bdm_code) REFERENCES bdms(bdm_code)
);

CREATE INDEX IF NOT EXISTS idx_field_visits_outlet ON field_visits(outlet_code, check_in_at DESC);
CREATE INDEX IF NOT EXISTS idx_field_visits_bdm_status ON field_visits(bdm_code, status);

CREATE TABLE IF NOT EXISTS field_visit_checklist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    field_visit_id INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    question TEXT NOT NULL,
    response TEXT NOT NULL CHECK (response IN ('completed', 'not_completed', 'not_applicable')),
    note TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(field_visit_id, item_key),
    FOREIGN KEY(field_visit_id) REFERENCES field_visits(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_field_visit_checklist_visit ON field_visit_checklist(field_visit_id, sort_order);

-- Prevent accidental duplicate active visits for same BDM and outlet.
CREATE UNIQUE INDEX IF NOT EXISTS idx_field_visits_one_active_per_bdm_outlet
ON field_visits(bdm_code, outlet_code)
WHERE status = 'in_progress';

-- Append-only audit trail for application-recorded field visits only.
-- Never references imported historical `visits`. Cannot be updated or deleted
-- through SQL (enforced by triggers below) or through any application API.
CREATE TABLE IF NOT EXISTS visit_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id INTEGER NOT NULL,
    outlet_code TEXT NOT NULL,
    bdm_code TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN (
        'visit_started', 'details_updated', 'checklist_updated',
        'visit_completed', 'transition_rejected'
    )),
    event_timestamp TEXT NOT NULL,
    field_changed TEXT,
    old_value TEXT,
    new_value TEXT,
    FOREIGN KEY(visit_id) REFERENCES field_visits(id),
    FOREIGN KEY(outlet_code) REFERENCES outlets(outlet_code),
    FOREIGN KEY(bdm_code) REFERENCES bdms(bdm_code)
);

CREATE INDEX IF NOT EXISTS idx_visit_audit_log_visit ON visit_audit_log(visit_id, id);
CREATE INDEX IF NOT EXISTS idx_visit_audit_log_event ON visit_audit_log(event_type, id);

-- Lifecycle & immutability invariants enforced atomically at the SQLite layer.
-- Non-destructive: only CREATE TRIGGER IF NOT EXISTS, no table rebuilds.
CREATE TRIGGER IF NOT EXISTS trg_field_visits_completed_immutable_update
BEFORE UPDATE ON field_visits
WHEN OLD.status = 'completed'
BEGIN
    SELECT RAISE(ABORT, 'Completed field visits cannot be modified or reopened');
END;

CREATE TRIGGER IF NOT EXISTS trg_field_visits_completed_immutable_delete
BEFORE DELETE ON field_visits
WHEN OLD.status = 'completed'
BEGIN
    SELECT RAISE(ABORT, 'Completed field visits cannot be deleted');
END;

CREATE TRIGGER IF NOT EXISTS trg_field_visits_valid_status_transition
BEFORE UPDATE ON field_visits
WHEN NEW.status <> OLD.status AND NOT (OLD.status = 'in_progress' AND NEW.status = 'completed')
BEGIN
    SELECT RAISE(ABORT, 'Invalid field visit status transition');
END;

CREATE TRIGGER IF NOT EXISTS trg_field_visits_attribution_immutable
BEFORE UPDATE ON field_visits
WHEN NEW.bdm_code <> OLD.bdm_code OR NEW.outlet_code <> OLD.outlet_code
  OR (OLD.status <> 'in_progress' AND NEW.check_in_at <> OLD.check_in_at)
BEGIN
    SELECT RAISE(ABORT, 'Visit attribution cannot be modified and check_in_at is immutable once completed');
END;

CREATE TRIGGER IF NOT EXISTS trg_field_visits_checkout_sequence_insert
BEFORE INSERT ON field_visits
WHEN NEW.check_out_at IS NOT NULL AND NEW.check_out_at < NEW.check_in_at
BEGIN
    SELECT RAISE(ABORT, 'check_out_at cannot precede check_in_at');
END;

CREATE TRIGGER IF NOT EXISTS trg_field_visits_checkout_sequence_update
BEFORE UPDATE ON field_visits
WHEN NEW.check_out_at IS NOT NULL AND NEW.check_out_at < NEW.check_in_at
BEGIN
    SELECT RAISE(ABORT, 'check_out_at cannot precede check_in_at');
END;

CREATE TRIGGER IF NOT EXISTS trg_checklist_active_visit_insert
BEFORE INSERT ON field_visit_checklist
WHEN (SELECT status FROM field_visits WHERE id = NEW.field_visit_id) IS NOT 'in_progress'
BEGIN
    SELECT RAISE(ABORT, 'Checklist items can only be added to an in-progress visit');
END;

CREATE TRIGGER IF NOT EXISTS trg_checklist_active_visit_update
BEFORE UPDATE ON field_visit_checklist
WHEN (SELECT status FROM field_visits WHERE id = OLD.field_visit_id) <> 'in_progress'
   OR NEW.field_visit_id <> OLD.field_visit_id
BEGIN
    SELECT RAISE(ABORT, 'Checklist items of a completed visit cannot be modified or reassigned');
END;

CREATE TRIGGER IF NOT EXISTS trg_checklist_completed_no_delete
BEFORE DELETE ON field_visit_checklist
WHEN (SELECT status FROM field_visits WHERE id = OLD.field_visit_id) = 'completed'
BEGIN
    SELECT RAISE(ABORT, 'Checklist items of a completed visit cannot be deleted');
END;

CREATE TRIGGER IF NOT EXISTS trg_visit_audit_log_no_update
BEFORE UPDATE ON visit_audit_log
BEGIN
    SELECT RAISE(ABORT, 'visit_audit_log is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_visit_audit_log_no_delete
BEFORE DELETE ON visit_audit_log
BEGIN
    SELECT RAISE(ABORT, 'visit_audit_log is append-only');
END;
"""


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()
