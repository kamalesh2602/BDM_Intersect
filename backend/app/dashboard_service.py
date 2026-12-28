"""BDM dashboard metrics derived from imported data and field visits.

Territory-to-outlet assignment is NOT guessed from raw town strings. It uses an
explicit alias map validated against the complete historical visit dataset:
every canonical town maps to exactly one BDM territory, and 89.9%-99.8% of
historical visits in each canonical town were made by that territory's BDM.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .prioritisation import CATEGORY_LABELS, CATEGORY_ORDER, compute_prioritisation

# Explicit aliases observed in DATA_ANALYSIS.md; keys/values are lowercase.
TERRITORY_TOWN_ALIASES = {
    "madras": "chennai",
    "cbe": "coimbatore",
    "tiruchirappalli": "trichy",
    "mdu": "madurai",
    "nellai": "tirunelveli",
    "tanjore": "thanjavur",
    "tiruppur": "tirupur",
}

ASSIGNMENT_BASIS = (
    "Validated territory mapping: alias-normalized outlet town equals BDM territory. "
    "Validated against 5,904 historical visits - 89.9% to 99.8% of visits in each "
    "canonical town were made by that territory's BDM. Cross-territory historical "
    "visits exist and are not reassigned."
)


# India Standard Time is a fixed UTC+05:30 offset with no DST. Using a fixed
# offset avoids a tzdata dependency on Windows while keeping timestamps in UTC.
LOCAL_TZ_LABEL = "Asia/Kolkata"
IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")


def local_day_bounds_utc(now_utc: Optional[datetime] = None) -> Dict[str, str]:
    """Return the current Asia/Kolkata calendar day and its half-open UTC bounds."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local_now = now.astimezone(IST)
    start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    next_start_local = start_local + timedelta(days=1)
    start_utc = start_local.astimezone(timezone.utc)
    next_start_utc = next_start_local.astimezone(timezone.utc)
    return {
        "local_date": start_local.date().isoformat(),
        "start_utc": start_utc.isoformat(timespec="seconds"),
        "next_day_start_utc": next_start_utc.isoformat(timespec="seconds"),
    }


def utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def canonical_territory_town(value: Any) -> str:
    key = " ".join((value or "").strip().lower().split())
    return TERRITORY_TOWN_ALIASES.get(key, key)


def build_assignment(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Map outlet_code -> bdm_code using the validated territory/town rule."""
    territories = {
        " ".join((r["territory"] or "").strip().lower().split()): r["bdm_code"]
        for r in conn.execute("SELECT bdm_code, territory FROM bdms")
        if r["territory"]
    }
    by_bdm: Dict[str, List[str]] = {code: [] for code in territories.values()}
    unmapped: List[str] = []
    outlet_to_bdm: Dict[str, str] = {}
    for r in conn.execute("SELECT outlet_code, town_normalized, town_raw FROM outlets"):
        town = canonical_territory_town(r["town_normalized"] or r["town_raw"])
        bdm_code = territories.get(town)
        if bdm_code:
            outlet_to_bdm[r["outlet_code"]] = bdm_code
            by_bdm[bdm_code].append(r["outlet_code"])
        else:
            unmapped.append(r["outlet_code"])
    return {
        "by_bdm": by_bdm,
        "outlet_to_bdm": outlet_to_bdm,
        "unmapped": unmapped,
        "reliable": len(territories) > 0 and len(unmapped) == 0,
    }


def get_bdm_dashboard(conn: sqlite3.Connection, bdm_code: str, now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    bounds = local_day_bounds_utc(now_utc)
    local_date = bounds["local_date"]
    start_utc = bounds["start_utc"]
    next_day_start_utc = bounds["next_day_start_utc"]
    bdm = conn.execute(
        """
        SELECT bdm_code, name, territory, phone_raw, phone_normalized, joined_raw, joined_date
        FROM bdms WHERE bdm_code = ?
        """,
        (bdm_code,),
    ).fetchone()
    if not bdm:
        return {
            "found": False, "bdm_code": bdm_code,
            "local_date": local_date, "local_timezone": LOCAL_TZ_LABEL,
            "today_utc": utc_today(),
        }

    assignment = build_assignment(conn)
    assigned_codes = assignment["by_bdm"].get(bdm_code, [])
    assigned_set = set(assigned_codes)
    today_field_visits = [
        dict(r) for r in conn.execute(
            """
            SELECT fv.id, fv.outlet_code, o.outlet_name, o.town_raw,
                   fv.bdm_code, fv.status, fv.check_in_at, fv.check_out_at,
                   fv.duration_minutes, fv.main_issue, fv.agreed_action
            FROM field_visits fv
            JOIN outlets o ON o.outlet_code = fv.outlet_code
            WHERE fv.bdm_code = ? AND fv.check_in_at >= ? AND fv.check_in_at < ?
            ORDER BY fv.check_in_at DESC, fv.id DESC
            """,
            (bdm_code, start_utc, next_day_start_utc),
        )
    ]
    completed_today = [v for v in today_field_visits if v["status"] == "completed"]
    in_progress_today = [v for v in today_field_visits if v["status"] == "in_progress"]
    # Also include in-progress visits opened before this local day so a BDM can
    # continue them; flag them as carried over to avoid mixing them with today's.
    carried_rows = conn.execute(
        """
        SELECT fv.id, fv.outlet_code, o.outlet_name, o.town_raw,
               fv.bdm_code, fv.status, fv.check_in_at, fv.check_out_at,
               fv.duration_minutes, fv.main_issue, fv.agreed_action
        FROM field_visits fv
        JOIN outlets o ON o.outlet_code = fv.outlet_code
        WHERE fv.bdm_code = ? AND fv.status = 'in_progress'
          AND NOT (fv.check_in_at >= ? AND fv.check_in_at < ?)
        ORDER BY fv.check_in_at DESC, fv.id DESC
        """,
        (bdm_code, start_utc, next_day_start_utc),
    ).fetchall()
    for v in in_progress_today:
        v["started_today"] = True
    in_progress = in_progress_today + [dict(r, started_today=False) for r in carried_rows]

    visited_today_codes = {v["outlet_code"] for v in completed_today}
    remaining_codes = [c for c in assigned_codes if c not in visited_today_codes]
    outside_assignment_today = [v for v in completed_today if v["outlet_code"] not in assigned_set]

    prio = compute_prioritisation(conn)["by_outlet"]
    attention_counts = Counter(prio[c]["category"] for c in assigned_codes if c in prio)
    attention_examples = []
    for cat in ("declining", "inactive", "never_billed"):
        candidates = [c for c in assigned_codes if c in prio and prio[c]["category"] == cat]
        outlets_by_code = {
            r["outlet_code"]: dict(r)
            for r in conn.execute(
                "SELECT outlet_code, outlet_name, town_raw FROM outlets WHERE outlet_code IN (%s)"
                % ",".join("?" * len(candidates)),
                candidates,
            )
        } if candidates else {}
        for code in candidates[:3]:
            o = outlets_by_code.get(code, {})
            attention_examples.append({
                "outlet_code": code,
                "outlet_name": o.get("outlet_name"),
                "town_raw": o.get("town_raw"),
                "category": cat,
                "reason": prio[code]["reason"],
            })

    return {
        "found": True,
        "local_date": local_date,
        "local_timezone": LOCAL_TZ_LABEL,
        "day_bounds_utc": {"start": start_utc, "end_exclusive": next_day_start_utc},
        "today_utc": utc_today(),
        "bdm": dict(bdm),
        "assignment": {
            "reliable": assignment["reliable"],
            "basis": ASSIGNMENT_BASIS,
            "unmapped_outlet_count": len(assignment["unmapped"]),
            "method": "alias-normalized town equals territory",
        },
        "overview": {
            "assigned_outlet_count": len(assigned_codes),
            "assigned_outlet_codes": assigned_codes,
        },
        "today": {
            "completed_visits": len(completed_today),
            "in_progress_started_today": len(in_progress_today),
            "in_progress_visits": len(in_progress),
            "remaining_assigned_outlets": len(remaining_codes),
            "completed_outside_assignment": len(outside_assignment_today),
            "completed": completed_today,
            "in_progress": in_progress,
        },
        "attention": {
            "counts": {key: attention_counts.get(key, 0) for key in CATEGORY_ORDER},
            "examples": attention_examples,
        },
    }


ATTENTION_CATEGORIES = ("declining", "inactive", "never_billed")


def get_management_dashboard(conn: sqlite3.Connection, now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    """Company-wide management overview across all BDMs.

    Uses a fixed number of set-based SQL queries (no per-BDM query loops).
    Per-BDM numbers use the exact same formulas as get_bdm_dashboard so each row
    matches the corresponding BDM Dashboard, and daily metrics use the same
    Asia/Kolkata half-open UTC interval. Historical imported `visits` are excluded.
    """
    bounds = local_day_bounds_utc(now_utc)
    local_date = bounds["local_date"]
    start_utc = bounds["start_utc"]
    next_day_start_utc = bounds["next_day_start_utc"]

    bdm_rows = conn.execute(
        "SELECT bdm_code, name, territory FROM bdms ORDER BY bdm_code"
    ).fetchall()

    assignment = build_assignment(conn)
    outlet_to_bdm = assignment["outlet_to_bdm"]

    completed_rows = conn.execute(
        """
        SELECT bdm_code, outlet_code
        FROM field_visits
        WHERE status = 'completed' AND check_in_at >= ? AND check_in_at < ?
        ORDER BY check_in_at DESC, id DESC
        """,
        (start_utc, next_day_start_utc),
    ).fetchall()
    completed_outlets_by_bdm: Dict[str, List[str]] = defaultdict(list)
    for r in completed_rows:
        completed_outlets_by_bdm[r["bdm_code"]].append(r["outlet_code"])

    in_progress_rows = conn.execute(
        """
        SELECT bdm_code, outlet_code, check_in_at
        FROM field_visits
        WHERE status = 'in_progress'
        """
    ).fetchall()
    in_progress_count_by_bdm: Counter = Counter()
    in_progress_today_count_by_bdm: Counter = Counter()
    for r in in_progress_rows:
        code = r["bdm_code"]
        in_progress_count_by_bdm[code] += 1
        if start_utc <= (r["check_in_at"] or "") < next_day_start_utc:
            in_progress_today_count_by_bdm[code] += 1

    prio = compute_prioritisation(conn)["by_outlet"]

    bdm_items: List[Dict[str, Any]] = []
    for b in bdm_rows:
        code = b["bdm_code"]
        assigned_codes = assignment["by_bdm"].get(code, [])
        assigned_set = set(assigned_codes)
        today_outlets = completed_outlets_by_bdm.get(code, [])
        visited_today_codes = set(today_outlets)
        remaining = sum(1 for c in assigned_codes if c not in visited_today_codes)
        outside_assignment = sum(1 for c in today_outlets if c not in assigned_set)

        attention_counts = Counter(prio[c]["category"] for c in assigned_codes if c in prio)
        attention_total = sum(attention_counts.get(k, 0) for k in ATTENTION_CATEGORIES)

        bdm_items.append({
            "bdm_code": code,
            "name": b["name"],
            "territory": b["territory"],
            "assigned_outlets": len(assigned_codes),
            "completed_today": len(today_outlets),
            "in_progress": in_progress_count_by_bdm[code],
            "in_progress_started_today": in_progress_today_count_by_bdm[code],
            "remaining": remaining,
            "completed_outside_assignment": outside_assignment,
            "attention": attention_total,
            "attention_counts": {key: attention_counts.get(key, 0) for key in CATEGORY_ORDER},
        })

    overall_attention_counts = Counter(item["category"] for item in prio.values() if item.get("category"))
    summary = {
        "total_bdms": len(bdm_items),
        "assigned_outlets": sum(r["assigned_outlets"] for r in bdm_items),
        "completed_visits_today": sum(r["completed_today"] for r in bdm_items),
        "in_progress_visits": sum(r["in_progress"] for r in bdm_items),
        "in_progress_started_today": sum(r["in_progress_started_today"] for r in bdm_items),
        "remaining_assigned_outlets": sum(r["remaining"] for r in bdm_items),
        # All outlets needing attention across the company (equals sum of per-BDM attention when 0 unmapped).
        "attention_outlets": sum(overall_attention_counts.get(k, 0) for k in ATTENTION_CATEGORIES),
        "unmapped_outlets": len(assignment["unmapped"]),
        "total_outlets": len(prio),
    }

    return {
        "found": True,
        "local_date": local_date,
        "local_timezone": LOCAL_TZ_LABEL,
        "day_bounds_utc": {"start": start_utc, "end_exclusive": next_day_start_utc},
        "assignment": {
            "reliable": assignment["reliable"],
            "unmapped_outlet_count": len(assignment["unmapped"]),
            "basis": ASSIGNMENT_BASIS,
        },
        "summary": summary,
        "bdms": bdm_items,
        "attention": {
            "counts": {key: overall_attention_counts.get(key, 0) for key in CATEGORY_ORDER},
            "categories": [
                {"key": key, "label": CATEGORY_LABELS[key], "count": overall_attention_counts.get(key, 0)}
                for key in ATTENTION_CATEGORIES
            ],
            "note": (
                "Attention categories reuse the Phase 10 billing prioritisation rules "
                "(declining, inactive, never billed); active outlets are not counted as needing attention."
            ),
        },
    }
