from datetime import timedelta
from typing import List, Dict, Any
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.database import get_db
from app.core.clock import SystemClock
from app.models.ticket import Ticket, Escalation
from app.models.session import Conversation, Message
from app.models.document import Document
from app.models.system import AuditLog

router = APIRouter(prefix="/analytics", tags=["Dashboard & Monitoring Analytics"])

@router.get("/dashboard")
def get_dashboard_metrics(db: Session = Depends(get_db)):
    total_convs = db.query(Conversation).count()
    open_tickets = db.query(Ticket).filter(Ticket.status.in_(["OPEN", "IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED"])).count()
    resolved_tickets = db.query(Ticket).filter(Ticket.status == "RESOLVED").count()
    escalated_tickets = db.query(Ticket).filter(Ticket.status == "ESCALATED").count()
    total_escalations = db.query(Escalation).count()
    breached_tickets = db.query(Ticket).filter(Ticket.sla_breached == True).count()

    total_tickets = db.query(Ticket).count()
    sla_compliance_rate = 100.0
    if total_tickets > 0:
        sla_compliance_rate = round(((total_tickets - breached_tickets) / total_tickets) * 100, 1)

    sentiment_counts = {"Positive": 0, "Neutral": 0, "Negative": 0, "Frustrated": 0, "Urgent": 0, "Sarcastic": 0}
    for sentiment, emotion in db.query(Message.sentiment, Message.emotion).filter(Message.sender_type == "customer").all():
        label = emotion if emotion in ("Frustrated", "Urgent", "Sarcastic") else sentiment
        if label in sentiment_counts:
            sentiment_counts[label] += 1

    now = SystemClock.get_now()
    last_week = db.query(Conversation).filter(Conversation.created_at >= now - timedelta(days=7)).count()
    prev_week = db.query(Conversation).filter(Conversation.created_at >= now - timedelta(days=14),
                                              Conversation.created_at < now - timedelta(days=7)).count()
    conversations_change_pct = round((last_week - prev_week) / prev_week * 100, 1) if prev_week else None

    from app.services import monitoring as _mon
    _m = _mon.summary(db, hours=24 * 30)
    avg_response_seconds = round(_m["avg_latency_ms"] / 1000, 2) if _m["avg_latency_ms"] is not None else None

    recent_audits = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )

    activity_feed = [
        {
            "id": a.id,
            "event_type": a.event_type,
            "actor": a.actor_id,
            "resource": f"{a.resource_type} #{a.resource_id}",
            "details": a.details,
            "timestamp": a.created_at.isoformat() if a.created_at else None,
        }
        for a in recent_audits
    ]

    return {
        "kpis": {
            "total_conversations": total_convs,
            "conversations_change_pct": conversations_change_pct,
            "open_tickets": open_tickets,
            "resolved_tickets": resolved_tickets,
            "escalated_complaints": total_escalations,
            "sla_compliance_rate": sla_compliance_rate,
            "avg_response_time_seconds": avg_response_seconds,
        },
        "sentiment_distribution": [
            {"name": "Positive", "value": sentiment_counts["Positive"], "color": "#10b981"},
            {"name": "Neutral", "value": sentiment_counts["Neutral"], "color": "#64748b"},
            {"name": "Negative", "value": sentiment_counts["Negative"], "color": "#f43f5e"},
            {"name": "Frustrated", "value": sentiment_counts["Frustrated"], "color": "#fb923c"},
            {"name": "Urgent", "value": sentiment_counts["Urgent"], "color": "#e11d48"},
            {"name": "Sarcastic", "value": sentiment_counts["Sarcastic"], "color": "#a855f7"},
        ],
        "activity_feed": activity_feed,
    }

@router.get("/monitoring")
def get_monitoring_metrics(hours: int = 168, db: Session = Depends(get_db)):
    from app.services import monitoring
    now = SystemClock.get_now()
    m = monitoring.summary(db, hours=hours)
    escalations_by_reason = (db.query(Escalation.escalation_reason, func.count(Escalation.id))
                             .group_by(Escalation.escalation_reason).all())
    return {
        "clock": {"current_time": now.isoformat(), "is_simulated": SystemClock.is_simulated(),
                  "is_business_hours": SystemClock.is_business_hours(now),
                  "is_maintenance_window": SystemClock.is_maintenance_window(now)},
        "system_health": {
            "status": "degraded" if m["ai_failure_rate_pct"] > 20 else "healthy",
            "active_knowledge_docs": db.query(Document).filter(Document.active_version_id != None).count(),  # noqa: E711
            "quarantined_docs": db.query(Document).filter(Document.is_quarantined == True).count(),  # noqa: E712
            "total_escalations": db.query(Escalation).count(),
            "error_rate_percentage": round(m["ai_failure_rate_pct"] / 100, 4),
        },
        "metrics": m,
        "latency_trends": m["latency_trends"],
        "escalations_by_reason": [{"reason": r, "count": c} for r, c in escalations_by_reason],
    }
