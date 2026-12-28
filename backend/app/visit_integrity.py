"""Transactional integrity, lifecycle guards, and audit trail helpers for field visits.

Kept separate from FastAPI route handlers so business/transaction rules stay testable
and independent of HTTP. Audit rows for successful changes are always written inside
the same `BEGIN IMMEDIATE` transaction as the corresponding visit mutation.

Note on identity: because authentication is deliberately out of scope, audit rows
record the visit's BDM context (`bdm_code`) and application events, NOT verified user
identity.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import timezone
from typing import Any, Dict, Iterator, List, Optional, Tuple

from .visit_service import (
    get_checklist_template,
    parse_utc_iso,
    utc_now_iso,
    validate_checklist_payload,
)

SCALAR_VISIT_FIELDS = (
    "main_issue",
    "agreed_action",
    "payment_collected",
    "next_order_units",
    "next_order_value",
    "follow_up_date",
    "remarks",
)

VALID_TRANSITIONS: Dict[str, frozenset] = {
    "in_progress": frozenset({"completed"}),
    "completed": frozenset(),
}

EVENT_VISIT_STARTED = "visit_started"
EVENT_DETAILS_UPDATED = "details_updated"
EVENT_CHECKLIST_UPDATED = "checklist_updated"
EVENT_VISIT_COMPLETED = "visit_completed"
EVENT_TRANSITION_REJECTED = "transition_rejected"


class LifecycleRejected(Exception):
    """Raised inside an immediate transaction for a rejected lifecycle transition.

    The surrounding transaction is rolled back completely (no data or success audit
    rows committed) before a diagnostic `transition_rejected` event is recorded.
    """

    def __init__(self, status_code: int, detail: Any, field_changed: Optional[str], old_value: Optional[Any], new_value: Optional[Any]):
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail
        self.field_changed = field_changed
        self.old_value = old_value
        self.new_value = new_value


@contextmanager
def immediate_transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Run a block inside a SQLite `BEGIN IMMEDIATE` transaction.

    Acquires the write lock before reading visit status so concurrent writers are
    serialized at the database level and read only committed state once inside the
    lock. Avoids deferred-transaction read-to-write upgrade deadlocks.
    """
    if conn.in_transaction:
        conn.commit()
    prev_isolation = conn.isolation_level
    conn.isolation_level = None  # explicit transaction control inside block
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.isolation_level = prev_isolation


def to_db_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def insert_audit_event(
    conn: sqlite3.Connection,
    *,
    visit_id: int,
    outlet_code: str,
    bdm_code: str,
    event_type: str,
    field_changed: Optional[str] = None,
    old_value: Any = None,
    new_value: Any = None,
    event_timestamp: Optional[str] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO visit_audit_log
            (visit_id, outlet_code, bdm_code, event_type, event_timestamp, field_changed, old_value, new_value)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            visit_id,
            outlet_code,
            bdm_code,
            event_type,
            event_timestamp or utc_now_iso(),
            field_changed,
            to_db_text(old_value),
            to_db_text(new_value),
        ),
    )


def record_rejected_transition_event(
    conn: sqlite3.Connection,
    *,
    visit_id: int,
    field_changed: Optional[str],
    old_value: Any,
    new_value: Any,
) -> None:
    """Best-effort diagnostic audit for a rejected transition AFTER its rollback.

    Uses a separate short transaction so the failed operation itself commits nothing.
    Never writes success event types here.
    """
    try:
        if conn.in_transaction:
            conn.rollback()
        row = conn.execute(
            "SELECT outlet_code, bdm_code FROM field_visits WHERE id = ?", (visit_id,)
        ).fetchone()
        if not row:
            return
        insert_audit_event(
            conn,
            visit_id=visit_id,
            outlet_code=row["outlet_code"],
            bdm_code=row["bdm_code"],
            event_type=EVENT_TRANSITION_REJECTED,
            field_changed=field_changed,
            old_value=old_value,
            new_value=new_value,
        )
        conn.commit()
    except sqlite3.Error:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass


def fetch_visit_audit(conn: sqlite3.Connection, visit_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, visit_id, outlet_code, bdm_code, event_type, event_timestamp, field_changed, old_value, new_value
        FROM visit_audit_log
        WHERE visit_id = ?
        ORDER BY id ASC
        """,
        (visit_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def validate_checklist_item_ownership(
    items: Any,
    existing_rows: List[Dict[str, Any]],
    visit_id: int,
) -> List[str]:
    """Validate any client-supplied checklist IDs / visit IDs against this visit."""
    if not isinstance(items, list):
        return []
    by_id: Dict[int, Dict[str, Any]] = {int(r["id"]): dict(r) for r in existing_rows if r.get("id") is not None}
    errors: List[str] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue  # shape error reported by validate_checklist_payload
        if "field_visit_id" in item and item["field_visit_id"] is not None:
            if item["field_visit_id"] != visit_id:
                errors.append(f"checklist[{idx}] belongs to field_visit_id {item['field_visit_id']}, not visit {visit_id}")
        row_id = item.get("id", item.get("item_id"))
        if row_id is not None:
            if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id not in by_id:
                errors.append(f"checklist[{idx}] has invalid checklist item id '{row_id}' for visit {visit_id}")
            else:
                key = item.get("item_key") or item.get("key")
                if key is not None and by_id[row_id]["item_key"] != key:
                    errors.append(f"checklist[{idx}].id {row_id} does not match item_key '{key}'")
    return errors


def prepare_checklist_for_save(
    *,
    items: Any,
    outlet_type: Optional[str],
    visit_id: int,
    existing_rows: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Validate and clean checklist items for an in-progress save.

    Supports partial item lists: only the submitted items are returned for upsert,
    so unrelated checklist items (including ones saved concurrently) are never
    overwritten or deleted.
    """
    cleaned, errors = validate_checklist_payload(items, outlet_type, require_all=False)
    errors = list(errors) + validate_checklist_item_ownership(items, existing_rows, visit_id)
    return cleaned, errors


def prepare_checklist_for_completion(
    *,
    has_checklist_key: bool,
    items: Any,
    outlet_type: Optional[str],
    visit_id: int,
    existing_rows: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Prepare checklist state for completing a visit while preserving saved responses.

    Returns `(items_to_upsert, errors)`. Unsubmitted items that are already saved in
    the database are left untouched. Rejects completion if, after merging submitted
    items with saved items, any template item still has no recorded response.
    """
    template = get_checklist_template(outlet_type)
    template_keys = [t["key"] for t in template]
    existing_by_key = {r["item_key"]: r for r in existing_rows}

    if not has_checklist_key:
        missing = [k for k in template_keys if k not in existing_by_key]
        if missing:
            return [], [f"checklist is missing required items: {', '.join(missing)}"]
        # Nothing to upsert; all saved checklist responses are preserved as-is.
        return [], []

    to_upsert, errors = prepare_checklist_for_save(
        items=items, outlet_type=outlet_type, visit_id=visit_id, existing_rows=existing_rows
    )
    if errors:
        return [], errors

    submitted_keys = {c["item_key"] for c in to_upsert}
    missing = [k for k in template_keys if k not in submitted_keys and k not in existing_by_key]
    if missing:
        return [], [f"checklist is missing required items: {', '.join(missing)}"]
    return to_upsert, []


def build_checklist_diffs(
    to_upsert: List[Dict[str, Any]],
    existing_rows: List[Dict[str, Any]],
) -> List[Tuple[str, Any, Any]]:
    """Return `(field_changed, old_value, new_value)` tuples for actual changes only."""
    existing_by_key = {r["item_key"]: r for r in existing_rows}
    diffs: List[Tuple[str, Any, Any]] = []
    for item in to_upsert:
        key = item["item_key"]
        old = existing_by_key.get(key)
        if old is None:
            diffs.append((f"checklist.{key}.response", None, item["response"]))
            if item.get("note") is not None:
                diffs.append((f"checklist.{key}.note", None, item["note"]))
        else:
            if old.get("response") != item["response"]:
                diffs.append((f"checklist.{key}.response", old.get("response"), item["response"]))
            if old.get("note") != item.get("note"):
                diffs.append((f"checklist.{key}.note", old.get("note"), item.get("note")))
    return diffs


def build_scalar_diffs(fields: Dict[str, Any], visit: Dict[str, Any]) -> List[Tuple[str, Any, Any]]:
    diffs: List[Tuple[str, Any, Any]] = []
    for key in SCALAR_VISIT_FIELDS:
        if fields.get(key) != visit.get(key):
            diffs.append((key, visit.get(key), fields.get(key)))
    return diffs


def validate_request_status_and_timestamps(
    payload: Dict[str, Any],
    visit: Dict[str, Any],
    *,
    action: str,
) -> Tuple[List[str], Optional[Tuple[str, Any, Any]]]:
    """Validate explicit status/check-in/check-out fields in a write request.

    Returns `(validation_errors, transition_rejection_info)`.
    - `transition_rejection_info` is set for lifecycle transition conflicts (409).
    - `validation_errors` are ordinary 400 validation failures (no audit rows created).

    Timestamps stored or computed remain server-side UTC ISO-8601. Client attempts
    to overwrite `check_in_at` or set `check_out_at` via ordinary updates are rejected.
    """
    current_status = visit["status"]
    check_in_iso = visit["check_in_at"]

    requested_status = payload.get("status")
    if "status" in payload and requested_status is not None:
        if not isinstance(requested_status, str) or requested_status not in ("in_progress", "completed"):
            return ([f"Invalid status '{requested_status}'"], None)
        if action == "update" and requested_status != current_status:
            return ([], ("status", current_status, f"{requested_status} (not allowed via update)"))
        if action == "complete" and requested_status != "completed":
            return ([], ("status", current_status, requested_status))

    if "check_in_at" in payload and payload["check_in_at"] is not None:
        try:
            req_ci = parse_utc_iso(str(payload["check_in_at"]))
        except Exception:
            return (["check_in_at must be a valid ISO-8601 timestamp"], None)
        try:
            stored_ci = parse_utc_iso(check_in_iso)
        except Exception:
            return (["Stored check-in timestamp is invalid"], None)
        if req_ci.astimezone(timezone.utc) != stored_ci.astimezone(timezone.utc):
            return (["check_in_at cannot be modified after visit check-in"], None)

    if action == "update" and payload.get("check_out_at") is not None:
        return (["check_out_at is recorded only on completion"], None)

    if action == "complete" and payload.get("check_out_at") is not None:
        try:
            req_co = parse_utc_iso(str(payload["check_out_at"]))
            stored_ci = parse_utc_iso(check_in_iso)
        except Exception:
            return (["check_out_at must be a valid ISO-8601 timestamp"], None)
        if req_co < stored_ci:
            return (["check_out_at cannot precede check_in_at"], None)

    return ([], None)
