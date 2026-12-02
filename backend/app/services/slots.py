import re
from typing import Any, Dict, List, Optional

ORDER_RE = re.compile(r"\b(ORD-?[0-9][A-Za-z0-9_-]*|ORD-[A-Za-z0-9_-]+|#[0-9]{4,8})\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(\$|€|£|USD|EUR|INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]{1,2})?)", re.IGNORECASE)
CORRECTION_RE = re.compile(r"\b(actually|correction|wrong|mistake|meant|incorrect|sorry,? i mean)\b", re.IGNORECASE)


def extract_slots(text: str) -> Dict[str, Any]:
    order = ORDER_RE.search(text)
    amount = AMOUNT_RE.search(text)
    return {
        "order_id": order.group(0).upper() if order else None,
        "amount": amount.group(0) if amount else None,
        "has_correction": bool(CORRECTION_RE.search(text)),
    }


def find_order_id_in_history(history: List[Dict[str, Any]]) -> Optional[str]:
    for msg in reversed(history):
        if msg.get("sender_type") != "customer":
            continue
        entities = msg.get("entities") or {}
        if isinstance(entities, dict) and entities.get("order_id"):
            return str(entities["order_id"]).upper()
        m = ORDER_RE.search(msg.get("content", ""))
        if m:
            return m.group(0).upper()
    return None
