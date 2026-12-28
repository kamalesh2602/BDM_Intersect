from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# Checklist templates by outlet type (max 5). Simple and editable.
DEFAULT_CHECKLIST = [
    {"key": "owner_available", "question": "Met owner/decision maker and confirmed outlet status"},
    {"key": "stock_review", "question": "Reviewed current stock and display availability"},
    {"key": "sales_discussion", "question": "Discussed recent sales / billing concerns"},
    {"key": "payment_followup", "question": "Checked pending payment / collection status"},
    {"key": "next_action", "question": "Agreed next order or follow-up action"},
]

CHECKLIST_TEMPLATES: Dict[str, List[Dict[str, str]]] = {
    "General Trade": [
        {"key": "owner_available", "question": "Met owner/decision maker and confirmed outlet status"},
        {"key": "stock_review", "question": "Reviewed stock availability and fast-moving models"},
        {"key": "sales_discussion", "question": "Discussed recent sales trend and local demand"},
        {"key": "payment_followup", "question": "Checked pending payment / credit status"},
        {"key": "next_action", "question": "Agreed next order or follow-up action"},
    ],
    "Mobile Specialist": [
        {"key": "owner_available", "question": "Met owner/decision maker and confirmed outlet status"},
        {"key": "stock_review", "question": "Reviewed model-wise stock and display units"},
        {"key": "sales_discussion", "question": "Discussed sales performance and customer preferences"},
        {"key": "scheme_discussion", "question": "Explained current scheme/support (if applicable)"},
        {"key": "next_action", "question": "Agreed next order or follow-up action"},
    ],
    "Premium Reseller": [
        {"key": "owner_available", "question": "Met owner/manager and confirmed outlet status"},
        {"key": "display_review", "question": "Reviewed premium display and demo unit readiness"},
        {"key": "stock_review", "question": "Reviewed stock of key premium models"},
        {"key": "sales_discussion", "question": "Discussed sales targets and customer experience issues"},
        {"key": "next_action", "question": "Agreed next order or support action"},
    ],
    "Multi-Yard": [
        {"key": "owner_available", "question": "Met owner/decision maker and confirmed outlet status"},
        {"key": "stock_review", "question": "Reviewed stock movement across key product lines"},
        {"key": "sales_discussion", "question": "Discussed recent business performance and concerns"},
        {"key": "payment_followup", "question": "Checked pending payment / account status"},
        {"key": "next_action", "question": "Agreed next order or follow-up action"},
    ],
}

ALLOWED_RESPONSES = {"completed", "not_completed", "not_applicable"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_utc_iso(value: str) -> datetime:
    # Accept Z suffix too.
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        # Treat naive as UTC to be safe/explicit.
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_checklist_template(outlet_type: Optional[str]) -> List[Dict[str, str]]:
    if outlet_type and outlet_type in CHECKLIST_TEMPLATES:
        items = CHECKLIST_TEMPLATES[outlet_type]
    else:
        items = DEFAULT_CHECKLIST
    # Safety: enforce max 5
    return list(items)[:5]


def validate_checklist_payload(items: Any, outlet_type: Optional[str], require_all: bool = True) -> Tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    template = get_checklist_template(outlet_type)
    template_keys = [i["key"] for i in template]
    template_map = {i["key"]: i["question"] for i in template}

    if items is None:
        # Default unanswered/not applicable? No - require explicit submission on save/complete.
        return [], ["checklist is required"]
    if not isinstance(items, list):
        return [], ["checklist must be a list"]
    if len(items) == 0:
        return [], ["checklist must not be empty"]
    if len(items) > 5:
        return [], ["checklist cannot have more than 5 items"]

    cleaned: List[Dict[str, Any]] = []
    seen = set()
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"checklist[{idx}] must be an object")
            continue
        key = item.get("item_key") or item.get("key")
        if not isinstance(key, str) or not key.strip():
            errors.append(f"checklist[{idx}].item_key is required")
            continue
        key = key.strip()
        if key not in template_map:
            errors.append(f"checklist[{idx}].item_key '{key}' is not valid for this outlet type")
            continue
        if key in seen:
            errors.append(f"checklist[{idx}].item_key '{key}' is duplicated")
            continue
        seen.add(key)
        response = item.get("response")
        if not isinstance(response, str) or response not in ALLOWED_RESPONSES:
            errors.append(f"checklist[{idx}].response must be one of: completed, not_completed, not_applicable")
            continue
        note = item.get("note")
        if note is not None and not isinstance(note, str):
            errors.append(f"checklist[{idx}].note must be a string or null")
            continue
        note_clean = note.strip() if isinstance(note, str) and note.strip() else None
        cleaned.append({
            "item_key": key,
            "question": template_map[key],
            "response": response,
            "note": note_clean,
        })

    # Ensure all template items are present unless a partial update was explicitly requested.
    missing = [k for k in template_keys if k not in seen]
    if missing and require_all:
        errors.append(f"checklist is missing required items: {', '.join(missing)}")

    # Preserve template order
    cleaned_sorted = [next((c for c in cleaned if c["item_key"] == k), None) for k in template_keys]
    cleaned_sorted = [c for c in cleaned_sorted if c is not None]
    return cleaned_sorted, errors


def _clean_optional_text(value: Any, field: str, errors: List[str], max_len: int = 1000) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        errors.append(f"{field} must be a string or null")
        return None
    v = value.strip()
    if not v:
        return None
    if len(v) > max_len:
        errors.append(f"{field} is too long (max {max_len} characters)")
        return None
    return v


def _parse_optional_non_negative_number(value: Any, field: str, errors: List[str]) -> Optional[float]:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        errors.append(f"{field} must be a number or null")
        return None
    try:
        num = float(value) if not isinstance(value, str) else float(value.strip())
    except ValueError:
        errors.append(f"{field} must be a valid number")
        return None
    if num < 0:
        errors.append(f"{field} cannot be negative")
        return None
    return num


def _parse_optional_non_negative_int(value: Any, field: str, errors: List[str]) -> Optional[int]:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        errors.append(f"{field} must be an integer or null")
        return None
    try:
        if isinstance(value, str):
            v = value.strip()
            if not v.lstrip("+-").isdigit():
                # reject decimals like "1.2"
                float(v)  # will raise if not numeric
                if "." in v:
                    raise ValueError()
            num = int(v)
        elif isinstance(value, float):
            if not value.is_integer():
                errors.append(f"{field} must be an integer")
                return None
            num = int(value)
        else:
            num = int(value)
    except ValueError:
        errors.append(f"{field} must be a valid integer")
        return None
    if num < 0:
        errors.append(f"{field} cannot be negative")
        return None
    return num


def _parse_optional_date(value: Any, field: str, errors: List[str]) -> Optional[str]:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if not isinstance(value, str):
        errors.append(f"{field} must be a YYYY-MM-DD string or null")
        return None
    v = value.strip()
    try:
        dt = datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        errors.append(f"{field} must be in YYYY-MM-DD format")
        return None
    return dt.strftime("%Y-%m-%d")


def validate_visit_fields(
    payload: Dict[str, Any],
    *,
    for_complete: bool,
    check_in_at: Optional[str] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    errors: List[str] = []
    main_issue = _clean_optional_text(payload.get("main_issue"), "main_issue", errors)
    agreed_action = _clean_optional_text(payload.get("agreed_action"), "agreed_action", errors)
    remarks = _clean_optional_text(payload.get("remarks"), "remarks", errors)
    payment_collected = _parse_optional_non_negative_number(payload.get("payment_collected"), "payment_collected", errors)
    next_order_units = _parse_optional_non_negative_int(payload.get("next_order_units"), "next_order_units", errors)
    next_order_value = _parse_optional_non_negative_number(payload.get("next_order_value"), "next_order_value", errors)
    follow_up_date = _parse_optional_date(payload.get("follow_up_date"), "follow_up_date", errors)

    # Prevent accidental past follow-up dates relative to the visit check-in date.
    # Check-in timestamps are stored as UTC ISO-8601; compare by date (YYYY-MM-DD).
    if follow_up_date and check_in_at:
        try:
            check_in_date = parse_utc_iso(check_in_at).date().isoformat()
            if follow_up_date < check_in_date:
                errors.append(
                    f"follow_up_date cannot be earlier than visit check-in date ({check_in_date})"
                )
        except Exception:
            # If check-in is invalid, endpoint will handle it; don't block on comparison here.
            pass

    if for_complete:
        # Minimal required fields for a completed record.
        if not main_issue:
            errors.append("main_issue is required to complete the visit")
        if not agreed_action:
            errors.append("agreed_action is required to complete the visit")

    return {
        "main_issue": main_issue,
        "agreed_action": agreed_action,
        "payment_collected": payment_collected,
        "next_order_units": next_order_units,
        "next_order_value": next_order_value,
        "follow_up_date": follow_up_date,
        "remarks": remarks,
    }, errors
