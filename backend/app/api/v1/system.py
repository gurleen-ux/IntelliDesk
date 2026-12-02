from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.clock import SystemClock
from app.models.system import SystemSetting, Holiday
from fastapi import Body
from app.core import runtime_config
from app.core.deps import require_roles, AuthUser
from app.services.ticket import SLAEngine, TicketService

ADMIN = [Depends(require_roles("admin"))]

router = APIRouter(prefix="/system", tags=["System Management & Simulation"])

class ClockSetRequest(BaseModel):
    simulated_time: str

class ClockAdvanceRequest(BaseModel):
    seconds: Optional[int] = 0
    minutes: Optional[int] = 0
    hours: Optional[int] = 0
    days: Optional[int] = 0

@router.get("/clock")
def get_clock_status(db: Session = Depends(get_db)):
    now = SystemClock.get_now()
    holidays = [h.date for h in db.query(Holiday).all()]
    return {
        "current_time": now.isoformat(),
        "is_simulated": SystemClock.is_simulated(),
        "is_business_hours": SystemClock.is_business_hours(now, holidays=holidays),
        "is_weekend": SystemClock.is_weekend(now),
        "is_maintenance_window": SystemClock.is_maintenance_window(now),
        "active_holidays": holidays,
    }

@router.post("/clock/set", dependencies=ADMIN)
def set_simulated_clock(req: ClockSetRequest):
    try:
        clean_time = req.simulated_time.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean_time)
        set_dt = SystemClock.set_simulated_time(dt)
        return {
            "message": "Simulated time successfully set",
            "simulated_time": set_dt.isoformat(),
            "is_simulated": True,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid ISO datetime string: {str(e)}")

@router.post("/clock/advance", dependencies=ADMIN)
def advance_simulated_clock(req: ClockAdvanceRequest):
    new_dt = SystemClock.advance_time(
        seconds=req.seconds or 0,
        minutes=req.minutes or 0,
        hours=req.hours or 0,
        days=req.days or 0,
    )
    return {
        "message": f"Time advanced. New simulated time: {new_dt.isoformat()}",
        "simulated_time": new_dt.isoformat(),
        "is_simulated": True,
    }

@router.post("/clock/reset", dependencies=ADMIN)
def reset_simulated_clock():
    SystemClock.reset()
    now = SystemClock.get_now()
    return {
        "message": "System clock reset to real-time",
        "current_time": now.isoformat(),
        "is_simulated": False,
    }

@router.get("/settings")
def get_system_settings(db: Session = Depends(get_db)):
    return {k: runtime_config.get(k) for k in runtime_config.DEFAULTS}


SLA_AFFECTING_KEYS = {"sla_hours_config", "business_hours_config", "sla_config"}


@router.get("/config")
def get_all_config():
    return {k: runtime_config.get(k) for k in runtime_config.DEFAULTS}


@router.put("/config/{key}")
def update_config(key: str, value: dict = Body(...), db: Session = Depends(get_db), user: AuthUser = Depends(require_roles("admin"))):
    try:
        new_value = runtime_config.set_value(db, key, value, actor=user.email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    recalculated, sla_result = 0, None
    if key in SLA_AFFECTING_KEYS:
        recalculated = SLAEngine.recalculate_open_tickets(db, reason=f"{key} changed")
        sla_result = TicketService.check_all_tickets_sla(db)
    return {"key": key, "value": new_value, "tickets_recalculated": recalculated, "sla_check": sla_result}


@router.post("/config/reset", dependencies=ADMIN)
def reset_config(db: Session = Depends(get_db)):
    runtime_config.reset_all(db)
    return {"message": "All runtime configuration reset to defaults"}


class HolidayRequest(BaseModel):
    name: str
    date: str


@router.get("/holidays")
def list_holidays(db: Session = Depends(get_db)):
    return [{"id": h.id, "name": h.name, "date": h.date} for h in db.query(Holiday).order_by(Holiday.date).all()]


@router.post("/holidays", dependencies=ADMIN)
def add_holiday(req: HolidayRequest, db: Session = Depends(get_db)):
    try:
        datetime.strptime(req.date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    if db.query(Holiday).filter(Holiday.date == req.date).first():
        raise HTTPException(status_code=409, detail="A holiday already exists on that date")
    db.add(Holiday(name=req.name, date=req.date))
    db.commit()
    n = SLAEngine.recalculate_open_tickets(db, reason=f"holiday added {req.date}")
    return {"message": "Holiday added", "tickets_recalculated": n}


@router.delete("/holidays/{holiday_id}", dependencies=ADMIN)
def delete_holiday(holiday_id: int, db: Session = Depends(get_db)):
    h = db.query(Holiday).filter(Holiday.id == holiday_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Holiday not found")
    db.delete(h)
    db.commit()
    n = SLAEngine.recalculate_open_tickets(db, reason="holiday removed")
    return {"message": "Holiday removed", "tickets_recalculated": n}


@router.get("/audit-logs", dependencies=ADMIN)
def audit_logs(event_type: Optional[str] = None, limit: int = 200, db: Session = Depends(get_db)):
    from app.models.system import AuditLog
    q = db.query(AuditLog)
    if event_type:
        q = q.filter(AuditLog.event_type == event_type)
    return [{"id": a.id, "event_type": a.event_type, "actor_id": a.actor_id, "resource_type": a.resource_type,
             "resource_id": a.resource_id, "details": a.details, "created_at": a.created_at.isoformat() if a.created_at else None}
            for a in q.order_by(AuditLog.id.desc()).limit(min(limit, 1000)).all()]


class DemoDataRequest(BaseModel):
    conversations: int = 40
    days: int = 7
    seed: int = 7


@router.post("/demo-data", dependencies=ADMIN)
def create_demo_data(req: DemoDataRequest, db: Session = Depends(get_db)):
    from app.services import demo_data
    if not 1 <= req.conversations <= 300 or not 1 <= req.days <= 60:
        raise HTTPException(status_code=400, detail="conversations must be 1-300 and days 1-60")
    return demo_data.generate(db, req.conversations, req.days, req.seed)


@router.get("/demo-data", dependencies=ADMIN)
def demo_data_status(db: Session = Depends(get_db)):
    from app.services import demo_data
    return demo_data.stats(db)


@router.delete("/demo-data", dependencies=ADMIN)
def delete_demo_data(db: Session = Depends(get_db)):
    from app.services import demo_data
    return {"removed": demo_data.purge(db)}


class AIConnection(BaseModel):
    provider: str
    api_key: Optional[str] = None
    model: str = ""
    base_url: str = ""


def _hint(key: str) -> Optional[str]:
    return f"...{key[-4:]}" if key and len(key) >= 8 else ("saved" if key else None)


def _connection_view():
    from app.services import ai_provider as ap
    saved = ap.load_connection()
    if saved:
        return {"source": "settings", "provider": saved["provider"], "model": saved.get("model", ""), "base_url": saved.get("base_url", ""),
                "key_hint": _hint(saved.get("api_key", ""))}
    try:
        prov = ap.get_llm_provider()
        return {"source": "env", "provider": prov.name, "model": getattr(prov, "model", ""), "base_url": getattr(prov, "base_url", ""), "key_hint": None}
    except ap.ProviderUnavailableError:
        return {"source": "none", "provider": None, "model": "", "base_url": "", "key_hint": None}


@router.get("/ai-connection", dependencies=ADMIN)
def get_ai_connection():
    return _connection_view()


@router.put("/ai-connection")
def set_ai_connection(req: AIConnection, db: Session = Depends(get_db), user: AuthUser = Depends(require_roles("admin"))):
    from app.models.system import SystemSetting, AuditLog
    from app.services import ai_provider as ap
    provider = req.provider.strip().lower()
    if provider not in ("anthropic", "openai", "gemini", "compatible"):
        raise HTTPException(status_code=400, detail="provider must be anthropic, openai, gemini or compatible")
    row = db.query(SystemSetting).filter(SystemSetting.key == ap.CONNECTION_KEY).first()
    old = dict(row.value) if row and isinstance(row.value, dict) else {}
    key = old.get("api_key", "") if req.api_key is None and old.get("provider") == provider else (req.api_key or "").strip()
    if provider != "compatible" and not key:
        raise HTTPException(status_code=400, detail="An API key is required for this provider")
    if provider == "compatible" and (not req.base_url.strip() or not req.model.strip()):
        raise HTTPException(status_code=400, detail="Server URL and model name are required for an OpenAI-compatible server")
    value = {"provider": provider, "api_key": key, "model": req.model.strip(), "base_url": req.base_url.strip()}
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=ap.CONNECTION_KEY, value=value, description="LLM connection (secret)"))
    db.add(AuditLog(event_type="AI_CONNECTION_CHANGED", actor_id=user.email, resource_type="config", resource_id=ap.CONNECTION_KEY,
                    details={"provider": provider, "model": value["model"], "base_url": value["base_url"], "key_changed": key != old.get("api_key", "")},
                    created_at=SystemClock.get_now()))
    db.commit()
    ap.clear_connection_cache()
    return _connection_view()


@router.delete("/ai-connection")
def clear_ai_connection(db: Session = Depends(get_db), user: AuthUser = Depends(require_roles("admin"))):
    from app.models.system import SystemSetting, AuditLog
    from app.services import ai_provider as ap
    db.query(SystemSetting).filter(SystemSetting.key == ap.CONNECTION_KEY).delete()
    db.add(AuditLog(event_type="AI_CONNECTION_REMOVED", actor_id=user.email, resource_type="config", resource_id=ap.CONNECTION_KEY,
                    created_at=SystemClock.get_now()))
    db.commit()
    ap.clear_connection_cache()
    return _connection_view()


@router.post("/ai-connection/test", dependencies=ADMIN)
def test_ai_connection():
    from app.services import ai_provider as ap
    try:
        prov = ap.get_llm_provider()
    except ap.ProviderUnavailableError as e:
        return {"ok": False, "detail": str(e)}
    import time
    t = time.perf_counter()
    try:
        prov.complete("Reply with the single word OK.", [{"role": "user", "content": "ping"}])
    except ap.ProviderUnavailableError as e:
        return {"ok": False, "detail": str(e), "provider": prov.name}
    return {"ok": True, "provider": prov.name, "model": getattr(prov, "model", ""), "seconds": round(time.perf_counter() - t, 2)}
