import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.models.session import Conversation
from app.models.ticket import Escalation, Ticket, TicketHistory
from app.services.ticket import TicketService

WANTS_HUMAN_RE = re.compile(
    r"\b(human|real person|live agent|an agent|speak to (a|an|someone)|talk to (a|an|someone)|representative|supervisor|"
    r"manager|(raise|create|open|file|log)\s+(a\s+)?(ticket|complaint)|escalate)\b", re.IGNORECASE)
SHIPPING_RE = re.compile(r"\b(order|delivery|deliver|shipped|shipping|package|parcel|arrive|arrived|tracking)\b", re.IGNORECASE)
OPEN_STATES = ["OPEN", "IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED"]


def wants_human(text: str) -> bool:
    return bool(WANTS_HUMAN_RE.search(text))


def infer_category(intent: str, text: str) -> str:
    if intent in ("Billing", "Technical", "AccountSecurity", "Legal"):
        return intent
    if SHIPPING_RE.search(text):
        return "Shipping"
    return "General"


def severity_for(sentiment_res) -> int:
    if sentiment_res.high_risk_issue in ("AccountCompromise", "SeriousSecurityIssue", "LegalThreat"):
        return 5
    if sentiment_res.high_risk_issue:
        return 4
    if sentiment_res.is_urgent:
        return 4
    if sentiment_res.sentiment == "Negative":
        return 3
    return 2


def handle_ticketing(db: Session, conv: Conversation, customer_id: int, content: str, sentiment_res, escalation_dec,
                     escalation_record: Optional[Escalation], tracked_slots: Dict[str, Any],
                     history: List[Dict[str, Any]], evidence: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    if not (escalation_dec.should_escalate or wants_human(content)):
        return {"action": "none", "ticket": None}

    category = infer_category(sentiment_res.intent, content)
    texts = [m["content"] for m in history if m.get("sender_type") == "customer"][-3:] + [content]
    description = " | ".join(texts)
    order_id = tracked_slots.get("order_id")

    check = TicketService.validate_mandatory_information(category, order_id, description)
    if not check.is_valid:
        return {"action": "needs_info", "ticket": None, "missing": check.missing_fields, "prompt": check.prompt_message}

    now = SystemClock.get_now()
    severity = severity_for(sentiment_res)
    open_here = db.query(Ticket).filter(Ticket.conversation_id == conv.id, Ticket.status.in_(OPEN_STATES)).all()
    same = [t for t in open_here if t.category == category]
    if same:
        t = same[0]
        if severity > t.severity:
            t.severity = severity
        db.add(TicketHistory(ticket_id=t.id, actor_role="customer", action="customer_follow_up",
                             notes=f"Customer follow-up: {TicketService_mask(content)}", created_at=now))
        if evidence:
            t.evidence = (t.evidence or []) + [e for e in evidence if e not in (t.evidence or [])]
        db.commit()
        return {"action": "updated", "ticket": t}

    open_all = db.query(Ticket).filter(Ticket.customer_id == customer_id, Ticket.status.in_(OPEN_STATES)).all()
    if order_id:
        for t in open_all:
            if t.order_id == order_id and t.category == category:
                db.add(TicketHistory(ticket_id=t.id, actor_role="customer", action="duplicate_request",
                                     notes="Customer raised the same issue again in a new conversation", created_at=now))
                db.commit()
                return {"action": "duplicate", "ticket": t}

    title = f"{category}: {content[:70]}"
    ticket = TicketService.create_ticket(
        db=db, customer_id=customer_id, title=title, description=description, category=category,
        conversation_id=conv.id, severity=severity, order_id=order_id,
        sentiment=sentiment_res.emotion if sentiment_res.emotion in ("Frustrated", "Sarcastic", "Urgent") else sentiment_res.sentiment,
        evidence=evidence or [])
    if escalation_record is not None and escalation_record.ticket_id is None:
        escalation_record.ticket_id = ticket.id
        db.commit()
    return {"action": "created", "ticket": ticket}


def TicketService_mask(text: str) -> str:
    from app.services.ticket import PIIMasker
    return PIIMasker.mask_all(text)


def ticket_fact(result: Dict[str, Any]) -> Optional[str]:
    a, t = result["action"], result.get("ticket")
    if a == "created":
        who = t.assigned_agent.name if t.assigned_agent else None
        return (f"- Support ticket {t.ticket_number} was created (priority {t.priority}, SLA {t.sla_hours}h). "
                + (f"It is assigned to {who}." if who else f"It is waiting in the queue ({t.routing_note}). No agent is assigned yet."))
    if a == "updated":
        return f"- Existing open ticket {t.ticket_number} was updated with this message. No new ticket was created."
    if a == "duplicate":
        return f"- The customer already has open ticket {t.ticket_number} for this order; it was noted there. No new ticket was created."
    if a == "needs_info":
        return f"- A ticket could NOT be created yet because mandatory information is missing: {', '.join(result['missing'])}. Ask the customer for it."
    return None
