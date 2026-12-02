from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.database import get_db
from app.core.deps import AuthUser, require_roles
from app.models.system import AuditLog
from app.models.ticket import Escalation

router = APIRouter(prefix="/escalations", tags=["Escalations"], dependencies=[Depends(require_roles("agent", "admin"))])
STATUSES = {"OPEN", "ACKNOWLEDGED", "RESOLVED"}


def _iso(dt):
    from datetime import timezone
    return None if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _row(e: Escalation) -> dict:
    return {"id": e.id, "conversation_id": e.conversation_id, "ticket_id": e.ticket_id, "reason": e.escalation_reason,
            "trigger_condition": e.triggered_condition, "summary": e.conversation_summary, "priority": e.priority,
            "destination": e.destination, "status": e.status or "OPEN", "is_after_hours": e.is_after_hours,
            "created_at": _iso(e.created_at)}


@router.get("")
def list_escalations(status: Optional[str] = None, priority: Optional[str] = None, limit: int = 200, db: Session = Depends(get_db)):
    q = db.query(Escalation)
    if status:
        q = q.filter(Escalation.status == status.upper())
    if priority:
        q = q.filter(Escalation.priority == priority.upper())
    return [_row(e) for e in q.order_by(Escalation.id.desc()).limit(min(limit, 500)).all()]


class StatusUpdate(BaseModel):
    status: str


@router.patch("/{escalation_id}")
def update_escalation(escalation_id: int, body: StatusUpdate, db: Session = Depends(get_db),
                      user: AuthUser = Depends(require_roles("agent", "admin"))):
    status = body.status.upper()
    if status not in STATUSES:
        raise HTTPException(status_code=400, detail=f"status must be one of {sorted(STATUSES)}")
    e = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Escalation not found")
    before = e.status
    e.status, e.resolved = status, status == "RESOLVED"
    db.add(AuditLog(event_type="ESCALATION_STATUS_CHANGED", actor_id=user.email, resource_type="escalation",
                    resource_id=str(e.id), details={"from": before, "to": status}, created_at=SystemClock.get_now()))
    db.commit()
    return _row(e)
