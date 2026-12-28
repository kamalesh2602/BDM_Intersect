"""Tests for Asia/Kolkata day boundaries in BDM dashboard metrics."""

from __future__ import annotations

import sqlite3
import unittest
from datetime import datetime, timezone

from app.dashboard_service import IST, get_bdm_dashboard, local_day_bounds_utc
from app.db import SCHEMA_SQL


def make_fixture() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute("INSERT INTO bdms (bdm_code, name, territory) VALUES ('BDM001','Sundar R','Chennai')")
    conn.execute("INSERT INTO bdms (bdm_code, name, territory) VALUES ('BDM002','Prakash M','Madurai')")
    for code, town in [
        ("OA0001", "Madras"),
        ("OA0002", "Chennai"),
        ("OA0003", "chennai"),
        ("OA0004", "CHENNAI"),
        ("OA0005", "Madurai"),
    ]:
        conn.execute(
            "INSERT INTO outlets (outlet_code, outlet_name, town_raw, town_normalized) VALUES (?,?,?,?)",
            (code, f"Outlet {code}", town, town.lower()),
        )
    # Historical imported visit on the IST local date must never count as today.
    conn.execute(
        """
        INSERT INTO visits (visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw, visit_date, check_in_time)
        VALUES ('V00001','BDM001','Sundar R','OA0001','Outlet OA0001','2026-12-28','23:45')
        """
    )
    field_rows = [
        # 11:59:59 PM IST on 2026-12-28
        (1, "OA0001", "BDM001", "completed", "2026-12-28T18:29:59+00:00"),
        # 12:00:00 AM IST on 2026-12-29 (exact next-day UTC boundary)
        (2, "OA0002", "BDM001", "completed", "2026-12-28T18:30:00+00:00"),
        # 1:00:00 AM IST on 2026-12-28 (UTC date is the previous day)
        (3, "OA0003", "BDM001", "completed", "2026-12-27T19:30:00+00:00"),
        # In-progress visit started early IST on 2026-12-28
        (4, "OA0004", "BDM001", "in_progress", "2026-12-27T20:00:00+00:00"),
        # Another BDM's completed visit within the same window
        (5, "OA0005", "BDM002", "completed", "2026-12-28T10:00:00+00:00"),
    ]
    for vid, outlet, bdm, status, check_in in field_rows:
        conn.execute(
            """
            INSERT INTO field_visits (id, outlet_code, bdm_code, status, check_in_at, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (vid, outlet, bdm, status, check_in, check_in, check_in),
        )
    conn.commit()
    return conn


class DashboardDateBoundaryTests(unittest.TestCase):
    def test_local_day_bounds_around_india_midnight(self):
        # 18:29 UTC = 23:59 IST on 2026-12-28
        before = local_day_bounds_utc(datetime(2026, 12, 28, 18, 29, 0, tzinfo=timezone.utc))
        self.assertEqual(before["local_date"], "2026-12-28")
        self.assertEqual(before["start_utc"], "2026-12-27T18:30:00+00:00")
        self.assertEqual(before["next_day_start_utc"], "2026-12-28T18:30:00+00:00")

        # 18:30 UTC = 00:00 IST on 2026-12-29
        after = local_day_bounds_utc(datetime(2026, 12, 28, 18, 30, 0, tzinfo=timezone.utc))
        self.assertEqual(after["local_date"], "2026-12-29")
        self.assertEqual(after["start_utc"], "2026-12-28T18:30:00+00:00")
        self.assertEqual(after["next_day_start_utc"], "2026-12-29T18:30:00+00:00")
        self.assertEqual(str(IST.utcoffset(datetime.now(IST))), "5:30:00", "IST offset must stay fixed +05:30")

    def test_11_59_pm_ist_and_1_am_ist_belong_to_same_local_date(self):
        conn = make_fixture()
        d = get_bdm_dashboard(conn, "BDM001", now_utc=datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc))
        self.assertTrue(d["found"])
        self.assertEqual(d["local_date"], "2026-12-28")
        self.assertEqual(d["local_timezone"], "Asia/Kolkata")
        self.assertEqual(d["day_bounds_utc"], {
            "start": "2026-12-27T18:30:00+00:00",
            "end_exclusive": "2026-12-28T18:30:00+00:00",
        })
        self.assertEqual(d["overview"]["assigned_outlet_count"], 4)
        self.assertEqual(d["today"]["completed_visits"], 2)
        self.assertEqual({v["id"] for v in d["today"]["completed"]}, {1, 3})
        self.assertEqual(d["today"]["in_progress_visits"], 1)
        self.assertEqual(d["today"]["in_progress_started_today"], 1)
        self.assertEqual({v["id"] for v in d["today"]["in_progress"]}, {4})
        self.assertEqual(d["today"]["remaining_assigned_outlets"], 2)
        # Historical imported visits are excluded from today's field visits.
        self.assertNotIn("V00001", [v.get("visit_id") for v in d["today"]["completed"]])
        conn.close()

    def test_12_am_ist_belongs_to_next_local_date(self):
        conn = make_fixture()
        d = get_bdm_dashboard(conn, "BDM001", now_utc=datetime(2026, 12, 28, 19, 0, tzinfo=timezone.utc))
        self.assertEqual(d["local_date"], "2026-12-29")
        self.assertEqual(d["day_bounds_utc"], {
            "start": "2026-12-28T18:30:00+00:00",
            "end_exclusive": "2026-12-29T18:30:00+00:00",
        })
        self.assertEqual(d["today"]["completed_visits"], 1)
        self.assertEqual({v["id"] for v in d["today"]["completed"]}, {2})
        self.assertEqual(d["today"]["in_progress_visits"], 1)
        self.assertEqual(d["today"]["in_progress_started_today"], 0)
        self.assertFalse(d["today"]["in_progress"][0]["started_today"])
        self.assertEqual(d["today"]["remaining_assigned_outlets"], 3)
        conn.close()

    def test_1_am_ist_not_counted_under_previous_local_date(self):
        conn = make_fixture()
        # 20:00 UTC on 2026-12-27 = 01:30 IST on 2026-12-28
        d = get_bdm_dashboard(conn, "BDM001", now_utc=datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc))
        self.assertEqual(d["local_date"], "2026-12-28")
        self.assertEqual(d["today"]["completed_visits"], 2)
        self.assertIn(3, [v["id"] for v in d["today"]["completed"]])
        self.assertEqual(d["today"]["remaining_assigned_outlets"], 2)
        conn.close()


if __name__ == "__main__":
    unittest.main()
