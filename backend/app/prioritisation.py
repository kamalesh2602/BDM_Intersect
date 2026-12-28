"""Deterministic outlet prioritisation from imported monthly billing history.

Rules are derived from the actual billing dataset (six consecutive months,
2026-02 .. 2026-07). Missing months are never treated as zero: only recorded
rows are used, and explicit zero-value rows do not count as positive activity.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any, Dict, List, Optional

RECENT_MONTH_COUNT = 2
MIN_POSITIVE_MONTHS_FOR_TREND = 4
DECLINE_THRESHOLD_PCT = 30.0

CATEGORY_LABELS = {
    "declining": "Declining",
    "inactive": "Inactive",
    "never_billed": "Never billed",
    "active": "Active",
}
CATEGORY_ORDER = ["declining", "inactive", "never_billed", "active"]


def _pct_change(baseline: float, recent: float) -> Optional[float]:
    """Positive means growth; negative means decline. None when baseline is 0."""
    if baseline <= 0:
        return None
    return round(((recent - baseline) / baseline) * 100.0, 1)


def compute_prioritisation(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Compute category + supporting figures for every outlet, read-only."""
    outlets = conn.execute("SELECT outlet_code FROM outlets ORDER BY outlet_code").fetchall()
    billing_rows = conn.execute(
        """
        SELECT outlet_code, month, units, value
        FROM monthly_billing
        ORDER BY outlet_code, month
        """
    ).fetchall()

    all_months = sorted({r["month"] for r in billing_rows if r["month"]})
    recent_months = all_months[-RECENT_MONTH_COUNT:] if all_months else []
    recent_set = set(recent_months)

    by_outlet: Dict[str, Dict[str, Any]] = {}
    for r in billing_rows:
        entry = by_outlet.setdefault(r["outlet_code"], {})
        if r["month"]:
            entry[r["month"]] = {
                "units": r["units"],
                "value": r["value"],
            }

    counts = {key: 0 for key in CATEGORY_ORDER}
    insufficient_trend: List[str] = []
    result: Dict[str, Dict[str, Any]] = {}

    for o in outlets:
        code = o["outlet_code"]
        records = by_outlet.get(code, {})
        record_count = len(records)
        positive = {
            m: v for m, v in records.items()
            if (v["units"] or 0) > 0 or (v["value"] or 0) > 0
        }
        pos_months = sorted(positive.keys())
        last_billing_month = max(records.keys()) if records else None
        last_positive_month = pos_months[-1] if pos_months else None
        recent_records = {m: v for m, v in positive.items() if m in recent_set}
        recent_units = sum((v["units"] or 0) for v in recent_records.values())
        recent_value = sum((v["value"] or 0) for v in recent_records.values())

        item: Dict[str, Any] = {
            "category": None,
            "category_label": None,
            "reason": "",
            "billing_record_count": record_count,
            "positive_month_count": len(pos_months),
            "first_billing_month": pos_months[0] if pos_months else None,
            "last_billing_month": last_billing_month,
            "last_positive_month": last_positive_month,
            "recent_months": recent_months,
            "recent_units": recent_units,
            "recent_value": recent_value,
            "baseline_months": [],
            "comparison_months": [],
            "baseline_avg_units": None,
            "baseline_avg_value": None,
            "recent_avg_units": None,
            "recent_avg_value": None,
            "units_change_pct": None,
            "value_change_pct": None,
            "trend_status": "not_applicable",
        }

        if record_count == 0:
            item["category"] = "never_billed"
            item["reason"] = "No monthly billing records found in the imported dataset."
        elif not recent_records:
            item["category"] = "inactive"
            if last_positive_month:
                item["reason"] = (
                    f"Last positive billing was {last_positive_month}; "
                    f"none in recent months {', '.join(recent_months)}."
                )
            else:
                item["reason"] = (
                    "Billing records exist but all are zero; "
                    f"no positive billing in {', '.join(recent_months)}."
                )
        else:
            # Recent positive billing exists. Assess trend only when enough
            # comparable positive months are available (non-overlapping windows).
            if len(pos_months) >= MIN_POSITIVE_MONTHS_FOR_TREND:
                baseline_months = pos_months[:RECENT_MONTH_COUNT]
                comparison_months = pos_months[-RECENT_MONTH_COUNT:]
                baseline_avg_units = sum(positive[m]["units"] or 0 for m in baseline_months) / len(baseline_months)
                baseline_avg_value = sum(positive[m]["value"] or 0 for m in baseline_months) / len(baseline_months)
                recent_avg_units = sum(positive[m]["units"] or 0 for m in comparison_months) / len(comparison_months)
                recent_avg_value = sum(positive[m]["value"] or 0 for m in comparison_months) / len(comparison_months)
                units_pct = _pct_change(baseline_avg_units, recent_avg_units)
                value_pct = _pct_change(baseline_avg_value, recent_avg_value)
                item.update({
                    "baseline_months": baseline_months,
                    "comparison_months": comparison_months,
                    "baseline_avg_units": round(baseline_avg_units, 1),
                    "baseline_avg_value": round(baseline_avg_value, 1),
                    "recent_avg_units": round(recent_avg_units, 1),
                    "recent_avg_value": round(recent_avg_value, 1),
                    "units_change_pct": units_pct,
                    "value_change_pct": value_pct,
                })
                units_down = units_pct is not None and units_pct <= -DECLINE_THRESHOLD_PCT
                value_down = value_pct is not None and value_pct <= -DECLINE_THRESHOLD_PCT
                if units_down or value_down:
                    item["category"] = "declining"
                    item["trend_status"] = "declining"
                    drivers = []
                    if units_down:
                        drivers.append(f"units {units_pct:+.1f}%")
                    if value_down:
                        drivers.append(f"value {value_pct:+.1f}%")
                    item["reason"] = (
                        f"Positive billing in {', '.join(recent_months)}, but average "
                        f"{' and '.join(drivers)} vs baseline {', '.join(baseline_months)} "
                        f"(threshold -{DECLINE_THRESHOLD_PCT:.0f}%)."
                    )
                else:
                    item["category"] = "active"
                    item["trend_status"] = "stable"
                    item["reason"] = (
                        f"Positive billing in recent months {', '.join(sorted(recent_records.keys()))}; "
                        "no meaningful downward trend."
                    )
            else:
                item["category"] = "active"
                item["trend_status"] = "insufficient_data"
                insufficient_trend.append(code)
                item["reason"] = (
                    f"Positive billing in recent months {', '.join(sorted(recent_records.keys()))}; "
                    f"trend not assessed (only {len(pos_months)} positive months, "
                    f"{MIN_POSITIVE_MONTHS_FOR_TREND} needed)."
                )

        item["category_label"] = CATEGORY_LABELS[item["category"]]
        counts[item["category"]] += 1
        result[code] = item

    metadata = {
        "billing_months": all_months,
        "recent_months": recent_months,
        "rules": {
            "recent_months_count": RECENT_MONTH_COUNT,
            "min_positive_months_for_trend": MIN_POSITIVE_MONTHS_FOR_TREND,
            "decline_threshold_pct": DECLINE_THRESHOLD_PCT,
            "missing_months_policy": "Missing months are excluded, never treated as zero; explicit zero rows are not positive activity.",
            "categories": {
                "never_billed": "No rows in monthly_billing for the outlet.",
                "inactive": "Has billing rows but no positive billing in the last 2 dataset months.",
                "declining": (
                    "Positive billing in the recent 2 dataset months, at least 4 positive "
                    "billing months, and average units or average value in the most recent "
                    "2 positive months is at least 30% lower than the earliest 2 positive months."
                ),
                "active": "Positive billing in the recent 2 dataset months and not declining.",
            },
        },
        "counts": counts,
        "total_outlets": len(outlets),
        "insufficient_trend_data_count": len(insufficient_trend),
        "insufficient_trend_data_outlets": insufficient_trend,
        "categories": [
            {"key": key, "label": CATEGORY_LABELS[key], "count": counts[key]}
            for key in CATEGORY_ORDER
        ],
    }
    return {"metadata": metadata, "by_outlet": result}


def priority_summary(item: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Small embedded payload for outlet list/detail responses."""
    if not item:
        return {"category": None, "category_label": None, "reason": ""}
    return {
        "category": item["category"],
        "category_label": item["category_label"],
        "reason": item["reason"],
        "last_billing_month": item["last_billing_month"],
        "last_positive_month": item["last_positive_month"],
        "recent_units": item["recent_units"],
        "recent_value": item["recent_value"],
        "units_change_pct": item["units_change_pct"],
        "value_change_pct": item["value_change_pct"],
        "trend_status": item["trend_status"],
        "baseline_months": item["baseline_months"],
        "comparison_months": item["comparison_months"],
    }
