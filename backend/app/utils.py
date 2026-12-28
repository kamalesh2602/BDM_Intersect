from __future__ import annotations

import re
from datetime import datetime
from typing import Optional, Tuple

DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%b-%y",
    "%d/%m/%y",
    "%d-%m-%y",
]

MONTH_FORMATS = [
    "%Y-%m",
    "%Y/%m",
    "%m-%Y",
    "%m/%Y",
]


def clean_str(value) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    return s if s != "" else None


def normalize_space_lower(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    s = re.sub(r"\s+", " ", value.strip()).lower()
    return s or None


def parse_date(value) -> Tuple[Optional[str], Optional[str]]:
    """Return (iso_date, format_used). Preserves None for missing/unparsed."""
    raw = clean_str(value)
    if raw is None:
        return None, None
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime("%Y-%m-%d"), fmt
        except ValueError:
            continue
    # Handle non-zero-padded day-month-year like 5/5/2026 (covered) and odd cases
    return None, None


def parse_month(value) -> Tuple[Optional[str], Optional[str]]:
    raw = clean_str(value)
    if raw is None:
        return None, None
    # Common YYYY-MM
    m = re.match(r"^(\d{4})-(\d{2})$", raw)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return f"{year:04d}-{month:02d}", "YYYY-MM"
    for fmt in MONTH_FORMATS:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime("%Y-%m"), fmt
        except ValueError:
            continue
    # Try full date formats and reduce to month
    iso, _ = parse_date(raw)
    if iso:
        return iso[:7], "date->month"
    return None, None


def parse_time(value) -> Tuple[Optional[str], Optional[str]]:
    raw = clean_str(value)
    if raw is None:
        return None, None
    # HH:MM or H:MM
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM|am|pm)?$", raw)
    if not m:
        return None, None
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = m.group(4)
    if ampm:
        ap = ampm.upper()
        if hour == 12:
            hour = 0
        if ap == "PM":
            hour += 12
        fmt = "12h"
    else:
        fmt = "HH:MM:SS" if m.group(3) else "HH:MM"
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return f"{hour:02d}:{minute:02d}", fmt
    return None, None


def parse_int(value) -> Optional[int]:
    raw = clean_str(value)
    if raw is None:
        return None
    # Allow "30 days" style? No - caller decides. This is strict int.
    try:
        if re.fullmatch(r"[+-]?\d+", raw):
            return int(raw)
        # float-like but integer value
        if re.fullmatch(r"[+-]?\d+\.0+", raw):
            return int(float(raw))
    except ValueError:
        return None
    return None


def parse_float(value) -> Optional[float]:
    raw = clean_str(value)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def normalize_phone(value) -> Optional[str]:
    raw = clean_str(value)
    if raw is None:
        return None
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    # keep digits as normalized representation; do not guess validity
    return digits


def normalize_status(value) -> Optional[str]:
    raw = clean_str(value)
    if raw is None:
        return None
    return raw.strip().lower()


def normalize_credit_days(raw_value) -> Tuple[Optional[str], Optional[int]]:
    """Return (raw_cleaned, numeric_days_if_clear). Does NOT invent meaning for COD/0/blank."""
    raw = clean_str(raw_value)
    if raw is None:
        return None, None
    # numeric only
    if re.fullmatch(r"\d+", raw):
        return raw, int(raw)
    # patterns like "30 days"
    m = re.fullmatch(r"(\d+)\s*days?", raw, re.IGNORECASE)
    if m:
        return raw, int(m.group(1))
    # COD or other tokens: preserve raw, no numeric assumption
    return raw, None


def normalize_town(value) -> Optional[str]:
    """Light normalization only (trim/casefold/collapse spaces). No territory assignment."""
    raw = clean_str(value)
    if raw is None:
        return None
    return re.sub(r"\s+", " ", raw).strip().lower()
