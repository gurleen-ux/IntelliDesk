from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.clock import SystemClock
from app.models.ticket import Ticket, TicketHistory
from app.models.agent import Agent
from app.schemas.ticket import (
    TicketCreateRequest, 
    TicketUpdateRequest, 
    TicketResponse, 
    TicketHistoryResponse, 
    MissingInfoValidation
)
from app.services.ticket import TicketService


def _iso(dt):
    if dt is None:
        return None
    from datetime import timezone as _tz
    return (dt if dt.tzinfo else dt.replace(tzinfo=_tz.utc)).isoformat()


def ticket_to_response(t) -> TicketResponse:
    return TicketResponse(
        id=t.id, ticket_number=t.ticket_number, conversation_id=t.conversation_id, customer_id=t.customer_id,
        customer_name=t.customer.name if t.customer else None, customer_email=t.customer.email if t.customer else None,
        assigned_agent_id=t.assigned_agent_id, assigned_agent_name=t.assigned_agent.name if t.assigned_agent else None,
        title=t.title, description=t.description, category=t.category, priority=t.priority, status=t.status,
        severity=t.severity, customer_impact=t.customer_impact, sla_hours=t.sla_hours,
        sla_deadline=_iso(t.sla_deadline),
        sla_warning_sent=t.sla_warning_sent, sla_breached=t.sla_breached, is_duplicate=t.is_duplicate,
        duplicate_of_id=t.duplicate_of_id, parent_ticket_id=t.parent_ticket_id,
        handoff_summary_masked=t.handoff_summary_masked, order_id=t.order_id, product=t.product,
        contact_email=t.contact_email, contact_phone=t.contact_phone, evidence=t.evidence, sentiment=t.sentiment,
        routing_note=t.routing_note, created_at=_iso(t.created_at), updated_at=_iso(t.updated_at),
    )

router = APIRouter(prefix="/tickets", tags=["Ticket Management & SLA"])

@router.post("/validate-info", response_model=MissingInfoValidation)
def validate_ticket_info(
    category: str, 
    description: str, 
    order_id: Optional[str] = None
):
    return TicketService.validate_mandatory_information(
        category=category, 
        order_id=order_id, 
        description=description
    )

@router.post("/create", response_model=TicketResponse)
def create_ticket(req: TicketCreateRequest, db: Session = Depends(get_db)):
    validation = TicketService.validate_mandatory_information(
        category=req.category,
        order_id=req.order_id,
        description=req.description,
    )
    if not validation.is_valid:
        raise HTTPException(
            status_code=400, 
            detail={
                "error": "MISSING_MANDATORY_INFO",
                "missing_fields": validation.missing_fields,
                "message": validation.prompt_message,
            }
        )

    ticket = TicketService.create_ticket(
        db=db,
        customer_id=req.customer_id,
        title=req.title,
        description=req.description,
        category=req.category,
        conversation_id=req.conversation_id,
        severity=req.severity,
        customer_impact=req.customer_impact,
        order_id=req.order_id,
        contact_phone=req.contact_phone,
        contact_email=req.contact_email,
        product=req.product,
    )

    agent_name = ticket.assigned_agent.name if ticket.assigned_agent else None
    customer_name = ticket.customer.name if ticket.customer else None
    customer_email = ticket.customer.email if ticket.customer else None

    return ticket_to_response(ticket)

@router.get("", response_model=List[TicketResponse])
def list_tickets(
    priority: Optional[str] = None,
    status: Optional[str] = None,
    assigned_agent_id: Optional[int] = None,
    category: Optional[str] = None,
    customer_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Ticket)
    if priority:
        query = query.filter(Ticket.priority == priority)
    if status:
        query = query.filter(Ticket.status == status)
    if assigned_agent_id:
        query = query.filter(Ticket.assigned_agent_id == assigned_agent_id)
    if category:
        query = query.filter(Ticket.category == category)
    if customer_id:
        query = query.filter(Ticket.customer_id == customer_id)

    tickets = query.order_by(Ticket.created_at.desc()).all()
    results = []
    for t in tickets:
        results.append(ticket_to_response(t))
    return results

@router.get("/{ticket_id}", response_model=TicketResponse)
def get_ticket_details(ticket_id: int, db: Session = Depends(get_db)):
    t = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return ticket_to_response(t)

@router.get("/{ticket_id}/history", response_model=List[TicketHistoryResponse])
def get_ticket_history(ticket_id: int, db: Session = Depends(get_db)):
    entries = (
        db.query(TicketHistory)
        .filter(TicketHistory.ticket_id == ticket_id)
        .order_by(TicketHistory.created_at.asc())
        .all()
    )
    return [
        TicketHistoryResponse(
            id=h.id,
            ticket_id=h.ticket_id,
            actor_id=h.actor_id,
            actor_role=h.actor_role,
            action=h.action,
            from_state=h.from_state,
            to_state=h.to_state,
            notes=h.notes,
            created_at=h.created_at.isoformat(),
        )
        for h in entries
    ]

@router.patch("/{ticket_id}", response_model=TicketResponse)
def update_ticket(ticket_id: int, req: TicketUpdateRequest, db: Session = Depends(get_db)):
    now = SystemClock.get_now()
    t = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")

    old_status = t.status
    if req.status and req.status != t.status:
        t.status = req.status
        hist = TicketHistory(
            ticket_id=t.id,
            actor_role="agent",
            action="status_changed",
            from_state=old_status,
            to_state=req.status,
            notes=req.notes or f"Status changed from {old_status} to {req.status}",
            created_at=now,
        )
        db.add(hist)

    if req.assigned_agent_id and req.assigned_agent_id != t.assigned_agent_id:
        agent = db.query(Agent).filter(Agent.id == req.assigned_agent_id).first()
        if agent:
            t.assigned_agent_id = agent.id
            hist = TicketHistory(
                ticket_id=t.id,
                actor_role="agent",
                action="agent_reassigned",
                notes=f"Reassigned to agent: {agent.name}",
                created_at=now,
            )
            db.add(hist)

    db.commit()
    db.refresh(t)
    return get_ticket_details(t.id, db)

@router.post("/check-sla")
def trigger_sla_compliance_check(db: Session = Depends(get_db)):
    stats = TicketService.check_all_tickets_sla(db)
    return {
        "status": "success",
        "warnings_sent": stats["warnings_sent"],
        "breaches_escalated": stats["breaches_escalated"],
        "checked_at": SystemClock.get_now().isoformat(),
    }
