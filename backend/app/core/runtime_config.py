import copy
from typing import Any, Dict, List

from app.core.config import settings

DEFAULTS: Dict[str, Dict[str, Any]] = {
    "sla_hours_config": {"CRITICAL": 4.0, "HIGH": 8.0, "MEDIUM": 24.0, "LOW": 48.0},
    "business_hours_config": {
        "start": settings.BUSINESS_HOURS_START, "end": settings.BUSINESS_HOURS_END,
        "days": list(settings.BUSINESS_DAYS),
    },
    "maintenance_window_config": {"start": settings.MAINTENANCE_WINDOW_START, "end": settings.MAINTENANCE_WINDOW_END},
    "confidence_thresholds": {"sentiment": 0.65, "language": 0.70, "ocr": 0.60, "grounding": 0.75},
    "sla_config": {"warning_ratio": 0.75},
    "escalation_config": {"repeated_negative_count": 2, "unresolved_negative_minutes": 15},
    "session_config": {
        "inactivity_minutes": settings.SESSION_INACTIVITY_TIMEOUT_MINUTES,
        "restore_window_hours": settings.SESSION_RESTORE_WINDOW_HOURS,
        "context_messages": 20,
    },
    "language_config": {"primary": "en", "additional": ["es", "fr", "hi"], "low_confidence_threshold": 0.70},
    "kb_config": {
        "update_time": "02:00", "retry_minutes": [15, 30, 60], "health_check_minutes": 5,
        "min_quality": 0.70, "max_quality_drop": 0.10, "near_duplicate_similarity": 0.97,
        "simulate_outage": False,
    },
    "ocr_config": {
        "background_threshold_seconds": 30, "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        "retention_days": settings.FILE_RETENTION_DAYS, "min_sharpness": 60.0, "max_retries": 2,
    },
}

_cache: Dict[str, Dict[str, Any]] = {}


def _load(key: str) -> Dict[str, Any]:
    from app.core.database import SessionLocal
    from app.models.system import SystemSetting
    merged = copy.deepcopy(DEFAULTS.get(key, {}))
    db = SessionLocal()
    try:
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if row and isinstance(row.value, dict):
            merged.update(row.value)
    finally:
        db.close()
    return merged


def get(key: str) -> Dict[str, Any]:
    if key not in _cache:
        _cache[key] = _load(key)
    return copy.deepcopy(_cache[key])


def invalidate(key: str = None) -> None:
    if key:
        _cache.pop(key, None)
    else:
        _cache.clear()


def _hhmm(v: Any) -> bool:
    try:
        h, m = str(v).split(":")
        return 0 <= int(h) <= 23 and 0 <= int(m) <= 59
    except Exception:
        return False


def validate(key: str, value: Dict[str, Any]) -> Dict[str, Any]:
    if key not in DEFAULTS:
        raise ValueError(f"Unknown config key '{key}'. Valid keys: {sorted(DEFAULTS)}")
    if not isinstance(value, dict):
        raise ValueError("Config value must be a JSON object")
    unknown = set(value) - set(DEFAULTS[key])
    if unknown:
        raise ValueError(f"Unknown fields for {key}: {sorted(unknown)}")
    out = dict(value)
    if key == "sla_hours_config":
        for k, v in out.items():
            if not isinstance(v, (int, float)) or v <= 0:
                raise ValueError(f"SLA hours for {k} must be a positive number")
    elif key == "business_hours_config":
        for f in ("start", "end"):
            if f in out and not _hhmm(out[f]):
                raise ValueError(f"business hours '{f}' must be HH:MM")
        if "days" in out and (not isinstance(out["days"], list) or not all(isinstance(d, int) and 0 <= d <= 6 for d in out["days"]) or not out["days"]):
            raise ValueError("business days must be a non-empty list of integers 0 (Mon) to 6 (Sun)")
        merged = {**get(key), **out}
        if merged["start"] >= merged["end"]:
            raise ValueError("business hours start must be before end")
    elif key == "maintenance_window_config":
        for f in ("start", "end"):
            if f in out and not _hhmm(out[f]):
                raise ValueError(f"maintenance '{f}' must be HH:MM")
    elif key == "sla_config":
        r = out.get("warning_ratio", 0.75)
        if not isinstance(r, (int, float)) or not 0 < r < 1:
            raise ValueError("warning_ratio must be between 0 and 1")
    elif key == "kb_config":
        if "update_time" in out and not _hhmm(out["update_time"]):
            raise ValueError("update_time must be HH:MM")
        if "retry_minutes" in out and (not isinstance(out["retry_minutes"], list) or not out["retry_minutes"]
                                       or not all(isinstance(m, (int, float)) and m > 0 for m in out["retry_minutes"])):
            raise ValueError("retry_minutes must be a non-empty list of positive numbers")
    elif key == "session_config":
        for f in ("inactivity_minutes", "restore_window_hours", "context_messages"):
            if f in out and (not isinstance(out[f], (int, float)) or out[f] <= 0):
                raise ValueError(f"{f} must be positive")
    elif key == "escalation_config":
        for f in ("repeated_negative_count", "unresolved_negative_minutes"):
            if f in out and (not isinstance(out[f], (int, float)) or out[f] <= 0):
                raise ValueError(f"{f} must be positive")
    elif key == "language_config":
        if "additional" in out and (not isinstance(out["additional"], list) or len(out["additional"]) < 3):
            raise ValueError("language_config.additional must list at least three additional languages")
    return out


def set_value(db, key: str, value: Dict[str, Any], actor: str = "system") -> Dict[str, Any]:
    from app.models.system import SystemSetting, AuditLog
    from app.core.clock import SystemClock
    clean = validate(key, value)
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    before = get(key)
    new_val = {**before, **clean}
    if row:
        row.value = new_val
    else:
        db.add(SystemSetting(key=key, value=new_val, description=f"Runtime config: {key}"))
    db.add(AuditLog(event_type="CONFIG_CHANGED", actor_id=actor, resource_type="config", resource_id=key,
                    details={"before": before, "after": new_val}, created_at=SystemClock.get_now()))
    db.commit()
    invalidate(key)
    return get(key)


def reset_all(db) -> None:
    from app.models.system import SystemSetting
    db.query(SystemSetting).filter(SystemSetting.key.in_(list(DEFAULTS))).delete(synchronize_session=False)
    db.commit()
    invalidate()
