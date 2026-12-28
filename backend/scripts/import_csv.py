from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import connect, init_db
from app.utils import (
    clean_str,
    normalize_credit_days,
    normalize_phone,
    normalize_status,
    normalize_town,
    parse_date,
    parse_int,
    parse_month,
    parse_time,
    parse_float,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader), reader.fieldnames or []


def ensure_import_runs_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS import_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ran_at TEXT NOT NULL,
            db_path TEXT NOT NULL,
            summary_json TEXT NOT NULL
        )
        """
    )
    conn.commit()


def record_run(conn: sqlite3.Connection, db_path: Path, summary: Dict[str, Any]) -> None:
    ensure_import_runs_table(conn)
    conn.execute(
        "INSERT INTO import_runs (ran_at, db_path, summary_json) VALUES (?, ?, ?)",
        (now_iso(), str(db_path), json.dumps(summary, ensure_ascii=False)),
    )
    conn.commit()


def import_bdms(conn: sqlite3.Connection, path: Path) -> Dict[str, Any]:
    rows, cols = read_csv(path)
    stats = {
        "file": str(path),
        "rows_in_file": len(rows),
        "columns": cols,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "issues": [],
    }
    seen_codes: Counter[str] = Counter()
    for i, row in enumerate(rows, start=2):
        code = clean_str(row.get("BDM Code"))
        if not code:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_bdm_code", "detail": "BDM Code is missing; row skipped"})
            continue
        seen_codes[code] += 1
        if seen_codes[code] > 1:
            stats["issues"].append({"row": i, "type": "duplicate_bdm_code_in_file", "detail": f"Duplicate BDM Code {code} in file; later row used as update"})
        joined_raw = clean_str(row.get("Joined"))
        joined_iso, joined_fmt = parse_date(joined_raw)
        if joined_raw and not joined_iso:
            stats["issues"].append({"row": i, "type": "unparsed_date", "field": "Joined", "value": joined_raw})
        phone_raw = clean_str(row.get("Phone"))
        payload = {
            "bdm_code": code,
            "name": clean_str(row.get("Name")) or "",
            "territory": clean_str(row.get("Territory")),
            "phone_raw": phone_raw,
            "phone_normalized": normalize_phone(phone_raw),
            "joined_raw": joined_raw,
            "joined_date": joined_iso,
            "source_row_number": i,
            "updated_at": now_iso(),
        }
        existing = conn.execute("SELECT bdm_code FROM bdms WHERE bdm_code = ?", (code,)).fetchone()
        conn.execute(
            """
            INSERT INTO bdms (bdm_code, name, territory, phone_raw, phone_normalized, joined_raw, joined_date, source_row_number, updated_at)
            VALUES (:bdm_code, :name, :territory, :phone_raw, :phone_normalized, :joined_raw, :joined_date, :source_row_number, :updated_at)
            ON CONFLICT(bdm_code) DO UPDATE SET
                name=excluded.name,
                territory=excluded.territory,
                phone_raw=excluded.phone_raw,
                phone_normalized=excluded.phone_normalized,
                joined_raw=excluded.joined_raw,
                joined_date=excluded.joined_date,
                source_row_number=excluded.source_row_number,
                updated_at=excluded.updated_at
            """,
            payload,
        )
        stats["updated" if existing else "inserted"] += 1
    conn.commit()
    return stats


def import_outlets(conn: sqlite3.Connection, path: Path) -> Dict[str, Any]:
    rows, cols = read_csv(path)
    stats = {
        "file": str(path),
        "rows_in_file": len(rows),
        "columns": cols,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "issues": [],
    }
    seen_codes: Counter[str] = Counter()
    for i, row in enumerate(rows, start=2):
        code = clean_str(row.get("Outlet Code"))
        if not code:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_outlet_code", "detail": "Outlet Code is missing; row skipped"})
            continue
        seen_codes[code] += 1
        if seen_codes[code] > 1:
            stats["issues"].append({"row": i, "type": "duplicate_outlet_code_in_file", "detail": f"Duplicate Outlet Code {code} in file; later row used as update"})
        onboarded_raw = clean_str(row.get("Onboarded"))
        onboarded_iso, onboarded_fmt = parse_date(onboarded_raw)
        if onboarded_raw and not onboarded_iso:
            stats["issues"].append({"row": i, "type": "unparsed_date", "field": "Onboarded", "value": onboarded_raw, "outlet_code": code})
        lat_raw = clean_str(row.get("Latitude"))
        lon_raw = clean_str(row.get("Longitude"))
        lat = parse_float(lat_raw)
        lon = parse_float(lon_raw)
        if (lat_raw and lat is None) or (lon_raw and lon is None):
            stats["issues"].append({"row": i, "type": "invalid_latlong", "outlet_code": code, "latitude": lat_raw, "longitude": lon_raw})
        if (lat is None) != (lon is None):
            stats["issues"].append({"row": i, "type": "partial_latlong", "outlet_code": code, "latitude": lat_raw, "longitude": lon_raw})
        credit_raw, credit_num = normalize_credit_days(row.get("Credit Days"))
        status_raw = clean_str(row.get("Status"))
        payload = {
            "outlet_code": code,
            "outlet_name": clean_str(row.get("Outlet Name")),
            "outlet_type": clean_str(row.get("Type")),
            "town_raw": clean_str(row.get("Town")),
            "town_normalized": normalize_town(row.get("Town")),
            "owner_name": clean_str(row.get("Owner Name")),
            "phone_raw": clean_str(row.get("Phone")),
            "phone_normalized": normalize_phone(row.get("Phone")),
            "onboarded_raw": onboarded_raw,
            "onboarded_date": onboarded_iso,
            "credit_days_raw": credit_raw,
            "credit_days_numeric": credit_num,
            "latitude_raw": lat_raw,
            "longitude_raw": lon_raw,
            "latitude": lat,
            "longitude": lon,
            "status_raw": status_raw,
            "status_normalized": normalize_status(status_raw),
            "source_row_number": i,
            "updated_at": now_iso(),
        }
        existing = conn.execute("SELECT outlet_code FROM outlets WHERE outlet_code = ?", (code,)).fetchone()
        conn.execute(
            """
            INSERT INTO outlets (
                outlet_code, outlet_name, outlet_type, town_raw, town_normalized, owner_name,
                phone_raw, phone_normalized, onboarded_raw, onboarded_date, credit_days_raw,
                credit_days_numeric, latitude_raw, longitude_raw, latitude, longitude,
                status_raw, status_normalized, source_row_number, updated_at
            ) VALUES (
                :outlet_code, :outlet_name, :outlet_type, :town_raw, :town_normalized, :owner_name,
                :phone_raw, :phone_normalized, :onboarded_raw, :onboarded_date, :credit_days_raw,
                :credit_days_numeric, :latitude_raw, :longitude_raw, :latitude, :longitude,
                :status_raw, :status_normalized, :source_row_number, :updated_at
            )
            ON CONFLICT(outlet_code) DO UPDATE SET
                outlet_name=excluded.outlet_name,
                outlet_type=excluded.outlet_type,
                town_raw=excluded.town_raw,
                town_normalized=excluded.town_normalized,
                owner_name=excluded.owner_name,
                phone_raw=excluded.phone_raw,
                phone_normalized=excluded.phone_normalized,
                onboarded_raw=excluded.onboarded_raw,
                onboarded_date=excluded.onboarded_date,
                credit_days_raw=excluded.credit_days_raw,
                credit_days_numeric=excluded.credit_days_numeric,
                latitude_raw=excluded.latitude_raw,
                longitude_raw=excluded.longitude_raw,
                latitude=excluded.latitude,
                longitude=excluded.longitude,
                status_raw=excluded.status_raw,
                status_normalized=excluded.status_normalized,
                source_row_number=excluded.source_row_number,
                updated_at=excluded.updated_at
            """,
            payload,
        )
        stats["updated" if existing else "inserted"] += 1
    conn.commit()
    return stats


def import_billing(conn: sqlite3.Connection, path: Path) -> Dict[str, Any]:
    rows, cols = read_csv(path)
    stats = {
        "file": str(path),
        "rows_in_file": len(rows),
        "columns": cols,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "issues": [],
    }
    seen_keys: Counter[str] = Counter()
    for i, row in enumerate(rows, start=2):
        outlet_code = clean_str(row.get("Outlet Code"))
        month_raw = clean_str(row.get("Month"))
        month_norm, month_fmt = parse_month(month_raw)
        if not outlet_code:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_outlet_code", "detail": "Outlet Code missing; row skipped"})
            continue
        if not month_norm:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_or_unparsed_month", "outlet_code": outlet_code, "value": month_raw})
            continue
        outlet_exists = conn.execute("SELECT 1 FROM outlets WHERE outlet_code = ?", (outlet_code,)).fetchone()
        if not outlet_exists:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "unknown_outlet_code", "outlet_code": outlet_code, "month": month_norm})
            continue
        key = f"{outlet_code}|{month_norm}"
        seen_keys[key] += 1
        if seen_keys[key] > 1:
            stats["issues"].append({"row": i, "type": "duplicate_outlet_month_in_file", "outlet_code": outlet_code, "month": month_norm, "detail": "later row used as update"})
        units_raw = clean_str(row.get("Units"))
        value_raw = clean_str(row.get("Value"))
        units = parse_int(units_raw)
        value = parse_int(value_raw)
        # try float->int for numeric like 12345.0
        if units is None and units_raw is not None:
            f = parse_float(units_raw)
            if f is not None and f.is_integer():
                units = int(f)
        if value is None and value_raw is not None:
            f = parse_float(value_raw)
            if f is not None and f.is_integer():
                value = int(f)
        if units_raw is not None and units is None:
            stats["issues"].append({"row": i, "type": "invalid_units", "outlet_code": outlet_code, "month": month_norm, "value": units_raw})
        if value_raw is not None and value is None:
            stats["issues"].append({"row": i, "type": "invalid_value", "outlet_code": outlet_code, "month": month_norm, "value": value_raw})
        existing = conn.execute(
            "SELECT id FROM monthly_billing WHERE outlet_code = ? AND month = ?",
            (outlet_code, month_norm),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO monthly_billing (outlet_code, month_raw, month, units_raw, units, value_raw, value, source_row_number, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(outlet_code, month) DO UPDATE SET
                month_raw=excluded.month_raw,
                units_raw=excluded.units_raw,
                units=excluded.units,
                value_raw=excluded.value_raw,
                value=excluded.value,
                source_row_number=excluded.source_row_number,
                updated_at=excluded.updated_at
            """,
            (outlet_code, month_raw, month_norm, units_raw, units, value_raw, value, i, now_iso()),
        )
        stats["updated" if existing else "inserted"] += 1
    conn.commit()
    return stats


def import_visits(conn: sqlite3.Connection, path: Path) -> Dict[str, Any]:
    rows, cols = read_csv(path)
    stats = {
        "file": str(path),
        "rows_in_file": len(rows),
        "columns": cols,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "issues": [],
    }
    seen_ids: Counter[str] = Counter()
    for i, row in enumerate(rows, start=2):
        visit_id = clean_str(row.get("Visit ID"))
        bdm_code = clean_str(row.get("BDM Code"))
        outlet_code = clean_str(row.get("Outlet Code"))
        if not visit_id:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_visit_id", "detail": "Visit ID missing; row skipped"})
            continue
        if not bdm_code:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_bdm_code", "visit_id": visit_id})
            continue
        if not outlet_code:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "missing_outlet_code", "visit_id": visit_id})
            continue
        seen_ids[visit_id] += 1
        if seen_ids[visit_id] > 1:
            stats["issues"].append({"row": i, "type": "duplicate_visit_id_in_file", "visit_id": visit_id, "detail": "later row used as update"})
        bdm_exists = conn.execute("SELECT 1 FROM bdms WHERE bdm_code = ?", (bdm_code,)).fetchone()
        outlet_exists = conn.execute("SELECT 1 FROM outlets WHERE outlet_code = ?", (outlet_code,)).fetchone()
        if not bdm_exists:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "unknown_bdm_code", "visit_id": visit_id, "bdm_code": bdm_code})
            continue
        if not outlet_exists:
            stats["skipped"] += 1
            stats["issues"].append({"row": i, "type": "unknown_outlet_code", "visit_id": visit_id, "outlet_code": outlet_code})
            continue

        visit_date_raw = clean_str(row.get("Visit Date"))
        visit_date_iso, _ = parse_date(visit_date_raw)
        if visit_date_raw and not visit_date_iso:
            stats["issues"].append({"row": i, "type": "unparsed_date", "field": "Visit Date", "visit_id": visit_id, "value": visit_date_raw})
        check_in_raw = clean_str(row.get("Check In"))
        check_in_time, _ = parse_time(check_in_raw)
        if check_in_raw and not check_in_time:
            stats["issues"].append({"row": i, "type": "unparsed_time", "field": "Check In", "visit_id": visit_id, "value": check_in_raw})
        duration_raw = clean_str(row.get("Duration (mins)"))
        duration_mins = parse_int(duration_raw)
        if duration_raw is not None and duration_mins is None:
            f = parse_float(duration_raw)
            if f is not None and f.is_integer():
                duration_mins = int(f)
            else:
                stats["issues"].append({"row": i, "type": "invalid_duration", "visit_id": visit_id, "value": duration_raw})
        purpose_raw = clean_str(row.get("Purpose"))
        purpose_norm = purpose_raw.lower().strip() if purpose_raw else None
        # light normalization for obvious variants only
        if purpose_norm == "routine":
            purpose_norm = "routine visit"
        if purpose_norm == "followup":
            purpose_norm = "follow up"
        if purpose_norm:
            purpose_norm = " ".join(purpose_norm.split())

        existing = conn.execute("SELECT visit_id FROM visits WHERE visit_id = ?", (visit_id,)).fetchone()
        conn.execute(
            """
            INSERT INTO visits (
                visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw,
                visit_date_raw, visit_date, check_in_raw, check_in_time,
                duration_raw, duration_mins, purpose_raw, purpose_normalized,
                remarks, source_row_number, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(visit_id) DO UPDATE SET
                bdm_code=excluded.bdm_code,
                bdm_name_raw=excluded.bdm_name_raw,
                outlet_code=excluded.outlet_code,
                outlet_name_raw=excluded.outlet_name_raw,
                visit_date_raw=excluded.visit_date_raw,
                visit_date=excluded.visit_date,
                check_in_raw=excluded.check_in_raw,
                check_in_time=excluded.check_in_time,
                duration_raw=excluded.duration_raw,
                duration_mins=excluded.duration_mins,
                purpose_raw=excluded.purpose_raw,
                purpose_normalized=excluded.purpose_normalized,
                remarks=excluded.remarks,
                source_row_number=excluded.source_row_number,
                updated_at=excluded.updated_at
            """,
            (
                visit_id,
                bdm_code,
                clean_str(row.get("BDM Name")),
                outlet_code,
                clean_str(row.get("Outlet Name")),
                visit_date_raw,
                visit_date_iso,
                check_in_raw,
                check_in_time,
                duration_raw,
                duration_mins,
                purpose_raw,
                purpose_norm,
                clean_str(row.get("Remarks")),
                i,
                now_iso(),
            ),
        )
        stats["updated" if existing else "inserted"] += 1
    conn.commit()
    return stats


def build_summary(conn: sqlite3.Connection, parts: Dict[str, Any], db_path: Path) -> Dict[str, Any]:
    counts = {}
    for table in ["bdms", "outlets", "monthly_billing", "visits", "import_runs"]:
        try:
            counts[table] = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
        except Exception:
            counts[table] = None
    # lightweight data quality counts
    counts["outlets_missing_name"] = conn.execute("SELECT COUNT(*) c FROM outlets WHERE outlet_name IS NULL OR outlet_name = ''").fetchone()["c"]
    counts["outlets_missing_status"] = conn.execute("SELECT COUNT(*) c FROM outlets WHERE status_raw IS NULL OR status_raw = ''").fetchone()["c"]
    counts["visits_missing_duration"] = conn.execute("SELECT COUNT(*) c FROM visits WHERE duration_mins IS NULL").fetchone()["c"]
    counts["visits_missing_remarks"] = conn.execute("SELECT COUNT(*) c FROM visits WHERE remarks IS NULL OR remarks = ''").fetchone()["c"]
    counts["billing_distinct_outlets"] = conn.execute("SELECT COUNT(DISTINCT outlet_code) c FROM monthly_billing").fetchone()["c"]
    return {
        "ran_at": now_iso(),
        "db_path": str(db_path),
        "table_counts": counts,
        "imports": parts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Import OVM CSV data into SQLite.")
    parser.add_argument("--data-dir", default=str(Path(__file__).resolve().parents[2] / "data"))
    parser.add_argument("--db-path", default=str(Path(__file__).resolve().parents[1] / "outlet_visit_manager.db"))
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    db_path = Path(args.db_path)
    conn = connect(db_path)
    init_db(conn)
    ensure_import_runs_table(conn)

    parts = {}
    # Order matters for FKs
    parts["bdms"] = import_bdms(conn, data_dir / "bdms.csv")
    parts["outlets"] = import_outlets(conn, data_dir / "outlets.csv")
    parts["billing"] = import_billing(conn, data_dir / "billing-monthly.csv")
    parts["visits"] = import_visits(conn, data_dir / "visit-log.csv")

    summary = build_summary(conn, parts, db_path)
    record_run(conn, db_path, summary)

    # Save summary to file for review
    out_path = Path(__file__).resolve().parents[1] / "import_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # Print concise summary
    print(json.dumps({
        "db_path": str(db_path),
        "table_counts": summary["table_counts"],
        "imports": {
            k: {kk: vv for kk, vv in v.items() if kk != "issues"}
            for k, v in parts.items()
        },
        "issue_counts": {k: len(v["issues"]) for k, v in parts.items()},
        "summary_file": str(out_path),
    }, indent=2))

    # print a few issues per file
    for name, part in parts.items():
        issues = part["issues"]
        if issues:
            print(f"\n[{name}] showing up to 5 issues of {len(issues)}:")
            for issue in issues[:5]:
                print(" -", json.dumps(issue, ensure_ascii=False))

    conn.close()


if __name__ == "__main__":
    main()
