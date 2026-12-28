"""Tests for Management Overview Dashboard (Phase 12)."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.dashboard_service import get_bdm_dashboard, get_management_dashboard
from app.db import connect, init_db
from app.main import (
    complete_field_visit,
    get_management_overview,
    get_outlet,
    list_outlets,
    update_field_visit,
)
from app.prioritisation import compute_prioritisation
from app.utils import normalize_town
from app.visit_service import get_checklist_template


# 12 real BDM codes and territories from bdms.csv.
BDM_FIXTURE = [
    ("BDM001", "Sundar R", "Chennai", "Madras"),
    ("BDM002", "Prakash M", "Madurai", "Mdu"),
    ("BDM003", "Vetri S", "Karur", "Karur"),
    ("BDM004", "Ashok Kumar", "Tirupur", "Tirupur"),
    ("BDM005", "Dhanush P", "Vellore", "Vellore"),
    ("BDM006", "Jegan R", "Thanjavur", "Tanjore"),
    ("BDM007", "Mohan Raj", "Dindigul", "Dindigul"),
    ("BDM008", "Sathya N", "Coimbatore", "CBE"),
    ("BDM009", "Gowtham S", "Trichy", "Tiruchirappalli"),
    ("BDM010", "Praveen K", "Tirunelveli", "Nellai"),
    ("BDM011", "Ilango M", "Erode", "Erode"),
    ("BDM012", "Yuvaraj S", "Salem", "Salem"),
]


def seed_fixture(db_path: Path, now_utc: datetime, active_bdm_count: int = 4) -> None:
    """Seed 12 BDMs (some with zero visits) and 4 outlets per BDM."""
    conn = connect(db_path)
    init_db(conn)
    start_utc = datetime.fromisoformat("2026-12-27T18:30:00+00:00")

    bdms = [(code, name, terr) for code, name, terr, _ in BDM_FIXTURE]
    conn.executemany("INSERT INTO bdms (bdm_code, name, territory) VALUES (?,?,?)", bdms)

    n = 0
    for idx, (bcode, _name, terr, raw_town) in enumerate(BDM_FIXTURE):
        for j in range(4):
            n += 1
            ocode = f"OA{n:04d}"
            town = terr if j % 2 == 0 else raw_town  # mix canonical and alias raw towns
            conn.execute(
                """INSERT INTO outlets (outlet_code, outlet_name, outlet_type, town_raw, town_normalized, status_raw, status_normalized)
                   VALUES (?,?,?,?,?,?,?)""",
                (ocode, f"Outlet {ocode}", "General Trade", town, normalize_town(town), "Active", "active"),
            )
            # Give 1 outlet per BDM recent positive billing so it is Active; others never_billed (attention).
            if j == 0:
                conn.execute(
                    "INSERT INTO monthly_billing (outlet_code, month_raw, month, units, value) VALUES (?,'2026-07','2026-07',10,1000)",
                    (ocode,),
                )

    # Activity only for the first `active_bdm_count` BDMs; remaining BDMs have zero visits.
    field_rows = []
    for i in range(active_bdm_count):
        bcode = BDM_FIXTURE[i][0]
        base_outlet_num = i * 4 + 1
        o_completed = f"OA{base_outlet_num:04d}"
        o_inprog = f"OA{base_outlet_num + 1:04d}"
        # Completed at 11:59:59 PM IST on local date (within window)
        field_rows.append((bcode, o_completed, "completed", "2026-12-28T18:29:59+00:00"))
        # Completed at 1:00 AM IST on local date (UTC date is previous day 2026-12-27)
        field_rows.append((bcode, o_completed, "completed", "2026-12-27T19:30:00+00:00"))
        # In-progress started at 1:30 AM IST on local date (UTC date previous day)
        field_rows.append((bcode, o_inprog, "in_progress", "2026-12-27T20:00:00+00:00"))

    # Boundary cases: exact next midnight IST (excluded from today) and 12:00:01 AM IST (belongs to next day)
    field_rows.append(("BDM001", "OA0003", "completed", "2026-12-28T18:30:00+00:00"))

    for bcode, ocode, status, check_in in field_rows:
        check_out = check_in if status == "completed" else None
        conn.execute(
            """INSERT INTO field_visits (outlet_code, bdm_code, status, check_in_at, check_out_at, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?)""",
            (ocode, bcode, status, check_in, check_out, check_in, check_in),
        )

    # Historical imported visits on the exact local date must never count.
    for i in range(5):
        conn.execute(
            """INSERT INTO visits (visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw, visit_date, check_in_time)
               VALUES (?,?,?,?,?,?,?)""",
            (f"V{i:05d}", "BDM001", "Sundar R", "OA0001", "Outlet OA0001", "2026-12-28", "11:00"),
        )
    conn.commit()
    conn.close()


class ManagementDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._prev_env = os.environ.get("OVM_DB_PATH")
        cls.db_path = Path(cls._tmp.name) / "mgmt.db"
        os.environ["OVM_DB_PATH"] = str(cls.db_path)
        # 2026-12-28 12:00 UTC = 17:30 IST on 2026-12-28
        cls.now_utc = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
        seed_fixture(cls.db_path, cls.now_utc, active_bdm_count=4)

    @classmethod
    def tearDownClass(cls):
        if cls._prev_env is None:
            os.environ.pop("OVM_DB_PATH", None)
        else:
            os.environ["OVM_DB_PATH"] = cls._prev_env
        cls._tmp.cleanup()

    def test_1_all_bdms_included_even_with_zero_visits(self):
        conn = connect(self.db_path)
        m = get_management_dashboard(conn, now_utc=self.now_utc)
        conn.close()
        self.assertEqual(m["summary"]["total_bdms"], 12)
        self.assertEqual([b["bdm_code"] for b in m["bdms"]], [b[0] for b in BDM_FIXTURE])
        zero_activity = [b for b in m["bdms"] if b["completed_today"] == 0 and b["in_progress"] == 0]
        self.assertEqual(len(zero_activity), 8)
        for row in zero_activity:
            self.assertEqual(row["assigned_outlets"], 4)
            self.assertEqual(row["remaining"], 4)
            self.assertEqual(row["attention"], 3)  # 3 never_billed + 1 active
            self.assertEqual(row["attention_counts"]["never_billed"], 3)

    def test_2_totals_match_independent_sql(self):
        conn = connect(self.db_path)
        m = get_management_dashboard(conn, now_utc=self.now_utc)
        local_date = m["local_date"]
        self.assertEqual(local_date, "2026-12-28")
        start_utc, end_utc = m["day_bounds_utc"]["start"], m["day_bounds_utc"]["end_exclusive"]
        self.assertEqual(start_utc, "2026-12-27T18:30:00+00:00")
        self.assertEqual(end_utc, "2026-12-28T18:30:00+00:00")

        # Independent SQL queries (not using service helpers)
        sql_completed = conn.execute(
            "SELECT COUNT(*) FROM field_visits WHERE status='completed' AND check_in_at >= ? AND check_in_at < ?",
            (start_utc, end_utc),
        ).fetchone()[0]
        sql_inprog = conn.execute("SELECT COUNT(*) FROM field_visits WHERE status='in_progress'").fetchone()[0]
        sql_bdms = conn.execute("SELECT COUNT(*) FROM bdms").fetchone()[0]
        sql_outlets = conn.execute("SELECT COUNT(*) FROM outlets").fetchone()[0]

        s = m["summary"]
        self.assertEqual(s["total_bdms"], sql_bdms)
        self.assertEqual(s["completed_visits_today"], sql_completed)
        # Completed expected = 4 BDMs * 2 completed = 8 (boundary 18:30:00 and midnight excluded)
        self.assertEqual(s["completed_visits_today"], 8)
        self.assertEqual(s["in_progress_visits"], sql_inprog)
        self.assertEqual(s["in_progress_visits"], 4)
        self.assertEqual(s["in_progress_started_today"], 4)  # all 4 started 01:30 IST today
        self.assertEqual(s["assigned_outlets"], sql_outlets)
        # Each active BDM completed 2 visits to the same outlet (1 distinct outlet visited) -> remaining = 4-1 = 3
        self.assertEqual(s["remaining_assigned_outlets"], 4 * 3 + 8 * 4)
        self.assertEqual(s["attention_outlets"], 12 * 3)  # 3 never_billed per BDM
        ac = m["attention"]["counts"]
        self.assertEqual(s["attention_outlets"], ac["declining"] + ac["inactive"] + ac["never_billed"])
        conn.close()

    def test_3_individual_rows_match_bdm_dashboard(self):
        conn = connect(self.db_path)
        m = get_management_dashboard(conn, now_utc=self.now_utc)
        for row in m["bdms"]:
            d = get_bdm_dashboard(conn, row["bdm_code"], now_utc=self.now_utc)
            self.assertTrue(d["found"])
            self.assertEqual(row["assigned_outlets"], d["overview"]["assigned_outlet_count"], row["bdm_code"])
            self.assertEqual(row["completed_today"], d["today"]["completed_visits"], row["bdm_code"])
            self.assertEqual(row["in_progress"], d["today"]["in_progress_visits"], row["bdm_code"])
            self.assertEqual(row["in_progress_started_today"], d["today"]["in_progress_started_today"], row["bdm_code"])
            self.assertEqual(row["remaining"], d["today"]["remaining_assigned_outlets"], row["bdm_code"])
            self.assertEqual(row["completed_outside_assignment"], d["today"]["completed_outside_assignment"], row["bdm_code"])
            self.assertEqual(row["attention_counts"], d["attention"]["counts"], row["bdm_code"])
        # Summary completed/in-progress equal sums of individual BDM dashboard values.
        self.assertEqual(m["summary"]["completed_visits_today"], sum(get_bdm_dashboard(conn, b[0], now_utc=self.now_utc)["today"]["completed_visits"] for b in BDM_FIXTURE))
        conn.close()

    def test_4_5_6_completed_in_progress_separated_ist_bounds_and_no_historical(self):
        conn = connect(self.db_path)
        m = get_management_dashboard(conn, now_utc=self.now_utc)
        # Historical visits table has 5 rows today, none counted.
        hist_count = conn.execute("SELECT COUNT(*) FROM visits WHERE visit_date='2026-12-28'").fetchone()[0]
        self.assertEqual(hist_count, 5)
        self.assertEqual(m["summary"]["completed_visits_today"], 8)
        # In-progress 4 visits are separate from completed 8; remaining excludes only completed distinct outlets (4*3 + 8*4 = 44).
        self.assertEqual(m["summary"]["in_progress_visits"], 4)
        self.assertEqual(m["summary"]["remaining_assigned_outlets"], 44)
        # Cross-midnight check: at 18:29 UTC it is still 2026-12-28 IST; at 18:30 UTC it is 2026-12-29 IST.
        m_before = get_management_dashboard(conn, now_utc=datetime(2026, 12, 28, 18, 29, tzinfo=timezone.utc))
        m_after = get_management_dashboard(conn, now_utc=datetime(2026, 12, 28, 18, 30, tzinfo=timezone.utc))
        self.assertEqual(m_before["local_date"], "2026-12-28")
        self.assertEqual(m_before["summary"]["completed_visits_today"], 8)  # excludes 18:30:00 boundary
        self.assertEqual(m_after["local_date"], "2026-12-29")
        self.assertEqual(m_after["summary"]["completed_visits_today"], 1)  # only the 18:30:00 visit
        self.assertEqual(m_after["summary"]["in_progress_visits"], 4)  # in-progress still active
        self.assertEqual(m_after["summary"]["in_progress_started_today"], 0)
        conn.close()

    def test_7_attention_counts_match_prioritisation_and_outlet_bdm_mapping(self):
        conn = connect(self.db_path)
        m = get_management_dashboard(conn, now_utc=self.now_utc)
        prio = compute_prioritisation(conn)["by_outlet"]
        expected = {
            k: sum(1 for v in prio.values() if v["category"] == k)
            for k in ("declining", "inactive", "never_billed", "active")
        }
        self.assertEqual(m["attention"]["counts"], expected)
        self.assertEqual([c["key"] for c in m["attention"]["categories"]], ["declining", "inactive", "never_billed"])
        conn.close()

        # /outlets items expose responsible BDM code and name for management follow-through.
        res = list_outlets(q=None, town=None, outlet_type=None, status=None, priority="never_billed", assigned_bdm="BDM001", limit=50, offset=0)
        self.assertEqual(res["total"], 3)
        for item in res["items"]:
            self.assertEqual(item["assigned_bdm_code"], "BDM001")
            self.assertEqual(item["assigned_bdm_name"], "Sundar R")
            self.assertEqual(item["priority"]["category"], "never_billed")
            det = get_outlet(item["outlet_code"])
            self.assertEqual(det["outlet_code"], item["outlet_code"])

    def test_no_n_plus_1_query_count_constant(self):
        conn = connect(self.db_path)
        statements = []
        conn.set_trace_callback(statements.append)
        get_management_dashboard(conn, now_utc=self.now_utc)
        conn.set_trace_callback(None)
        conn.close()
        sql_statements = [s for s in statements if s.strip().upper().startswith("SELECT")]
        self.assertLessEqual(len(sql_statements), 12, f"Too many SQL queries: {len(sql_statements)}\n" + "\n".join(sql_statements))

    def test_8_route_and_9_active_visit_continuation_updates_metrics(self):
        # Route handler returns matching structure (uses current wall clock; just verify structure and BDM consistency).
        via_route = get_management_overview()
        self.assertTrue(via_route["found"])
        self.assertEqual(via_route["summary"]["total_bdms"], 12)
        self.assertEqual(len(via_route["bdms"]), 12)

        # Independent isolated DB to test active visit continuation without mutating shared fixture counts.
        tmp2 = tempfile.TemporaryDirectory()
        db2 = Path(tmp2.name) / "mgmt2.db"
        prev = os.environ.get("OVM_DB_PATH")
        try:
            os.environ["OVM_DB_PATH"] = str(db2)
            seed_fixture(db2, self.now_utc, active_bdm_count=1)
            bdm1_before = get_management_overview()
            conn = connect(db2)
            now_real = datetime.now(timezone.utc)
            m_before = get_management_dashboard(conn, now_utc=now_real)
            bdm1_row_before = next(r for r in m_before["bdms"] if r["bdm_code"] == "BDM001")
            self.assertEqual(bdm1_row_before["in_progress"], 1)
            self.assertIsNotNone(bdm1_before)

            # Find the existing in-progress visit for BDM001 and continue/complete it now (within local day).
            row = conn.execute("SELECT id, check_in_at FROM field_visits WHERE bdm_code='BDM001' AND status='in_progress'").fetchone()
            vid = row["id"]
            # Force check-in into current IST day so completing it lands in today's window regardless of real clock.
            now_iso = now_real.replace(microsecond=0).isoformat()
            conn.execute("UPDATE field_visits SET check_in_at=? WHERE id=?", (now_iso, vid))
            conn.commit()

            template = get_checklist_template("General Trade")
            payload = {
                "main_issue": "Mgmt test",
                "agreed_action": "Follow up",
                "checklist": [{"item_key": t["key"], "response": "completed"} for t in template],
            }
            update_field_visit(vid, payload)
            complete_field_visit(vid, payload)

            m_after = get_management_dashboard(conn, now_utc=now_real)
            bdm1_row_after = next(r for r in m_after["bdms"] if r["bdm_code"] == "BDM001")
            self.assertEqual(bdm1_row_after["in_progress"], bdm1_row_before["in_progress"] - 1)
            self.assertEqual(bdm1_row_after["completed_today"], bdm1_row_before["completed_today"] + 1)
            self.assertEqual(bdm1_row_after["remaining"], bdm1_row_before["remaining"] - 1)
            conn.close()
        finally:
            if prev is None:
                os.environ.pop("OVM_DB_PATH", None)
            else:
                os.environ["OVM_DB_PATH"] = prev
            tmp2.cleanup()


if __name__ == "__main__":
    unittest.main()
