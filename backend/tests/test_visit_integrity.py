"""Phase 13: Visit data integrity, lifecycle, concurrency, and audit trail tests.

All tests run on isolated temporary SQLite databases (never on the live database or CSVs).
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from fastapi import HTTPException

from app.dashboard_service import IST, local_day_bounds_utc
from app.db import connect, init_db
from app.main import (
    app,
    complete_field_visit,
    get_dashboard,
    get_field_visit,
    get_field_visit_audit,
    get_management_overview,
    get_outlet_visits,
    list_outlet_field_visits,
    start_field_visit,
    update_field_visit,
)
from app.visit_integrity import immediate_transaction, insert_audit_event
from app.visit_service import get_checklist_template, parse_utc_iso, utc_now_iso

LIVE_DB_PATH = Path(__file__).resolve().parent.parent / "outlet_visit_manager.db"

SUCCESS_EVENT_TYPES = {
    "visit_started",
    "details_updated",
    "checklist_updated",
    "visit_completed",
}


def full_checklist(outlet_type: str = "General Trade", response: str = "completed") -> List[Dict[str, Any]]:
    return [
        {"item_key": t["key"], "response": response, "note": None}
        for t in get_checklist_template(outlet_type)
    ]


def complete_payload(outlet_type: str = "General Trade", **overrides: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "main_issue": "Owner reported slow movement of older models",
        "agreed_action": "Follow up on display replenishment next week",
        "payment_collected": 1500,
        "next_order_units": 3,
        "next_order_value": 45000,
        "remarks": "Discussed counter display",
        "checklist": full_checklist(outlet_type),
    }
    payload.update(overrides)
    return payload


def call_http(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Tuple[int, Any]:
    try:
        result = fn(*args, **kwargs)
        return 200, result
    except HTTPException as exc:
        return exc.status_code, exc.detail


def run_concurrently(workers: List[Callable[[], Any]]) -> List[Tuple[str, Any]]:
    """Run callables in threads released by a shared barrier; capture all outcomes."""
    n = len(workers)
    barrier = threading.Barrier(n, timeout=15)
    results: List[Tuple[str, Any]] = [None] * n  # type: ignore[list-item]
    lock = threading.Lock()

    def runner(idx: int, fn: Callable[[], Any]) -> None:
        try:
            barrier.wait(timeout=15)
            value = fn()
            outcome = ("ok", value)
        except HTTPException as exc:
            outcome = ("http_error", (exc.status_code, exc.detail))
        except Exception as exc:  # noqa: BLE001 - surfaced explicitly by assertions
            outcome = ("exception", f"{type(exc).__name__}: {exc}")
        with lock:
            results[idx] = outcome

    threads = [threading.Thread(target=runner, args=(i, fn), daemon=True) for i, fn in enumerate(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    alive = [t.is_alive() for t in threads if t.is_alive()]
    if alive:
        raise AssertionError(f"{len(alive)} worker threads did not finish within timeout")
    return results


class VisitIntegrityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase13.db"
        self.prev_env = os.environ.get("OVM_DB_PATH")
        os.environ["OVM_DB_PATH"] = str(self.db_path)

        conn = connect(self.db_path)
        init_db(conn)
        bdms = [
            ("BDM001", "Sundar R", "Chennai"),
            ("BDM002", "Prakash M", "Madurai"),
            ("BDM003", "Vetri S", "Karur"),
        ]
        conn.executemany("INSERT INTO bdms (bdm_code, name, territory) VALUES (?,?,?)", bdms)
        outlets = [
            ("OA0001", "Mobile Hub Anna Nagar", "General Trade", "Chennai", "chennai"),
            ("OA0002", "Smart Phone World", "Mobile Specialist", "Chennai", "chennai"),
            ("OA0003", "iStore Premium", "Premium Reseller", "Chennai", "chennai"),
            ("OA0004", "Multi Yard Traders", "Multi-Yard", "Chennai", "chennai"),
            ("OA0005", "Madurai Mobiles", "General Trade", "Madurai", "madurai"),
            ("OA0006", "Meenakshi Comms", "General Trade", "Madurai", "madurai"),
        ]
        conn.executemany(
            """INSERT INTO outlets (outlet_code, outlet_name, outlet_type, town_raw, town_normalized, status_raw, status_normalized)
               VALUES (?,?,?,?,?, 'Active', 'active')""",
            outlets,
        )
        # Imported historical visit row (must remain untouched and never count as field visit).
        conn.execute(
            """INSERT INTO visits (visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw, visit_date, check_in_time, purpose_normalized)
               VALUES ('V00001', 'BDM001', 'Sundar R', 'OA0001', 'Mobile Hub Anna Nagar', '2026-07-15', '10:00', 'Routine')"""
        )
        conn.commit()
        conn.close()

        # Warm up get_conn/init_db once so concurrent threads don't race initial DDL.
        warm = self.get_conn()
        warm.close()

    def tearDown(self) -> None:
        if self.prev_env is None:
            os.environ.pop("OVM_DB_PATH", None)
        else:
            os.environ["OVM_DB_PATH"] = self.prev_env
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def get_conn(self) -> sqlite3.Connection:
        conn = connect(self.db_path)
        init_db(conn)
        return conn

    def audit_rows(self, visit_id: int) -> List[Dict[str, Any]]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM visit_audit_log WHERE visit_id = ? ORDER BY id ASC", (visit_id,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def visit_row(self, visit_id: int) -> Dict[str, Any]:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT * FROM field_visits WHERE id = ?", (visit_id,)).fetchone()
            return dict(r) if r else {}
        finally:
            conn.close()

    def checklist_rows(self, visit_id: int) -> List[Dict[str, Any]]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM field_visit_checklist WHERE field_visit_id = ? ORDER BY sort_order ASC, id ASC",
                (visit_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def assert_no_success_events_after(self, visit_id: int, baseline_count: int) -> None:
        events = self.audit_rows(visit_id)[baseline_count:]
        bad = [e for e in events if e["event_type"] in SUCCESS_EVENT_TYPES]
        self.assertEqual(bad, [], f"Unexpected success audit events after failed operation: {bad}")

    # ------------------------------------------------------------------
    # 1. Single visit start
    # ------------------------------------------------------------------
    def test_01_single_start_creates_one_active_visit_and_start_audit(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        self.assertIsInstance(v["id"], int)
        self.assertEqual(v["status"], "in_progress")
        self.assertIsNone(v["check_out_at"])
        parse_utc_iso(v["check_in_at"])  # valid ISO-8601 UTC timestamp

        conn = connect(self.db_path)
        count = conn.execute(
            "SELECT COUNT(*) FROM field_visits WHERE outlet_code='OA0001' AND bdm_code='BDM001'"
        ).fetchone()[0]
        conn.close()
        self.assertEqual(count, 1)

        events = self.audit_rows(v["id"])
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual(e["event_type"], "visit_started")
        self.assertEqual(e["visit_id"], v["id"])
        self.assertEqual(e["outlet_code"], "OA0001")
        self.assertEqual(e["bdm_code"], "BDM001")
        self.assertIsNone(e["old_value"])
        self.assertEqual(e["new_value"], "in_progress")
        self.assertTrue(e["event_timestamp"])

    # ------------------------------------------------------------------
    # 2. Duplicate start rejected
    # ------------------------------------------------------------------
    def test_02_duplicate_start_rejected(self):
        v1 = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        status, detail = call_http(start_field_visit, {"outlet_code": "OA0001", "bdm_code": "BDM001"})
        self.assertEqual(status, 409)
        self.assertEqual(detail["active_visit_id"], v1["id"])
        # Failed duplicate start wrote no extra success audit events.
        self.assertEqual([e["event_type"] for e in self.audit_rows(v1["id"])], ["visit_started"])

        # Partial unique index scope preserved: same outlet different BDM or different outlet same BDM still allowed.
        v_other_bdm = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM002"})
        v_other_outlet = start_field_visit({"outlet_code": "OA0002", "bdm_code": "BDM001"})
        self.assertEqual(v_other_bdm["status"], "in_progress")
        self.assertEqual(v_other_outlet["status"], "in_progress")

        # Invalid references still rejected cleanly.
        self.assertEqual(call_http(start_field_visit, {"outlet_code": "NOPE", "bdm_code": "BDM001"})[0], 404)
        self.assertEqual(call_http(start_field_visit, {"outlet_code": "OA0003", "bdm_code": "NOPE"})[0], 404)

    # ------------------------------------------------------------------
    # 3. Concurrent duplicate starts
    # ------------------------------------------------------------------
    def test_03_concurrent_duplicate_starts_create_exactly_one_active_visit(self):
        n = 10
        results = run_concurrently([
            lambda: start_field_visit({"outlet_code": "OA0002", "bdm_code": "BDM001"})
            for _ in range(n)
        ])
        kinds = [r[0] for r in results]
        self.assertNotIn("exception", kinds, f"Unexpected thread exceptions: {results}")
        ok = [r[1] for r in results if r[0] == "ok"]
        conflicts = [r[1] for r in results if r[0] == "http_error"]
        self.assertEqual(len(ok), 1, f"Expected exactly 1 successful start, got {results}")
        self.assertEqual(len(conflicts), n - 1)
        self.assertTrue(all(c[0] == 409 for c in conflicts), f"Non-409 errors: {conflicts}")

        vid = ok[0]["id"]
        conn = connect(self.db_path)
        active_rows = conn.execute(
            "SELECT COUNT(*) FROM field_visits WHERE outlet_code='OA0002' AND bdm_code='BDM001' AND status='in_progress'"
        ).fetchone()[0]
        total_rows = conn.execute(
            "SELECT COUNT(*) FROM field_visits WHERE outlet_code='OA0002' AND bdm_code='BDM001'"
        ).fetchone()[0]
        conn.close()
        self.assertEqual(active_rows, 1)
        self.assertEqual(total_rows, 1)
        self.assertEqual([e["event_type"] for e in self.audit_rows(vid)], ["visit_started"])

    # ------------------------------------------------------------------
    # 4. Save in-progress details (and partial preservation)
    # ------------------------------------------------------------------
    def test_04_save_in_progress_details_preserved_and_audited(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        ci = v["check_in_at"]

        saved1 = update_field_visit(vid, {"main_issue": "Stock aging", "payment_collected": 2500, "remarks": "Discussed ageing SKUs"})
        self.assertEqual(saved1["main_issue"], "Stock aging")
        self.assertEqual(saved1["payment_collected"], 2500)
        self.assertEqual(saved1["status"], "in_progress")
        self.assertEqual(saved1["check_in_at"], ci)

        # Omitted optional fields must NOT be wiped to NULL on partial save.
        saved2 = update_field_visit(vid, {"remarks": "Owner asked to call before next visit"})
        self.assertEqual(saved2["main_issue"], "Stock aging")
        self.assertEqual(saved2["payment_collected"], 2500)
        self.assertEqual(saved2["remarks"], "Owner asked to call before next visit")
        self.assertEqual(saved2["check_in_at"], ci)

        # No-op identical save produces no spurious details_updated rows.
        count_before_noop = len(self.audit_rows(vid))
        update_field_visit(vid, {"main_issue": "Stock aging", "remarks": "Owner asked to call before next visit"})
        self.assertEqual(len(self.audit_rows(vid)), count_before_noop)

        events = self.audit_rows(vid)
        detail_events = [e for e in events if e["event_type"] == "details_updated"]
        self.assertTrue(detail_events)
        main_issue_ev = [e for e in detail_events if e["field_changed"] == "main_issue"]
        self.assertEqual(main_issue_ev[-1]["old_value"], None)
        self.assertEqual(main_issue_ev[-1]["new_value"], "Stock aging")

        # Read-only audit endpoint returns matching audit data.
        via_api = get_field_visit_audit(vid)
        self.assertEqual(via_api["count"], len(events))
        self.assertIn("not verified operator identity", via_api["note"])

    # ------------------------------------------------------------------
    # 5. Checklist saved (including partial item updates)
    # ------------------------------------------------------------------
    def test_05_checklist_saved_and_partial_updates_preserve_unrelated_items(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        keys = [t["key"] for t in get_checklist_template("General Trade")]

        saved = update_field_visit(
            vid,
            {"checklist": [
                {"item_key": keys[0], "response": "completed", "note": "Met owner"},
                {"item_key": keys[1], "response": "not_completed", "note": "Display units pending"},
            ]},
        )
        self.assertEqual(len(saved["checklist"]), 2)
        by_key = {c["item_key"]: c for c in saved["checklist"]}
        self.assertEqual(by_key[keys[0]]["response"], "completed")
        self.assertEqual(by_key[keys[1]]["note"], "Display units pending")

        # Update a different single item later: first two items must remain intact.
        saved2 = update_field_visit(
            vid, {"checklist": [{"item_key": keys[2], "response": "not_applicable"}]}
        )
        self.assertEqual(len(saved2["checklist"]), 3)
        by_key2 = {c["item_key"]: c for c in saved2["checklist"]}
        self.assertEqual(by_key2[keys[0]]["response"], "completed")
        self.assertEqual(by_key2[keys[1]]["note"], "Display units pending")
        self.assertEqual(by_key2[keys[2]]["response"], "not_applicable")

        ck_events = [e for e in self.audit_rows(vid) if e["event_type"] == "checklist_updated"]
        self.assertTrue(any(e["field_changed"] == f"checklist.{keys[1]}.note" and e["new_value"] == "Display units pending" for e in ck_events))

    # ------------------------------------------------------------------
    # 6. Invalid checklist item IDs / keys rejected
    # ------------------------------------------------------------------
    def test_06_invalid_checklist_ids_and_keys_rejected(self):
        v1 = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid1 = v1["id"]
        valid_keys = [t["key"] for t in get_checklist_template("General Trade")]
        update_field_visit(vid1, {"checklist": full_checklist("General Trade")})

        # Second visit's checklist rows to reference foreign IDs.
        v2 = start_field_visit({"outlet_code": "OA0005", "bdm_code": "BDM002"})
        vid2 = v2["id"]
        update_field_visit(vid2, {"checklist": full_checklist("General Trade")})
        v2_rows = self.checklist_rows(vid2)
        foreign_row = next(r for r in v2_rows if r["item_key"] == "owner_available")

        bad_payloads = [
            {"checklist": [{"item_key": "not_a_real_key", "response": "completed"}]},
            # Valid key for Mobile Specialist, invalid for General Trade.
            {"checklist": [{"item_key": "scheme_discussion", "response": "completed"}]},
            # Non-existent checklist row ID.
            {"checklist": [{"id": 999999, "item_key": valid_keys[0], "response": "completed"}]},
            # Checklist row ID belonging to a different visit.
            {"checklist": [{"id": foreign_row["id"], "item_key": "owner_available", "response": "completed"}]},
            # Explicit field_visit_id pointing at another visit.
            {"checklist": [{"field_visit_id": vid2, "item_key": valid_keys[0], "response": "completed"}]},
            # Duplicate item_key within payload.
            {"checklist": [
                {"item_key": valid_keys[0], "response": "completed"},
                {"item_key": valid_keys[0], "response": "not_completed"},
            ]},
            # Invalid response value.
            {"checklist": [{"item_key": valid_keys[0], "response": "yes"}]},
            # Mismatched id vs item_key on this visit.
            {"checklist": [
                {"id": self.checklist_rows(vid1)[0]["id"], "item_key": valid_keys[1], "response": "completed"}
            ]},
        ]

        for idx, bad in enumerate(bad_payloads):
            row_before = self.visit_row(vid1)
            ck_before = self.checklist_rows(vid1)
            audit_before = len(self.audit_rows(vid1))
            status, _ = call_http(update_field_visit, vid1, bad)
            self.assertEqual(status, 400, f"Expected 400 for bad checklist case {idx}: {bad}")
            self.assertEqual(self.visit_row(vid1), row_before, f"Visit row mutated on failed case {idx}")
            self.assertEqual(self.checklist_rows(vid1), ck_before, f"Checklist mutated on failed case {idx}")
            self.assert_no_success_events_after(vid1, audit_before)

        # Non-existent visit ID in URL -> 404.
        self.assertEqual(call_http(update_field_visit, 999999, {"main_issue": "x"})[0], 404)

        # DB-level uniqueness also holds: direct duplicate insert fails.
        conn = connect(self.db_path)
        r0 = self.checklist_rows(vid1)[0]
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO field_visit_checklist (field_visit_id, item_key, question, response, sort_order, created_at, updated_at)
                   VALUES (?,?,?,?,0,?,?)""",
                (vid1, r0["item_key"], r0["question"], "completed", utc_now_iso(), utc_now_iso()),
            )
        conn.rollback()
        conn.close()

    # ------------------------------------------------------------------
    # 7. Complete succeeds and preserves saved details + checklist
    # ------------------------------------------------------------------
    def test_07_complete_succeeds_and_preserves_saved_details_and_checklist(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        ck = full_checklist("General Trade")
        ck[0]["response"] = "completed"
        ck[1]["response"] = "not_completed"
        ck[1]["note"] = "Need two demo units"
        ck[2]["response"] = "not_applicable"
        saved = update_field_visit(
            vid,
            {
                "main_issue": "Demo unit shortage",
                "agreed_action": "Send demo unit allocation",
                "payment_collected": 5000,
                "next_order_units": 2,
                "next_order_value": 60000,
                "remarks": "Owner positive",
                "checklist": ck,
            },
        )
        self.assertEqual(saved["status"], "in_progress")

        # Complete with only required outcome fields -> saved details & checklist preserved.
        done = complete_field_visit(vid, {"main_issue": "Demo unit shortage", "agreed_action": "Send demo unit allocation"})
        self.assertEqual(done["status"], "completed")
        self.assertTrue(done["is_completed"])
        self.assertIsNotNone(done["check_out_at"])
        self.assertGreaterEqual(done["check_out_at"], done["check_in_at"])
        self.assertGreaterEqual(done["duration_minutes"], 0)
        self.assertEqual(done["payment_collected"], 5000)
        self.assertEqual(done["next_order_units"], 2)
        self.assertEqual(done["remarks"], "Owner positive")

        saved_ck = {c["item_key"]: c for c in saved["checklist"]}
        done_ck = {c["item_key"]: c for c in done["checklist"]}
        self.assertEqual(set(saved_ck), set(done_ck))
        for k in saved_ck:
            self.assertEqual(saved_ck[k]["response"], done_ck[k]["response"])
            self.assertEqual(saved_ck[k]["note"], done_ck[k]["note"])

        ev_types = [e["event_type"] for e in self.audit_rows(vid)]
        self.assertEqual(ev_types[0], "visit_started")
        self.assertEqual(ev_types[-1], "visit_completed")
        comp_ev = [e for e in self.audit_rows(vid) if e["event_type"] == "visit_completed"][0]
        self.assertEqual(comp_ev["old_value"], "in_progress")
        self.assertEqual(comp_ev["new_value"], "completed")

    # ------------------------------------------------------------------
    # 8. Double completion and post-completion edits rejected without corruption
    # ------------------------------------------------------------------
    def test_08_double_complete_and_post_complete_updates_rejected_no_corruption(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        done = complete_field_visit(vid, complete_payload())
        self.assertEqual(done["status"], "completed")

        row_snapshot = self.visit_row(vid)
        ck_snapshot = self.checklist_rows(vid)
        completed_events_before = [e for e in self.audit_rows(vid) if e["event_type"] == "visit_completed"]
        self.assertEqual(len(completed_events_before), 1)

        # Ensure a new wall-clock second has elapsed so any overwrite of timestamps is detectable.
        time.sleep(1.05)

        s_comp, _ = call_http(complete_field_visit, vid, complete_payload(main_issue="CHANGED"))
        self.assertEqual(s_comp, 409)
        s_upd, _ = call_http(update_field_visit, vid, {"main_issue": "CHANGED", "checklist": full_checklist("General Trade", "not_completed")})
        self.assertEqual(s_upd, 409)
        s_reopen, _ = call_http(update_field_visit, vid, {"status": "in_progress"})
        self.assertEqual(s_reopen, 409)

        # Rejected completions/edits produce ONLY transition_rejected events, never success events.
        events_now = self.audit_rows(vid)
        after_completed = [e for e in events_now if e["id"] > completed_events_before[0]["id"]]
        self.assertTrue(len(after_completed) >= 3)
        self.assertTrue(all(e["event_type"] == "transition_rejected" for e in after_completed), after_completed)

        self.assertEqual(self.visit_row(vid), row_snapshot)
        self.assertEqual(self.checklist_rows(vid), ck_snapshot)

        # DB triggers also block direct SQL modification / reopen / delete of completed visits.
        conn = connect(self.db_path)
        for sql in [
            "UPDATE field_visits SET main_issue='sql tamper' WHERE id=?",
            "UPDATE field_visits SET status='in_progress' WHERE id=?",
            "DELETE FROM field_visits WHERE id=?",
        ]:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(sql, (vid,))
            conn.rollback()
        # Checklist rows of completed visit protected at DB level too.
        ck_id = ck_snapshot[0]["id"]
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE field_visit_checklist SET response='not_completed' WHERE id=?", (ck_id,))
        conn.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM field_visit_checklist WHERE id=?", (ck_id,))
        conn.rollback()
        conn.close()
        self.assertEqual(self.visit_row(vid), row_snapshot)
        self.assertEqual(self.checklist_rows(vid), ck_snapshot)

    # ------------------------------------------------------------------
    # 9. Invalid status transitions rejected
    # ------------------------------------------------------------------
    def test_09_invalid_status_transitions_rejected(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]

        # Changing status via PUT is rejected (use /complete endpoint).
        s1, _ = call_http(update_field_visit, vid, {"status": "completed", "main_issue": "x", "agreed_action": "y"})
        self.assertEqual(s1, 409)
        # Arbitrary status rejected.
        s2, _ = call_http(update_field_visit, vid, {"status": "cancelled"})
        self.assertEqual(s2, 400)
        # Rejected transitions logged as transition_rejected, no visit_completed event.
        evs = self.audit_rows(vid)
        self.assertTrue(any(e["event_type"] == "transition_rejected" and e["field_changed"] == "status" for e in evs))
        self.assertFalse(any(e["event_type"] == "visit_completed" for e in evs))
        self.assertEqual(self.visit_row(vid)["status"], "in_progress")

        # Completing with status='in_progress' in body is an invalid transition -> 409.
        s3, _ = call_http(complete_field_visit, vid, complete_payload(status="in_progress"))
        self.assertEqual(s3, 409)
        self.assertEqual(self.visit_row(vid)["status"], "in_progress")

        # Complete properly, then verify reopening via complete body also rejected.
        done = complete_field_visit(vid, complete_payload())
        self.assertEqual(done["status"], "completed")
        s4, _ = call_http(complete_field_visit, vid, complete_payload(status="in_progress"))
        self.assertEqual(s4, 409)
        self.assertEqual(self.visit_row(vid)["status"], "completed")

        # DB CHECK constraint blocks invalid status values on INSERT.
        conn = connect(self.db_path)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO field_visits (outlet_code, bdm_code, status, check_in_at, created_at, updated_at)
                   VALUES ('OA0003','BDM003','cancelled',?,?,?)""",
                (utc_now_iso(), utc_now_iso(), utc_now_iso()),
            )
        conn.rollback()
        # Attribution cannot be reassigned at DB level.
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE field_visits SET bdm_code='BDM002' WHERE id=?", (vid,))
        conn.rollback()
        conn.close()

    # ------------------------------------------------------------------
    # 10. Invalid timestamp sequences rejected
    # ------------------------------------------------------------------
    def test_10_invalid_timestamp_sequences_rejected(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        ci = v["check_in_at"]

        # Attempt to change check_in_at -> rejected, never silently overwritten.
        future_ci = (parse_utc_iso(ci) + timedelta(hours=2)).isoformat()
        s1, _ = call_http(update_field_visit, vid, {"main_issue": "x", "check_in_at": future_ci})
        self.assertEqual(s1, 400)
        self.assertEqual(self.visit_row(vid)["check_in_at"], ci)

        # Malformed check_in_at -> 400.
        self.assertEqual(call_http(update_field_visit, vid, {"check_in_at": "garbage"})[0], 400)
        # Setting check_out_at via ordinary update -> 400.
        self.assertEqual(call_http(update_field_visit, vid, {"check_out_at": utc_now_iso()})[0], 400)

        # check_out_at earlier than check_in_at on complete -> 400, stays in_progress.
        past_co = (parse_utc_iso(ci) - timedelta(minutes=30)).isoformat()
        s2, _ = call_http(complete_field_visit, vid, complete_payload(check_out_at=past_co))
        self.assertEqual(s2, 400)
        row_after = self.visit_row(vid)
        self.assertEqual(row_after["status"], "in_progress")
        self.assertIsNone(row_after["check_out_at"])

        # DB trigger blocks direct SQL check_out_at < check_in_at as well.
        conn = connect(self.db_path)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE field_visits SET check_out_at=? WHERE id=?", ("2020-01-01T00:00:00+00:00", vid))
        conn.rollback()
        conn.close()

        # Simulate server clock earlier than stored check_in (clock skew) -> rejected, never clamped/completed.
        future_stored_ci = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(microsecond=0).isoformat()
        conn = connect(self.db_path)
        conn.execute("UPDATE field_visits SET check_in_at=? WHERE id=?", (future_stored_ci, vid))
        conn.commit()
        conn.close()
        audit_before = len(self.audit_rows(vid))
        s3, _ = call_http(complete_field_visit, vid, complete_payload())
        self.assertEqual(s3, 400)
        row_skew = self.visit_row(vid)
        self.assertEqual(row_skew["status"], "in_progress")
        self.assertIsNone(row_skew["check_out_at"])
        new_events = self.audit_rows(vid)[audit_before:]
        self.assertTrue(any(e["event_type"] == "transition_rejected" and e["field_changed"] == "check_out_at" for e in new_events))
        self.assertFalse(any(e["event_type"] == "visit_completed" for e in new_events))

        # Business rule validation (follow_up_date before check-in date) still enforced on merged payload.
        conn = connect(self.db_path)
        conn.execute("UPDATE field_visits SET check_in_at=? WHERE id=?", (ci, vid))
        conn.commit()
        conn.close()
        s4, _ = call_http(update_field_visit, vid, {"follow_up_date": "2020-01-01"})
        self.assertEqual(s4, 400)

    # ------------------------------------------------------------------
    # 11. Concurrent completions consistent
    # ------------------------------------------------------------------
    def test_11_concurrent_completions_produce_single_consistent_result(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        update_field_visit(vid, complete_payload())

        payload_a = complete_payload(main_issue="Variant A issue")
        payload_b = complete_payload(main_issue="Variant B issue", payment_collected=777)
        workers = [
            (lambda p=p: complete_field_visit(vid, p))
            for p in (payload_a if i % 2 == 0 else payload_b for i in range(12))
        ]
        results = run_concurrently(workers)
        kinds = [r[0] for r in results]
        self.assertNotIn("exception", kinds, f"Unexpected exceptions in concurrent complete: {results}")
        oks = [r[1] for r in results if r[0] == "ok"]
        errs = [r[1] for r in results if r[0] == "http_error"]
        self.assertEqual(len(oks), 1, f"Expected exactly one winning completion: {results}")
        self.assertEqual(len(errs), 11)
        self.assertTrue(all(code == 409 for code, _ in errs))

        final_row = self.visit_row(vid)
        self.assertEqual(final_row["status"], "completed")
        self.assertIsNotNone(final_row["check_out_at"])
        self.assertGreaterEqual(final_row["check_out_at"], final_row["check_in_at"])
        ci = parse_utc_iso(final_row["check_in_at"])
        co = parse_utc_iso(final_row["check_out_at"])
        self.assertEqual(final_row["duration_minutes"], int((co - ci).total_seconds() // 60))
        # Never a torn mix of payloads: main_issue and payment_collected belong to the same winner.
        if final_row["main_issue"] == "Variant A issue":
            self.assertEqual(final_row["payment_collected"], 1500)
        elif final_row["main_issue"] == "Variant B issue":
            self.assertEqual(final_row["payment_collected"], 777)
        else:
            self.fail(f"Unexpected main_issue from torn write: {final_row['main_issue']}")

        evs = self.audit_rows(vid)
        comp_events = [e for e in evs if e["event_type"] == "visit_completed"]
        self.assertEqual(len(comp_events), 1)
        self.assertEqual([e["event_type"] for e in evs].count("visit_started"), 1)
        # Rejected losers left no success events after completion.
        comp_id = comp_events[0]["id"]
        post_comp = [e for e in evs if e["id"] > comp_id]
        self.assertTrue(all(e["event_type"] == "transition_rejected" for e in post_comp))

    # ------------------------------------------------------------------
    # Extra concurrency: disjoint checklist updates & update/complete race
    # ------------------------------------------------------------------
    def test_11b_concurrent_partial_checklist_updates_preserve_all_items(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        keys = [t["key"] for t in get_checklist_template("General Trade")]
        update_field_visit(vid, {"checklist": full_checklist("General Trade", "not_completed")})

        # 5 threads each update a DIFFERENT single checklist item concurrently.
        results = run_concurrently([
            lambda i=i, k=k: update_field_visit(
                vid, {"checklist": [{"item_key": k, "response": "completed", "note": f"note for {k}"}]}
            )
            for i, k in enumerate(keys)
        ])
        self.assertTrue(all(r[0] == "ok" for r in results), f"Partial checklist thread failures: {results}")

        rows = self.checklist_rows(vid)
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({r["item_key"] for r in rows}), 5)
        for k in keys:
            row = next(r for r in rows if r["item_key"] == k)
            self.assertEqual(row["response"], "completed")
            self.assertEqual(row["note"], f"note for {k}")

        # Race: concurrent partial updates racing against completion never corrupt or edit after completion.
        results2 = run_concurrently(
            [lambda: complete_field_visit(vid, complete_payload())]
            + [
                lambda i=i: update_field_visit(vid, {"main_issue": f"late edit {i}", "payment_collected": 100 * (i + 1)})
                for i in range(4)
            ]
        )
        self.assertNotIn("exception", [r[0] for r in results2], f"Race exceptions: {results2}")
        # The single completion worker must succeed; concurrent updates either commit before it
        # (200) or lose the race and get 409. None may produce a partial post-completion write.
        self.assertEqual(results2[0][0], "ok", f"Completion worker failed: {results2[0]}")
        for r in results2[1:]:
            self.assertIn(r[0], ("ok", "http_error"))
            if r[0] == "http_error":
                self.assertEqual(r[1][0], 409)
        final = self.visit_row(vid)
        self.assertEqual(final["main_issue"], "Owner reported slow movement of older models")
        self.assertEqual(final["status"], "completed")
        self.assertIsNotNone(final["check_out_at"])

        evs = self.audit_rows(vid)
        comp_ids = [e["id"] for e in evs if e["event_type"] == "visit_completed"]
        self.assertEqual(len(comp_ids), 1)
        after_comp = [e for e in evs if e["id"] > comp_ids[0]]
        self.assertFalse(
            any(e["event_type"] in ("details_updated", "checklist_updated") for e in after_comp),
            f"Post-completion mutation audit events found: {after_comp}",
        )
        for e in after_comp:
            self.assertEqual(e["event_type"], "transition_rejected")

    # ------------------------------------------------------------------
    # 12. Audit events on success; none on failure; append-only; atomic
    # ------------------------------------------------------------------
    def test_12_audit_trail_success_failure_atomicity_and_immutability(self):
        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        update_field_visit(vid, {"main_issue": "Issue A", "agreed_action": "Action A"})
        update_field_visit(vid, {"checklist": full_checklist()})
        done = complete_field_visit(vid, {"payment_collected": 999})
        self.assertEqual(done["status"], "completed")

        evs = self.audit_rows(vid)
        types = [e["event_type"] for e in evs]
        self.assertEqual(types[0], "visit_started")
        self.assertEqual(types[-1], "visit_completed")
        self.assertIn("details_updated", types)
        self.assertIn("checklist_updated", types)
        # Strictly increasing IDs and timestamps parse as ISO.
        self.assertEqual([e["id"] for e in evs], sorted(e["id"] for e in evs))
        for e in evs:
            parse_utc_iso(e["event_timestamp"])
            self.assertEqual(e["visit_id"], vid)
            self.assertEqual(e["outlet_code"], "OA0001")
            self.assertEqual(e["bdm_code"], "BDM001")

        # Failed validation (missing required fields for completion of another visit) writes NO audit rows.
        v2 = start_field_visit({"outlet_code": "OA0005", "bdm_code": "BDM002"})
        vid2 = v2["id"]
        before_evs_2 = self.audit_rows(vid2)
        before_row_2 = self.visit_row(vid2)
        s_bad, _ = call_http(complete_field_visit, vid2, {"main_issue": "", "agreed_action": "", "checklist": full_checklist()})
        self.assertEqual(s_bad, 400)
        self.assertEqual(self.audit_rows(vid2), before_evs_2)  # zero new audit rows of any kind on validation failure
        self.assertEqual(self.visit_row(vid2), before_row_2)
        # Failed start on nonexistent BDM also writes zero audit rows.
        total_audit_before = self.audit_rows_count()
        call_http(start_field_visit, {"outlet_code": "OA0003", "bdm_code": "UNKNOWN"})
        self.assertEqual(self.audit_rows_count(), total_audit_before)

        # Audit log has NO mutating API routes (only GET).
        audit_routes = [r for r in app.routes if getattr(r, "path", "") == "/field-visits/{visit_id}/audit"]
        self.assertEqual(len(audit_routes), 1)
        self.assertEqual(set(audit_routes[0].methods), {"GET"})

        # Direct SQL UPDATE / DELETE on visit_audit_log blocked by append-only triggers.
        conn = connect(self.db_path)
        first_id = evs[0]["id"]
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE visit_audit_log SET new_value='tampered' WHERE id=?", (first_id,))
        conn.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM visit_audit_log WHERE id=?", (first_id,))
        conn.rollback()
        conn.close()
        self.assertEqual(self.audit_rows(vid), evs)

        # Same-transaction atomicity: a failing audit insert rolls back the visit mutation too.
        conn = connect(self.db_path)
        with self.assertRaises(sqlite3.IntegrityError):
            with immediate_transaction(conn):
                conn.execute("UPDATE field_visits SET remarks='should roll back' WHERE id=?", (vid2,))
                insert_audit_event(
                    conn, visit_id=vid2, outlet_code="OA0005", bdm_code="BDM002",
                    event_type="not_a_valid_event_type",  # violates CHECK constraint
                )
        conn.close()
        self.assertNotEqual(self.visit_row(vid2)["remarks"], "should roll back")
        self.assertEqual(self.audit_rows(vid2), before_evs_2)

    def audit_rows_count(self) -> int:
        conn = connect(self.db_path)
        try:
            return conn.execute("SELECT COUNT(*) FROM visit_audit_log").fetchone()[0]
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # 14. Safe non-destructive migration on existing DBs
    # ------------------------------------------------------------------
    def test_14_migration_preserves_existing_rows_triggers_and_partial_index(self):
        # Part A: exact pre-Phase-13 schema (all tables/indexes from SCHEMA_SQL, Phase 13 triggers/table removed).
        legacy_dir = tempfile.TemporaryDirectory()
        try:
            legacy_path = Path(legacy_dir.name) / "legacy.db"
            raw = connect(legacy_path)
            try:
                init_db(raw)
                trigger_names = [r["name"] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()]
                for tname in trigger_names:
                    raw.execute(f'DROP TRIGGER IF EXISTS "{tname}"')
                raw.execute("DROP TABLE visit_audit_log")
                raw.commit()

                raw.execute("INSERT INTO bdms (bdm_code, name, territory) VALUES ('BDM001','Sundar R','Chennai')")
                raw.execute(
                    """INSERT INTO outlets (outlet_code, outlet_name, outlet_type, town_raw, town_normalized, status_raw, status_normalized)
                       VALUES ('OA0001','Shop 1','General Trade','Chennai','chennai','Active','active')"""
                )
                raw.execute(
                    """INSERT INTO visits (visit_id, bdm_code, outlet_code, visit_date) VALUES ('V100','BDM001','OA0001','2026-06-01')"""
                )
                raw.execute(
                    """INSERT INTO field_visits (id, outlet_code, bdm_code, status, check_in_at, check_out_at, duration_minutes, main_issue, agreed_action, created_at, updated_at)
                       VALUES (10,'OA0001','BDM001','completed','2026-07-01T05:00:00+00:00','2026-07-01T05:25:00+00:00',25,'Old issue','Old action','2026-07-01T05:00:00+00:00','2026-07-01T05:25:00+00:00')"""
                )
                raw.execute(
                    """INSERT INTO field_visits (id, outlet_code, bdm_code, status, check_in_at, main_issue, created_at, updated_at)
                       VALUES (11,'OA0001','BDM001','in_progress','2026-12-28T04:00:00+00:00','Legacy active issue','2026-12-28T04:00:00+00:00','2026-12-28T04:00:00+00:00')"""
                )
                now = utc_now_iso()
                raw.execute(
                    """INSERT INTO field_visit_checklist (field_visit_id, item_key, question, response, note, sort_order, created_at, updated_at)
                       VALUES (10, 'owner_available', 'Met owner', 'completed', 'legacy note', 0, ?, ?)""",
                    (now, now),
                )
                raw.execute(
                    """INSERT INTO field_visit_checklist (field_visit_id, item_key, question, response, note, sort_order, created_at, updated_at)
                       VALUES (11, 'owner_available', 'Met owner', 'not_completed', 'still pending', 0, ?, ?)""",
                    (now, now),
                )
                raw.commit()
                fv_before = [tuple(r) for r in raw.execute("SELECT * FROM field_visits ORDER BY id")]
                ck_before = [tuple(r) for r in raw.execute("SELECT * FROM field_visit_checklist ORDER BY id")]
                visits_before = [tuple(r) for r in raw.execute("SELECT * FROM visits ORDER BY visit_id")]
            finally:
                raw.close()

            # Run init_db twice via app connect() (idempotent non-destructive migration).
            conn = connect(legacy_path)
            try:
                init_db(conn)
                init_db(conn)
                fv_after = [tuple(r) for r in conn.execute("SELECT * FROM field_visits ORDER BY id")]
                ck_after = [tuple(r) for r in conn.execute("SELECT * FROM field_visit_checklist ORDER BY id")]
                visits_after = [tuple(r) for r in conn.execute("SELECT * FROM visits ORDER BY visit_id")]
                self.assertEqual(fv_after, fv_before)
                self.assertEqual(ck_after, ck_before)
                self.assertEqual(visits_after, visits_before)
                # Migration does NOT fabricate audit events for historical rows.
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM visit_audit_log").fetchone()[0], 0)

                # Partial unique index preserved with exact predicate.
                idx_sql = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_field_visits_one_active_per_bdm_outlet'"
                ).fetchone()[0]
                self.assertIn("WHERE status = 'in_progress'", idx_sql)
            finally:
                conn.close()

            # Switch app env to legacy DB and verify pre-existing rows behave safely under new service rules.
            os.environ["OVM_DB_PATH"] = str(legacy_path)
            # Pre-existing completed row id=10 cannot be updated.
            self.assertEqual(call_http(update_field_visit, 10, {"main_issue": "tamper"})[0], 409)
            # Pre-existing in-progress row id=11 can be completed normally via full valid payload.
            done_legacy = complete_field_visit(11, {"main_issue": "Legacy active issue", "agreed_action": "Close legacy loop", "checklist": full_checklist()})
            self.assertEqual(done_legacy["status"], "completed")
            # Historical imported visit row still untouched.
            conn2 = connect(legacy_path)
            try:
                legacy_evs = [
                    r[0] for r in conn2.execute("SELECT event_type FROM visit_audit_log WHERE visit_id = 11 ORDER BY id").fetchall()
                ]
                self.assertIn("visit_completed", legacy_evs)
                # Pre-existing completed row 10 has no events from migration; only the rejected tamper attempt logged transition_rejected.
                self.assertEqual(
                    [r[0] for r in conn2.execute("SELECT event_type FROM visit_audit_log WHERE visit_id = 10").fetchall()],
                    ["transition_rejected"],
                )
                self.assertEqual([tuple(r) for r in conn2.execute("SELECT * FROM visits ORDER BY visit_id")], visits_before)
            finally:
                conn2.close()
            os.environ["OVM_DB_PATH"] = str(self.db_path)
        finally:
            legacy_dir.cleanup()

        # Part B: backup copy of the actual live DB (read-only source backup; live file never opened for write here).
        if LIVE_DB_PATH.exists():
            bak_dir = tempfile.TemporaryDirectory()
            try:
                bak_path = Path(bak_dir.name) / "live_backup.db"
                src = sqlite3.connect(f"file:{LIVE_DB_PATH}?mode=ro", uri=True)
                dst = sqlite3.connect(str(bak_path))
                src.backup(dst)
                dst.close()
                src.close()

                pre = connect(bak_path)
                counts_before = {t: pre.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("field_visits", "field_visit_checklist", "visits")}
                fv_before = [tuple(r) for r in pre.execute("SELECT * FROM field_visits ORDER BY id")]
                ck_before = [tuple(r) for r in pre.execute("SELECT * FROM field_visit_checklist ORDER BY id")]
                pre.close()

                mig = connect(bak_path)
                init_db(mig)
                mig.close()

                post = connect(bak_path)
                counts_after = {t: post.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("field_visits", "field_visit_checklist", "visits")}
                fv_after = [tuple(r) for r in post.execute("SELECT * FROM field_visits ORDER BY id")]
                ck_after = [tuple(r) for r in post.execute("SELECT * FROM field_visit_checklist ORDER BY id")]
                post.close()

                self.assertEqual(counts_after, counts_before)
                self.assertEqual(fv_after, fv_before)
                self.assertEqual(ck_after, ck_before)
            finally:
                bak_dir.cleanup()

    # ------------------------------------------------------------------
    # 15. Existing visit history and dashboard metrics remain correct
    # ------------------------------------------------------------------
    def test_15_existing_history_and_dashboard_metrics_remain_correct(self):
        # Put an imported historical visit on today's IST date: must never inflate today's completed count.
        bounds = local_day_bounds_utc(datetime.now(timezone.utc))
        conn = connect(self.db_path)
        conn.execute(
            """INSERT INTO visits (visit_id, bdm_code, bdm_name_raw, outlet_code, outlet_name_raw, visit_date, check_in_time, purpose_normalized)
               VALUES ('V00002', 'BDM001', 'Sundar R', 'OA0001', 'Mobile Hub Anna Nagar', ?, '11:00', 'Routine')""",
            (bounds["local_date"],),
        )
        conn.commit()
        visits_count_before = conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
        visits_rows_before = [tuple(r) for r in conn.execute("SELECT * FROM visits ORDER BY visit_id")]
        conn.close()

        d0 = get_dashboard(bdm_code="BDM001")
        m0 = get_management_overview()
        self.assertTrue(d0["found"])
        self.assertEqual(d0["overview"]["assigned_outlet_count"], 4)
        self.assertEqual(d0["today"]["completed_visits"], 0)
        self.assertEqual(d0["today"]["in_progress_visits"], 0)
        self.assertEqual(d0["today"]["remaining_assigned_outlets"], 4)

        hist_before = get_outlet_visits("OA0001")

        v = start_field_visit({"outlet_code": "OA0001", "bdm_code": "BDM001"})
        vid = v["id"]
        d1 = get_dashboard(bdm_code="BDM001")
        self.assertEqual(d1["today"]["in_progress_visits"], 1)
        self.assertEqual(d1["today"]["completed_visits"], 0)
        self.assertEqual(d1["today"]["remaining_assigned_outlets"], 4)

        update_field_visit(vid, complete_payload())
        done = complete_field_visit(vid, complete_payload())
        self.assertEqual(done["status"], "completed")

        d2 = get_dashboard(bdm_code="BDM001")
        self.assertEqual(d2["today"]["completed_visits"], 1)
        self.assertEqual(d2["today"]["in_progress_visits"], 0)
        self.assertEqual(d2["today"]["remaining_assigned_outlets"], 3)
        self.assertEqual(d2["overview"]["assigned_outlet_count"], 4)
        self.assertEqual(d2["attention"]["counts"], d0["attention"]["counts"])

        m2 = get_management_overview()
        self.assertEqual(m2["summary"]["completed_visits_today"], m0["summary"]["completed_visits_today"] + 1)
        self.assertEqual(m2["summary"]["in_progress_visits"], m0["summary"]["in_progress_visits"])
        self.assertEqual(m2["summary"]["assigned_outlets"], m0["summary"]["assigned_outlets"])
        self.assertEqual(m2["attention"]["counts"], m0["attention"]["counts"])

        # Outlet field visit history shows the completed visit; imported history unchanged.
        fv_hist = list_outlet_field_visits("OA0001")
        self.assertIsInstance(fv_hist, dict)
        hist_items = fv_hist.get("items", fv_hist.get("visits", []))
        self.assertTrue(any(item["id"] == vid and item["status"] == "completed" for item in hist_items), fv_hist)
        fv_fetched = get_field_visit(vid)
        self.assertEqual(fv_fetched["status"], "completed")
        hist_after = get_outlet_visits("OA0001")
        self.assertEqual(hist_after, hist_before)

        conn = connect(self.db_path)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0], visits_count_before)
        self.assertEqual([tuple(r) for r in conn.execute("SELECT * FROM visits ORDER BY visit_id")], visits_rows_before)
        conn.close()


if __name__ == "__main__":
    unittest.main()
