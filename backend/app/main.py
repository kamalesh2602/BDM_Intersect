from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .dashboard_service import build_assignment, get_bdm_dashboard, get_management_dashboard
from .db import connect, get_db_path, init_db
from .prioritisation import CATEGORY_LABELS, compute_prioritisation, priority_summary
from .visit_service import (
    get_checklist_template,
    parse_utc_iso,
    utc_now_iso,
    validate_visit_fields,
)
from .visit_integrity import (
    EVENT_CHECKLIST_UPDATED,
    EVENT_DETAILS_UPDATED,
    EVENT_VISIT_COMPLETED,
    EVENT_VISIT_STARTED,
    SCALAR_VISIT_FIELDS,
    VALID_TRANSITIONS,
    LifecycleRejected,
    build_checklist_diffs,
    build_scalar_diffs,
    fetch_visit_audit,
    immediate_transaction,
    insert_audit_event,
    prepare_checklist_for_completion,
    prepare_checklist_for_save,
    record_rejected_transition_event,
    validate_request_status_and_timestamps,
)

app = FastAPI(title="Outlet Visit Manager API", version="0.1.0")

# Allow local frontend dev server to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn() -> sqlite3.Connection:
    conn = connect(get_db_path())
    init_db(conn)
    return conn


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row)


def get_field_visit_or_404(conn: sqlite3.Connection, visit_id: int) -> Dict[str, Any]:
    row = conn.execute(
        """
        SELECT fv.*, o.outlet_name, o.outlet_type, o.town_raw, b.name AS bdm_name_resolved, b.territory AS bdm_territory
        FROM field_visits fv
        JOIN outlets o ON o.outlet_code = fv.outlet_code
        JOIN bdms b ON b.bdm_code = fv.bdm_code
        WHERE fv.id = ?
        """,
        (visit_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Field visit not found: {visit_id}")
    return row_to_dict(row)


def get_checklist_for_visit(conn: sqlite3.Connection, visit_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, item_key, question, response, note, sort_order
        FROM field_visit_checklist
        WHERE field_visit_id = ?
        ORDER BY sort_order ASC, id ASC
        """,
        (visit_id,),
    ).fetchall()
    return [row_to_dict(r) for r in rows]


def serialize_field_visit(conn: sqlite3.Connection, visit_id: int) -> Dict[str, Any]:
    visit = get_field_visit_or_404(conn, visit_id)
    visit["checklist"] = get_checklist_for_visit(conn, visit_id)
    visit["is_completed"] = visit.get("status") == "completed"
    return visit


def upsert_checklist(
    conn: sqlite3.Connection,
    visit_id: int,
    checklist_items: List[Dict[str, Any]],
    outlet_type: Optional[str] = None,
) -> None:
    """Atomically upsert only the given checklist items for this visit.

    UNIQUE(field_visit_id, item_key) + ON CONFLICT prevents duplicates. Rows for items
    not included in `checklist_items` are left untouched so partial saves never wipe
    unrelated saved checklist responses. Callers must ensure the parent visit is still
    in_progress (enforced by SQLite triggers and serialized in immediate_transaction).
    """
    now = utc_now_iso()
    order_map = {t["key"]: i for i, t in enumerate(get_checklist_template(outlet_type))}
    for item in checklist_items:
        sort_order = order_map.get(item["item_key"], 0)
        conn.execute(
            """
            INSERT INTO field_visit_checklist (field_visit_id, item_key, question, response, note, sort_order, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(field_visit_id, item_key) DO UPDATE SET
                question=excluded.question,
                response=excluded.response,
                note=excluded.note,
                sort_order=excluded.sort_order,
                updated_at=excluded.updated_at
            """,
            (visit_id, item["item_key"], item["question"], item["response"], item.get("note"), sort_order, now, now),
        )


def is_lock_error(exc: sqlite3.OperationalError) -> bool:
    msg = str(exc).lower()
    return "locked" in msg or "busy" in msg


@app.get("/health")
def health() -> Dict[str, Any]:
    db_path = get_db_path()
    try:
        conn = get_conn()
        # simple check
        conn.execute("SELECT 1")
        counts = {}
        for table in ["bdms", "outlets", "monthly_billing", "visits"]:
            try:
                counts[table] = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
            except Exception:
                counts[table] = None
        conn.close()
        return {"status": "ok", "database": str(db_path), "table_counts": counts}
    except Exception as e:
        return {"status": "error", "database": str(db_path), "error": str(e)}


@app.get("/bdms")
def list_bdms() -> Dict[str, Any]:
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT bdm_code, name, territory, phone_raw, phone_normalized, joined_raw, joined_date
        FROM bdms
        ORDER BY bdm_code
        """
    ).fetchall()
    conn.close()
    return {"count": len(rows), "items": [row_to_dict(r) for r in rows]}


@app.get("/outlets")
def list_outlets(
    q: Optional[str] = Query(None, description="Search by outlet code or outlet name (case-insensitive)"),
    town: Optional[str] = Query(None, description="Filter by town (case-insensitive, matches raw or normalized)"),
    outlet_type: Optional[str] = Query(None, description="Filter by outlet type"),
    status: Optional[str] = Query(None, description="Filter by status (case-insensitive)"),
    priority: Optional[str] = Query(None, description="Filter by prioritisation category"),
    assigned_bdm: Optional[str] = Query(None, description="Filter to outlets mapped to a BDM's validated territory"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    conn = get_conn()
    prio = compute_prioritisation(conn)
    if assigned_bdm and assigned_bdm.strip():
        bdm_code = assigned_bdm.strip()
        if not conn.execute("SELECT 1 FROM bdms WHERE bdm_code = ?", (bdm_code,)).fetchone():
            conn.close()
            raise HTTPException(status_code=404, detail=f"BDM not found: {bdm_code}")
    priority_key: Optional[str] = None
    if priority and priority.strip():
        lookup = {key: key for key in CATEGORY_LABELS}
        lookup.update({_normalize_filter_key(label): key for key, label in CATEGORY_LABELS.items()})
        priority_key = lookup.get(_normalize_filter_key(priority))
        if not priority_key:
            conn.close()
            raise HTTPException(status_code=400, detail=f"Unknown prioritisation category: {priority}")

    assignment = build_assignment(conn)
    bdm_names = {r["bdm_code"]: r["name"] for r in conn.execute("SELECT bdm_code, name FROM bdms").fetchall()}

    where = []
    params: List[Any] = []
    if assigned_bdm and assigned_bdm.strip():
        codes = assignment["by_bdm"].get(assigned_bdm.strip(), [])
        placeholders = ",".join(["?"] * len(codes))
        where.append(f"outlet_code IN ({placeholders})" if codes else "1 = 0")
        params.extend(codes)
    if priority_key:
        allowed_codes = [code for code, item in prio["by_outlet"].items() if item["category"] == priority_key]
        placeholders = ",".join(["?"] * len(allowed_codes))
        where.append(f"outlet_code IN ({placeholders})" if allowed_codes else "1 = 0")
        params.extend(allowed_codes)
    if q:
        where.append("(LOWER(outlet_code) LIKE ? OR LOWER(COALESCE(outlet_name, '')) LIKE ?)")
        like = f"%{q.lower().strip()}%"
        params.extend([like, like])
    if town and _normalize_filter_key(town):
        town_keys = _town_keys_for_filter(town)
        # Case/whitespace-insensitive match; supports explicit town aliases.
        placeholders = ",".join(["?"] * len(town_keys))
        where.append(
            f"(LOWER(TRIM(COALESCE(town_raw, ''))) IN ({placeholders}) OR COALESCE(town_normalized, '') IN ({placeholders}))"
        )
        params.extend(town_keys + town_keys)
    if outlet_type:
        ot = _normalize_filter_key(outlet_type)
        where.append("LOWER(TRIM(COALESCE(outlet_type, ''))) = ?")
        params.append(ot)
    if status:
        if status == "__BLANK__":
            where.append("(status_raw IS NULL OR TRIM(status_raw) = '')")
        else:
            s = _normalize_filter_key(status)
            where.append("(LOWER(TRIM(COALESCE(status_raw, ''))) = ? OR COALESCE(status_normalized, '') = ?)")
            params.extend([s, s])

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    total = conn.execute(f"SELECT COUNT(*) AS c FROM outlets {where_sql}", params).fetchone()["c"]
    rows = conn.execute(
        f"""
        SELECT outlet_code, outlet_name, outlet_type, town_raw, town_normalized, owner_name,
               phone_raw, credit_days_raw, credit_days_numeric, latitude, longitude,
               status_raw, status_normalized, onboarded_raw, onboarded_date
        FROM outlets
        {where_sql}
        ORDER BY outlet_code
        LIMIT ? OFFSET ?
        """,
        params + [limit, offset],
    ).fetchall()
    conn.close()
    items = [row_to_dict(r) for r in rows]
    outlet_to_bdm = assignment["outlet_to_bdm"]
    for item in items:
        item["town_canonical"] = canonical_town_display(item.get("town_raw"))
        resp_bdm = outlet_to_bdm.get(item["outlet_code"])
        item["assigned_bdm_code"] = resp_bdm
        item["assigned_bdm_name"] = bdm_names.get(resp_bdm) if resp_bdm else None
        item["priority"] = priority_summary(prio["by_outlet"].get(item["outlet_code"]))
    return {
        "count": len(items),
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@app.get("/outlets/{outlet_code}")
def get_outlet(outlet_code: str) -> Dict[str, Any]:
    conn = get_conn()
    row = conn.execute(
        """
        SELECT outlet_code, outlet_name, outlet_type, town_raw, town_normalized, owner_name,
               phone_raw, phone_normalized, onboarded_raw, onboarded_date,
               credit_days_raw, credit_days_numeric,
               latitude_raw, longitude_raw, latitude, longitude,
               status_raw, status_normalized, source_row_number
        FROM outlets
        WHERE outlet_code = ?
        """,
        (outlet_code.strip(),),
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Outlet not found: {outlet_code}")
    # small helpful summary (not "assignment")
    billing_count = conn.execute("SELECT COUNT(*) c FROM monthly_billing WHERE outlet_code = ?", (outlet_code.strip(),)).fetchone()["c"]
    visit_count = conn.execute("SELECT COUNT(*) c FROM visits WHERE outlet_code = ?", (outlet_code.strip(),)).fetchone()["c"]
    last_visit = conn.execute(
        "SELECT visit_date, visit_id FROM visits WHERE outlet_code = ? ORDER BY visit_date DESC, check_in_time DESC, visit_id DESC LIMIT 1",
        (outlet_code.strip(),),
    ).fetchone()
    data = row_to_dict(row)
    data["town_canonical"] = canonical_town_display(data.get("town_raw"))
    data["summary"] = {
        "billing_record_count": billing_count,
        "visit_record_count": visit_count,
        "last_visit_date": last_visit["visit_date"] if last_visit else None,
        "last_visit_id": last_visit["visit_id"] if last_visit else None,
        "has_billing_records": billing_count > 0,  # presence of records, not "zero sales"
    }
    prio = compute_prioritisation(conn)
    conn.close()
    data["prioritisation"] = priority_summary(prio["by_outlet"].get(outlet_code.strip()))
    return data


@app.get("/outlets/{outlet_code}/billing")
def get_outlet_billing(outlet_code: str) -> Dict[str, Any]:
    conn = get_conn()
    outlet = conn.execute("SELECT outlet_code, outlet_name FROM outlets WHERE outlet_code = ?", (outlet_code.strip(),)).fetchone()
    if not outlet:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Outlet not found: {outlet_code}")
    rows = conn.execute(
        """
        SELECT id, outlet_code, month_raw, month, units_raw, units, value_raw, value, source_row_number
        FROM monthly_billing
        WHERE outlet_code = ?
        ORDER BY month ASC, id ASC
        """,
        (outlet_code.strip(),),
    ).fetchall()
    conn.close()
    items = [row_to_dict(r) for r in rows]
    return {
        "outlet_code": outlet["outlet_code"],
        "outlet_name": outlet["outlet_name"],
        "count": len(items),
        "has_billing_records": len(items) > 0,
        "items": items,
    }


@app.get("/outlets/{outlet_code}/visits")
def get_outlet_visits(outlet_code: str) -> Dict[str, Any]:
    conn = get_conn()
    outlet = conn.execute("SELECT outlet_code, outlet_name FROM outlets WHERE outlet_code = ?", (outlet_code.strip(),)).fetchone()
    if not outlet:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Outlet not found: {outlet_code}")
    rows = conn.execute(
        """
        SELECT visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw,
               visit_date_raw, visit_date, check_in_raw, check_in_time,
               duration_raw, duration_mins, purpose_raw, purpose_normalized, remarks
        FROM visits
        WHERE outlet_code = ?
        ORDER BY visit_date DESC, check_in_time DESC, visit_id DESC
        """,
        (outlet_code.strip(),),
    ).fetchall()
    conn.close()
    return {
        "outlet_code": outlet["outlet_code"],
        "outlet_name": outlet["outlet_name"],
        "count": len(rows),
        "items": [row_to_dict(r) for r in rows],
    }


def _normalize_filter_key(value: Optional[str]) -> str:
    return " ".join((value or "").strip().lower().split())


# Explicit town aliases only (no fuzzy matching). Keys/values are normalized town keys.
TOWN_ALIAS_TO_CANONICAL = {
    "mdu": "madurai",
    "tirupur": "tiruppur",
    "cbe": "coimbatore",
    "tiruchirapalli": "trichy",
    "tiruchirappalli": "trichy",
    "madras": "chennai",
    "tanjore": "thanjavur",
}
TOWN_CANONICAL_LABEL = {
    "madurai": "Madurai",
    "tiruppur": "Tiruppur",
    "coimbatore": "Coimbatore",
    "trichy": "Trichy",
    "chennai": "Chennai",
    "thanjavur": "Thanjavur",
}


def _canonical_town_key(value: Optional[str]) -> str:
    key = _normalize_filter_key(value)
    return TOWN_ALIAS_TO_CANONICAL.get(key, key)


def canonical_town_display(value: Optional[str]) -> Optional[str]:
    """Canonical display name derived from the shared town alias mapping."""
    key = _canonical_town_key(value)
    if not key:
        return value
    return TOWN_CANONICAL_LABEL.get(key, key.title())


def _town_keys_for_filter(value: str) -> List[str]:
    # Accept canonical name or alias; include all raw-key variants that map to the same canonical town.
    requested = _normalize_filter_key(value)
    canonical = TOWN_ALIAS_TO_CANONICAL.get(requested, requested)
    keys = [canonical]
    for alias, target in TOWN_ALIAS_TO_CANONICAL.items():
        if target == canonical:
            keys.append(alias)
    # Also accept the requested normalized form if it is already canonical/alias (deduped).
    if requested and requested not in keys:
        keys.append(requested)
    return list(dict.fromkeys(keys))


def _display_label_for_group(values: List[str], *, canonical_key: Optional[str] = None) -> str:
    # Preserve a readable label without changing stored DB values.
    # For explicit canonical alias groups, use the required canonical label.
    if canonical_key and canonical_key in TOWN_CANONICAL_LABEL:
        return TOWN_CANONICAL_LABEL[canonical_key]

    # Pick the most frequent raw variant; tie-break preferring Capitalized form then lexical.
    counts: Dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1

    def score(v: str):
        return (-counts[v], 0 if (v[:1].isupper() and v[1:].islower()) else (1 if v[:1].isupper() else 2), v.lower(), v)

    return sorted(counts.keys(), key=score)[0]


def _build_filter_options(
    rows: List[sqlite3.Row],
    column: str,
    *,
    include_blank: bool = False,
    canonicalize=None,
) -> Dict[str, Any]:
    groups: Dict[str, Dict[str, Any]] = {}
    blank_count = 0
    for r in rows:
        raw = r[column]
        row_count = int(r["c"]) if "c" in r.keys() else 1
        if raw is None or str(raw).strip() == "":
            if include_blank:
                blank_count += row_count
            continue
        raw_str = str(raw)
        key = _normalize_filter_key(raw_str)
        if not key:
            if include_blank:
                blank_count += row_count
            continue
        if canonicalize is not None:
            key = canonicalize(raw_str)
        g = groups.setdefault(key, {"values": [], "count": 0})
        g["values"].append(raw_str)
        g["count"] += row_count

    options = []
    for key, g in groups.items():
        values = g["values"]
        options.append({
            "key": key,               # normalized key used for filtering
            "label": _display_label_for_group(values, canonical_key=key),  # consistent display label
            "count": g["count"],      # number of outlet rows in this normalized group
            "variants": sorted(set(values)),
        })
    options.sort(key=lambda o: (o["label"].lower(), o["label"]))
    return {
        "options": options,
        "has_blank": blank_count > 0,
        "blank_count": blank_count,
    }


@app.get("/outlets-meta/filters")
def get_outlet_filters() -> Dict[str, Any]:
    """Read-only helper for UI filters.

    Returns normalized filter options (case/whitespace-only duplicates collapsed)
    while preserving original DB values in the database.
    """
    conn = get_conn()
    town_rows = conn.execute(
        "SELECT town_raw, COUNT(*) AS c FROM outlets WHERE town_raw IS NOT NULL AND TRIM(town_raw) != '' GROUP BY town_raw"
    ).fetchall()
    status_rows = conn.execute(
        "SELECT status_raw, COUNT(*) AS c FROM outlets GROUP BY status_raw"
    ).fetchall()
    type_rows = conn.execute(
        "SELECT outlet_type, COUNT(*) AS c FROM outlets WHERE outlet_type IS NOT NULL AND TRIM(outlet_type) != '' GROUP BY outlet_type"
    ).fetchall()
    conn.close()

    towns = _build_filter_options(town_rows, "town_raw", canonicalize=_canonical_town_key)
    statuses = _build_filter_options(status_rows, "status_raw", include_blank=True)
    types = _build_filter_options(type_rows, "outlet_type")

    # Backward-compatible flat lists (labels) for existing frontend, plus normalized metadata.
    return {
        "towns": [o["label"] for o in towns["options"]],
        "statuses": [o["label"] for o in statuses["options"]] + ([None] if statuses["has_blank"] else []),
        "types": [o["label"] for o in types["options"]],
        "town_options": towns["options"],
        "status_options": statuses["options"],
        "type_options": types["options"],
        "status_has_blank": statuses["has_blank"],
    }


@app.get("/outlets-meta/prioritisation")
def get_prioritisation_meta() -> Dict[str, Any]:
    """Billing-based outlet prioritisation rules, counts, and explanations."""
    conn = get_conn()
    try:
        return compute_prioritisation(conn)["metadata"]
    finally:
        conn.close()


@app.get("/dashboard")
def get_dashboard(bdm_code: Optional[str] = Query(None, description="BDM code for the dashboard context")) -> Dict[str, Any]:
    """BDM dashboard metrics. No role-based access: BDM is selected explicitly."""
    code = (bdm_code or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="bdm_code is required")
    conn = get_conn()
    try:
        data = get_bdm_dashboard(conn, code)
        for ex in (data.get("attention") or {}).get("examples", []):
            ex["town_canonical"] = canonical_town_display(ex.get("town_raw"))
        return data
    finally:
        conn.close()


@app.get("/management/overview")
def get_management_overview() -> Dict[str, Any]:
    """Company-wide management overview across all BDMs. BDM Dashboard is separate."""
    conn = get_conn()
    try:
        return get_management_dashboard(conn)
    finally:
        conn.close()


# -------------------------
# Field visit (new records)
# -------------------------

@app.post("/field-visits", status_code=201)
def start_field_visit(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    """
    Start a new BDM-submitted field visit.
    Body: { "outlet_code": "...", "bdm_code": "..." }
    Timestamps are recorded server-side in UTC.
    Atomic against concurrent duplicate starts (partial unique index + immediate txn).
    """
    outlet_code = (payload.get("outlet_code") or "").strip() if isinstance(payload.get("outlet_code"), str) else ""
    bdm_code = (payload.get("bdm_code") or "").strip() if isinstance(payload.get("bdm_code"), str) else ""
    if not outlet_code:
        raise HTTPException(status_code=400, detail="outlet_code is required")
    if not bdm_code:
        raise HTTPException(status_code=400, detail="bdm_code is required")

    conn = get_conn()
    try:
        with immediate_transaction(conn):
            outlet = conn.execute(
                "SELECT outlet_code, outlet_name, outlet_type FROM outlets WHERE outlet_code = ?",
                (outlet_code,),
            ).fetchone()
            if not outlet:
                raise HTTPException(status_code=404, detail=f"Outlet not found: {outlet_code}")
            bdm = conn.execute(
                "SELECT bdm_code, name FROM bdms WHERE bdm_code = ?",
                (bdm_code,),
            ).fetchone()
            if not bdm:
                raise HTTPException(status_code=404, detail=f"BDM not found: {bdm_code}")

            # Prevent accidental duplicate active visit for same BDM and outlet (also inside write lock).
            existing = conn.execute(
                """
                SELECT id, status, check_in_at FROM field_visits
                WHERE bdm_code = ? AND outlet_code = ? AND status = 'in_progress'
                ORDER BY id DESC LIMIT 1
                """,
                (bdm_code, outlet_code),
            ).fetchone()
            if existing:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": "An in-progress visit already exists for this BDM and outlet.",
                        "active_visit_id": existing["id"],
                        "check_in_at": existing["check_in_at"],
                    },
                )

            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO field_visits (
                    outlet_code, bdm_code, bdm_name, status, check_in_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 'in_progress', ?, ?, ?)
                """,
                (outlet_code, bdm_code, bdm["name"], now, now, now),
            )
            visit_id = cur.lastrowid
            insert_audit_event(
                conn,
                visit_id=visit_id,
                outlet_code=outlet_code,
                bdm_code=bdm_code,
                event_type=EVENT_VISIT_STARTED,
                field_changed="status",
                old_value=None,
                new_value="in_progress",
                event_timestamp=now,
            )
        # Committed only after both field_visits and visit_audit_log succeed.

        template = get_checklist_template(outlet["outlet_type"])
        data = serialize_field_visit(conn, visit_id)
        data["checklist_template"] = template
        return data
    except sqlite3.IntegrityError as e:
        conn.rollback()
        # Handles any race against unique partial index at DB level.
        if "idx_field_visits_one_active_per_bdm_outlet" in str(e) or "UNIQUE" in str(e).upper():
            existing = conn.execute(
                "SELECT id, check_in_at FROM field_visits WHERE bdm_code=? AND outlet_code=? AND status='in_progress' ORDER BY id DESC LIMIT 1",
                (bdm_code, outlet_code),
            ).fetchone()
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "An in-progress visit already exists for this BDM and outlet.",
                    "active_visit_id": existing["id"] if existing else None,
                    "check_in_at": existing["check_in_at"] if existing else None,
                },
            )
        raise HTTPException(status_code=400, detail=f"Could not start visit: {e}")
    except sqlite3.OperationalError as e:
        conn.rollback()
        if is_lock_error(e):
            raise HTTPException(status_code=409, detail="Database is busy with a concurrent visit update. Please retry.")
        raise HTTPException(status_code=500, detail=f"Database error while starting visit: {e}")
    finally:
        conn.close()


@app.get("/field-visits/{visit_id}")
def get_field_visit(visit_id: int) -> Dict[str, Any]:
    conn = get_conn()
    try:
        data = serialize_field_visit(conn, visit_id)
        data["checklist_template"] = get_checklist_template(data.get("outlet_type"))
        return data
    finally:
        conn.close()


@app.get("/field-visits/{visit_id}/audit")
def get_field_visit_audit(visit_id: int) -> Dict[str, Any]:
    """Read-only audit trail for an application-recorded field visit.

    Records BDM context and application events; not verified user identity.
    Separate from imported historical `visits` and has no update/delete API.
    """
    conn = get_conn()
    try:
        get_field_visit_or_404(conn, visit_id)
        items = fetch_visit_audit(conn, visit_id)
        return {
            "visit_id": visit_id,
            "source": "field_visits (application-recorded)",
            "note": "Events record BDM context and application activity, not verified operator identity (no authentication). Separate from imported historical visits.",
            "count": len(items),
            "items": items,
        }
    finally:
        conn.close()


@app.put("/field-visits/{visit_id}")
def update_field_visit(visit_id: int, payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    """Save/update an in-progress field visit. Completed visits cannot be edited."""
    conn = get_conn()
    try:
        try:
            with immediate_transaction(conn):
                visit = get_field_visit_or_404(conn, visit_id)
                if visit["status"] == "completed":
                    raise LifecycleRejected(
                        409, "Completed visits cannot be edited.", "status", "completed", "in_progress (update rejected)"
                    )
                if visit["status"] != "in_progress":
                    raise LifecycleRejected(409, f"Visit cannot be updated from status '{visit['status']}'.", "status", visit["status"], "update")

                ts_errors, transition_rej = validate_request_status_and_timestamps(payload, visit, action="update")
                if transition_rej:
                    raise LifecycleRejected(
                        409, "Status cannot be changed through a visit update request.", transition_rej[0], transition_rej[1], transition_rej[2]
                    )
                if ts_errors:
                    raise HTTPException(status_code=400, detail={"message": "Validation failed", "errors": ts_errors})

                # Merge omitted scalar keys with saved values so partial updates never wipe saved details.
                merged = {k: (payload[k] if k in payload else visit.get(k)) for k in SCALAR_VISIT_FIELDS}
                fields, field_errors = validate_visit_fields(merged, for_complete=False, check_in_at=visit.get("check_in_at"))

                existing_rows = get_checklist_for_visit(conn, visit_id)
                checklist_to_upsert: List[Dict[str, Any]] = []
                checklist_errors: List[str] = []
                if "checklist" in payload:
                    checklist_to_upsert, checklist_errors = prepare_checklist_for_save(
                        items=payload.get("checklist"),
                        outlet_type=visit.get("outlet_type"),
                        visit_id=visit_id,
                        existing_rows=existing_rows,
                    )
                errors = field_errors + checklist_errors
                if errors:
                    raise HTTPException(status_code=400, detail={"message": "Validation failed", "errors": errors})

                scalar_diffs = build_scalar_diffs(fields, visit)
                checklist_diffs = build_checklist_diffs(checklist_to_upsert, existing_rows)

                if scalar_diffs:
                    now = utc_now_iso()
                    cur = conn.execute(
                        """
                        UPDATE field_visits
                        SET main_issue=?, agreed_action=?, payment_collected=?, next_order_units=?,
                            next_order_value=?, follow_up_date=?, remarks=?, updated_at=?
                        WHERE id=? AND status='in_progress'
                        """,
                        (
                            fields["main_issue"], fields["agreed_action"], fields["payment_collected"],
                            fields["next_order_units"], fields["next_order_value"], fields["follow_up_date"],
                            fields["remarks"], now, visit_id,
                        ),
                    )
                    if cur.rowcount != 1:
                        raise LifecycleRejected(
                            409, "Visit could not be updated because its state changed concurrently.", "status", visit["status"], "update"
                        )

                # Upsert only submitted checklist items (never touches unrelated items).
                if checklist_to_upsert:
                    upsert_checklist(conn, visit_id, checklist_to_upsert, outlet_type=visit.get("outlet_type"))

                now_audit = utc_now_iso()
                for f_name, old_v, new_v in scalar_diffs:
                    insert_audit_event(
                        conn, visit_id=visit_id, outlet_code=visit["outlet_code"], bdm_code=visit["bdm_code"],
                        event_type=EVENT_DETAILS_UPDATED, field_changed=f_name, old_value=old_v, new_value=new_v,
                        event_timestamp=now_audit,
                    )
                for f_name, old_v, new_v in checklist_diffs:
                    insert_audit_event(
                        conn, visit_id=visit_id, outlet_code=visit["outlet_code"], bdm_code=visit["bdm_code"],
                        event_type=EVENT_CHECKLIST_UPDATED, field_changed=f_name, old_value=old_v, new_value=new_v,
                        event_timestamp=now_audit,
                    )
        except LifecycleRejected as r:
            record_rejected_transition_event(
                conn, visit_id=visit_id, field_changed=r.field_changed, old_value=r.old_value, new_value=r.new_value
            )
            raise HTTPException(status_code=r.status_code, detail=r.detail)

        data = serialize_field_visit(conn, visit_id)
        data["checklist_template"] = get_checklist_template(data.get("outlet_type"))
        return data
    except sqlite3.IntegrityError as e:
        conn.rollback()
        raise HTTPException(status_code=409, detail=f"Visit update rejected by integrity constraint: {e}")
    except sqlite3.OperationalError as e:
        conn.rollback()
        if is_lock_error(e):
            raise HTTPException(status_code=409, detail="Database is busy with a concurrent visit update. Please retry.")
        raise HTTPException(status_code=500, detail=f"Database error while updating visit: {e}")
    finally:
        conn.close()


@app.post("/field-visits/{visit_id}/complete")
def complete_field_visit(visit_id: int, payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    """
    Complete an in-progress field visit.
    Records checkout timestamp and duration on the server (UTC).
    Prevents re-completion and preserves saved details and checklist responses.
    """
    conn = get_conn()
    try:
        try:
            with immediate_transaction(conn):
                visit = get_field_visit_or_404(conn, visit_id)
                if visit["status"] == "completed":
                    raise LifecycleRejected(409, "Visit is already completed.", "status", "completed", "completed (re-completion rejected)")
                if "completed" not in VALID_TRANSITIONS.get(visit["status"], frozenset()):
                    raise LifecycleRejected(
                        409, f"Invalid lifecycle transition from '{visit['status']}' to 'completed'.", "status", visit["status"], "completed"
                    )

                ts_errors, transition_rej = validate_request_status_and_timestamps(payload, visit, action="complete")
                if transition_rej:
                    raise LifecycleRejected(
                        409, "Invalid status transition on completion request.", transition_rej[0], transition_rej[1], transition_rej[2]
                    )
                if ts_errors:
                    raise HTTPException(status_code=400, detail={"message": "Validation failed", "errors": ts_errors})

                merged = {k: (payload[k] if k in payload else visit.get(k)) for k in SCALAR_VISIT_FIELDS}
                fields, field_errors = validate_visit_fields(merged, for_complete=True, check_in_at=visit.get("check_in_at"))
                existing_rows = get_checklist_for_visit(conn, visit_id)
                checklist_to_upsert, checklist_errors = prepare_checklist_for_completion(
                    has_checklist_key=("checklist" in payload),
                    items=payload.get("checklist"),
                    outlet_type=visit.get("outlet_type"),
                    visit_id=visit_id,
                    existing_rows=existing_rows,
                )
                errors = field_errors + checklist_errors
                if errors:
                    raise HTTPException(status_code=400, detail={"message": "Validation failed", "errors": errors})

                now = utc_now_iso()
                try:
                    check_in = parse_utc_iso(visit["check_in_at"])
                except Exception:
                    raise HTTPException(status_code=500, detail="Stored check-in timestamp is invalid.")
                check_out = parse_utc_iso(now)
                if check_out < check_in:
                    raise LifecycleRejected(
                        400, "Check-out timestamp cannot precede check-in timestamp.", "check_out_at", visit["check_in_at"], now
                    )
                duration_minutes = int((check_out - check_in).total_seconds() // 60)

                scalar_diffs = build_scalar_diffs(fields, visit)
                checklist_diffs = build_checklist_diffs(checklist_to_upsert, existing_rows)

                # 1) Apply checklist updates while visit is still in_progress (SQLite trigger requirement).
                if checklist_to_upsert:
                    upsert_checklist(conn, visit_id, checklist_to_upsert, outlet_type=visit.get("outlet_type"))

                # 2) Atomic state transition guarded by WHERE status='in_progress' (also inside BEGIN IMMEDIATE).
                cur = conn.execute(
                    """
                    UPDATE field_visits
                    SET main_issue=?, agreed_action=?, payment_collected=?, next_order_units=?,
                        next_order_value=?, follow_up_date=?, remarks=?,
                        check_out_at=?, duration_minutes=?, status='completed', updated_at=?
                    WHERE id=? AND status='in_progress'
                    """,
                    (
                        fields["main_issue"], fields["agreed_action"], fields["payment_collected"],
                        fields["next_order_units"], fields["next_order_value"], fields["follow_up_date"],
                        fields["remarks"], now, duration_minutes, now, visit_id,
                    ),
                )
                if cur.rowcount != 1:
                    raise LifecycleRejected(409, "Visit is already completed.", "status", visit["status"], "completed")

                # 3) Audit events committed atomically in the SAME transaction as the visit transition.
                for f_name, old_v, new_v in scalar_diffs:
                    insert_audit_event(
                        conn, visit_id=visit_id, outlet_code=visit["outlet_code"], bdm_code=visit["bdm_code"],
                        event_type=EVENT_DETAILS_UPDATED, field_changed=f_name, old_value=old_v, new_value=new_v,
                        event_timestamp=now,
                    )
                for f_name, old_v, new_v in checklist_diffs:
                    insert_audit_event(
                        conn, visit_id=visit_id, outlet_code=visit["outlet_code"], bdm_code=visit["bdm_code"],
                        event_type=EVENT_CHECKLIST_UPDATED, field_changed=f_name, old_value=old_v, new_value=new_v,
                        event_timestamp=now,
                    )
                insert_audit_event(
                    conn, visit_id=visit_id, outlet_code=visit["outlet_code"], bdm_code=visit["bdm_code"],
                    event_type=EVENT_VISIT_COMPLETED, field_changed="status", old_value="in_progress",
                    new_value="completed", event_timestamp=now,
                )
        except LifecycleRejected as r:
            record_rejected_transition_event(
                conn, visit_id=visit_id, field_changed=r.field_changed, old_value=r.old_value, new_value=r.new_value
            )
            raise HTTPException(status_code=r.status_code, detail=r.detail)

        data = serialize_field_visit(conn, visit_id)
        data["checklist_template"] = get_checklist_template(data.get("outlet_type"))
        return data
    except sqlite3.IntegrityError as e:
        conn.rollback()
        raise HTTPException(status_code=409, detail=f"Completion rejected by integrity constraint: {e}")
    except sqlite3.OperationalError as e:
        conn.rollback()
        if is_lock_error(e):
            raise HTTPException(status_code=409, detail="Database is busy with a concurrent visit update. Please retry.")
        raise HTTPException(status_code=500, detail=f"Database error while completing visit: {e}")
    finally:
        conn.close()


@app.get("/outlets/{outlet_code}/field-visits")
def list_outlet_field_visits(outlet_code: str) -> Dict[str, Any]:
    conn = get_conn()
    try:
        outlet = conn.execute(
            "SELECT outlet_code, outlet_name, outlet_type FROM outlets WHERE outlet_code = ?",
            (outlet_code.strip(),),
        ).fetchone()
        if not outlet:
            raise HTTPException(status_code=404, detail=f"Outlet not found: {outlet_code}")
        rows = conn.execute(
            """
            SELECT fv.id, fv.outlet_code, fv.bdm_code, fv.bdm_name, fv.status,
                   fv.check_in_at, fv.check_out_at, fv.duration_minutes,
                   fv.main_issue, fv.agreed_action, fv.payment_collected,
                   fv.next_order_units, fv.next_order_value, fv.follow_up_date, fv.remarks,
                   fv.created_at, fv.updated_at
            FROM field_visits fv
            WHERE fv.outlet_code = ?
            ORDER BY fv.check_in_at DESC, fv.id DESC
            """,
            (outlet_code.strip(),),
        ).fetchall()
        items = []
        for r in rows:
            item = row_to_dict(r)
            item["checklist"] = get_checklist_for_visit(conn, item["id"])
            items.append(item)
        return {
            "outlet_code": outlet["outlet_code"],
            "outlet_name": outlet["outlet_name"],
            "count": len(items),
            "items": items,
        }
    finally:
        conn.close()
