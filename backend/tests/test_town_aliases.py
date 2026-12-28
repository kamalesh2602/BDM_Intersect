"""Tests for Tamil Nadu town alias normalization (Phase 11.2)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from app.dashboard_service import get_bdm_dashboard
from app.db import connect, init_db
from app.main import (
    _canonical_town_key,
    canonical_town_display,
    complete_field_visit,
    get_dashboard,
    get_field_visit,
    get_outlet,
    get_outlet_filters,
    list_outlets,
    start_field_visit,
    update_field_visit,
)
from app.prioritisation import compute_prioritisation
from app.utils import normalize_town
from app.visit_service import get_checklist_template


EXPECTED_GROUPS = {
    "Coimbatore": {
        "variants": ["CBE", "cbe", "Cbe", "Coimbatore", "coimbatore", "COIMBATORE"],
        "canonical_key": "coimbatore",
    },
    "Trichy": {
        "variants": ["Tiruchirapalli", "tiruchirapalli", "Tiruchirappalli", "tiruchirappalli", "Trichy", "trichy", "TRICHY"],
        "canonical_key": "trichy",
    },
    "Chennai": {
        "variants": ["Madras", "madras", "MADRAS", "Chennai", "chennai", "CHENNAI"],
        "canonical_key": "chennai",
    },
    "Thanjavur": {
        "variants": ["Tanjore", "tanjore", "TANJORE", "Thanjavur", "thanjavur", "THANJAVUR"],
        "canonical_key": "thanjavur",
    },
}


def seed_fixture(db_path: Path) -> None:
    conn = connect(db_path)
    init_db(conn)
    bdms = [
        ("BDM001", "Sundar R", "Chennai"),
        ("BDM006", "Jegan R", "Thanjavur"),
        ("BDM008", "Sathya N", "Coimbatore"),
        ("BDM009", "Gowtham S", "Trichy"),
    ]
    conn.executemany("INSERT INTO bdms (bdm_code, name, territory) VALUES (?,?,?)", bdms)

    outlets = [
        # code, name, type, town_raw, status
        ("OA0001", "Madras Traders", "General Trade", "Madras", "ACTIVE"),
        ("OA0002", "Chennai Mobiles", "Mobile Specialist", "Chennai", "Active"),
        ("OA0003", "Chennai Silks", "Multi-Yard", "CHENNAI", "Active"),
        ("OA0004", "Chennai Mart", "General Trade", "  chennai  ", "Inactive"),
        ("OA0010", "CBE Mobiles", "Mobile Specialist", "CBE", "ACTIVE"),
        ("OA0011", "Coimbatore Cell", "Mobile Specialist", "Coimbatore", "Active"),
        ("OA0012", "Kovai Digital", "General Trade", "COIMBATORE", "Dormant"),
        ("OA0013", "Cbe Telecom", "General Trade", "cbe", "Hold"),
        ("OA0020", "Single P Store", "General Trade", "Tiruchirapalli", "Active"),
        ("OA0021", "Rockfort Mobiles", "Mobile Specialist", "Tiruchirappalli", "ACTIVE"),
        ("OA0022", "Trichy Traders", "General Trade", "Trichy", "Active"),
        ("OA0023", "Trichy Mart", "Multi-Yard", "trichy", "Inactive"),
        ("OA0030", "Tanjore Arts", "General Trade", "Tanjore", "Active"),
        ("OA0031", "Thanjavur Mobiles", "Mobile Specialist", "Thanjavur", "ACTIVE"),
        ("OA0032", "Delta Traders", "Multi-Yard", "THANJAVUR", "Hold"),
        ("OA0040", "Madurai Meenakshi", "General Trade", "Madurai", "Active"),
        ("OA0041", "Mdu Telecom", "Mobile Specialist", "Mdu", "Active"),
        ("OA0042", "Tirupur Knits", "General Trade", "Tirupur", "Active"),
    ]
    for code, name, otype, town_raw, status in outlets:
        conn.execute(
            """INSERT INTO outlets (outlet_code, outlet_name, outlet_type, town_raw, town_normalized, status_raw, status_normalized)
               VALUES (?,?,?,?,?,?,?)""",
            (code, name, otype, town_raw, normalize_town(town_raw), status, normalize_town(status)),
        )
    # Historical imported visit (must remain untouched and excluded from today's metrics).
    conn.execute(
        """INSERT INTO visits (visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw, visit_date, check_in_time)
           VALUES ('V001','BDM001','Sundar R','OA0001','Madras Traders','2026-05-10','10:00')"""
    )
    # One recent billing record so priority filter has both active and never_billed groups.
    conn.execute(
        "INSERT INTO monthly_billing (outlet_code, month_raw, month, units, value) VALUES ('OA0002','2026-07','2026-07',20,50000)"
    )
    conn.commit()
    conn.close()


def list_by_town(town=None, **kwargs):
    params = dict(q=None, town=town, outlet_type=None, status=None, priority=None, assigned_bdm=None, limit=200, offset=0)
    params.update(kwargs)
    return list_outlets(**params)


class TownAliasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._prev_env = os.environ.get("OVM_DB_PATH")
        cls.db_path = Path(cls._tmp.name) / "test.db"
        os.environ["OVM_DB_PATH"] = str(cls.db_path)
        seed_fixture(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        if cls._prev_env is None:
            os.environ.pop("OVM_DB_PATH", None)
        else:
            os.environ["OVM_DB_PATH"] = cls._prev_env
        cls._tmp.cleanup()

    def test_1_canonical_resolution_case_and_whitespace(self):
        for canonical, spec in EXPECTED_GROUPS.items():
            for variant in spec["variants"] + [f"  {v}  " for v in spec["variants"]] + [f"\t{v}\n" for v in spec["variants"]]:
                self.assertEqual(_canonical_town_key(variant), spec["canonical_key"], variant)
                self.assertEqual(canonical_town_display(variant), canonical, variant)

    def test_2_3_4_5_filter_by_canonical_or_alias_returns_all_variants(self):
        conn = connect(self.db_path)
        rows_by_raw = {}
        for r in conn.execute("SELECT outlet_code, town_raw FROM outlets"):
            rows_by_raw.setdefault(r["town_raw"], []).append(r["outlet_code"])
        conn.close()

        for canonical, spec in EXPECTED_GROUPS.items():
            variants_lower = {v.lower() for v in spec["variants"]}
            expected_codes = sorted(
                code for raw, codes in rows_by_raw.items() if raw.strip().lower() in variants_lower for code in codes
            )
            # Query by canonical label, canonical key, and every original alias spelling (with extra whitespace).
            queries = [canonical, spec["canonical_key"], f"  {canonical.upper()}  "] + spec["variants"]
            for q in queries:
                res = list_by_town(town=q)
                codes = sorted(i["outlet_code"] for i in res["items"])
                self.assertEqual(codes, expected_codes, f"town filter {q!r} mismatch")
                self.assertEqual(res["total"], len(expected_codes))
                for item in res["items"]:
                    self.assertEqual(item["town_canonical"], canonical)
                    # Raw value from DB preserved on the response object.
                    conn = connect(self.db_path)
                    db_raw = conn.execute("SELECT town_raw FROM outlets WHERE outlet_code=?", (item["outlet_code"],)).fetchone()[0]
                    conn.close()
                    self.assertEqual(item["town_raw"], db_raw)

    def test_6_dropdown_has_only_canonical_names_without_duplicates(self):
        meta = get_outlet_filters()
        towns = meta["towns"]
        labels = [o["label"] for o in meta["town_options"]]
        keys = [o["key"] for o in meta["town_options"]]
        self.assertEqual(towns, labels)
        self.assertEqual(len(towns), len(set(towns)), f"Duplicate town labels: {towns}")
        self.assertEqual(len(keys), len(set(keys)), f"Duplicate town keys: {keys}")
        for label in EXPECTED_GROUPS:
            self.assertEqual(towns.count(label), 1)
        for forbidden in ["CBE", "Cbe", "cbe", "Madras", "madras", "Tanjore", "tanjore", "Tiruchirappalli", "Tiruchirapalli"]:
            self.assertNotIn(forbidden, towns)

        # Option counts must match the number of outlets returned by selecting that option.
        total_count_sum = 0
        for opt in meta["town_options"]:
            res = list_by_town(town=opt["key"])
            self.assertEqual(res["total"], opt["count"], f"Count mismatch for {opt}")
            total_count_sum += opt["count"]
        self.assertEqual(total_count_sum, list_by_town()["total"])

    def test_7_existing_filters_and_search_still_work(self):
        self.assertEqual(list_by_town()["total"], 18)
        self.assertEqual(list_by_town(town="   ")["total"], 18)
        # Existing Phase 8 aliases unchanged
        self.assertEqual(sorted(i["outlet_code"] for i in list_by_town(town="Madurai")["items"]), ["OA0040", "OA0041"])
        self.assertEqual(sorted(i["outlet_code"] for i in list_by_town(town="Mdu")["items"]), ["OA0040", "OA0041"])
        self.assertEqual(list_by_town(town="Tirupur")["total"], list_by_town(town="Tiruppur")["total"])

        # Combined town + type + status filters
        res = list_by_town(town="Coimbatore", outlet_type="mobile specialist", status="active")
        self.assertEqual(sorted(i["outlet_code"] for i in res["items"]), ["OA0010", "OA0011"])

        # Search by outlet code/name (case-insensitive) combined with canonical town filter.
        res_code = list_by_town(town="Chennai", q="oa0001")
        self.assertEqual([i["outlet_code"] for i in res_code["items"]], ["OA0001"])
        res_name = list_by_town(town="Chennai", q="silks")
        self.assertEqual([i["outlet_code"] for i in res_name["items"]], ["OA0003"])  # stored town CHENNAI
        # Search works regardless of original town spelling: filtering by raw alias also finds it.
        self.assertEqual(list_by_town(town="Madras", q="silks")["items"][0]["outlet_code"], "OA0003")

        # Priority and assigned_bdm filters still work alongside town filter.
        conn = connect(self.db_path)
        prio = compute_prioritisation(conn)["by_outlet"]
        conn.close()
        active_total = sum(1 for v in prio.values() if v["category"] == "active")
        self.assertEqual(list_by_town(priority="active")["total"], active_total)
        assigned_chennai = list_by_town(assigned_bdm="BDM001")["total"]
        self.assertEqual(assigned_chennai, list_by_town(town="Chennai")["total"])

        # Detail endpoint exposes canonical town and preserves town_raw.
        detail = get_outlet("OA0001")
        self.assertEqual(detail["town_raw"], "Madras")
        self.assertEqual(detail["town_canonical"], "Chennai")

    def test_8_dashboard_metrics_and_visit_workflow_unaffected(self):
        conn = connect(self.db_path)
        direct = get_bdm_dashboard(conn, "BDM001")
        via_route = get_dashboard(bdm_code="BDM001")
        self.assertEqual(direct["overview"], via_route["overview"])
        self.assertEqual(direct["today"], via_route["today"])
        self.assertEqual(direct["attention"]["counts"], via_route["attention"]["counts"])
        self.assertEqual(via_route["overview"]["assigned_outlet_count"], 4)  # OA0001..OA0004 incl. Madras
        self.assertEqual(via_route["today"]["completed_visits"], 0)
        self.assertEqual(via_route["today"]["in_progress_visits"], 0)
        self.assertEqual(via_route["today"]["remaining_assigned_outlets"], 4)
        for ex in via_route["attention"]["examples"]:
            self.assertIn("town_canonical", ex)
            self.assertEqual(ex["town_canonical"], canonical_town_display(ex["town_raw"]))
        visits_before = conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
        conn.close()

        # Full visit workflow on an outlet whose raw town is an alias (Madras -> Chennai).
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        self.assertEqual(v["status"], "in_progress")
        mid = get_dashboard(bdm_code="BDM001")
        self.assertEqual(mid["today"]["completed_visits"], 0)
        self.assertEqual(mid["today"]["in_progress_visits"], 1)
        self.assertEqual(mid["today"]["remaining_assigned_outlets"], 4)  # in-progress does not reduce remaining

        template = get_checklist_template("General Trade")
        checklist = [{"item_key": t["key"], "response": "completed"} for t in template]
        payload = {
            "main_issue": "Test issue",
            "agreed_action": "Test action",
            "payment_collected": 100,
            "checklist": checklist,
        }
        saved = update_field_visit(vid, payload)
        self.assertEqual(saved["main_issue"], "Test issue")
        self.assertEqual(len(saved["checklist"]), len(template))

        done = complete_field_visit(vid, payload)
        self.assertEqual(done["status"], "completed")
        fetched = get_field_visit(vid)
        self.assertEqual(fetched["status"], "completed")
        self.assertEqual(len(fetched["checklist"]), len(template))

        after = get_dashboard(bdm_code="BDM001")
        self.assertEqual(after["today"]["completed_visits"], 1)
        self.assertEqual(after["today"]["in_progress_visits"], 0)
        self.assertEqual(after["today"]["remaining_assigned_outlets"], 3)

        # Detail visit history endpoints remain intact and historical visits table untouched.
        conn = connect(self.db_path)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0], visits_before)
        self.assertEqual(conn.execute("SELECT town_raw FROM outlets WHERE outlet_code='OA0001'").fetchone()[0], "Madras")
        conn.close()


if __name__ == "__main__":
    unittest.main()
