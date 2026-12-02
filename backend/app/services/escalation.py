from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from app.core.clock import SystemClock
from app.core import runtime_config
from app.models.ticket import Escalation, Ticket
from app.models.agent import Agent
from app.models.session import Conversation
from app.models.system import AuditLog
from app.schemas.sentiment import SentimentResult, EscalationDecision

class EscalationEngine:

    @classmethod
    def evaluate_message_escalation(
        cls,
        sentiment_res: SentimentResult,
        conversation_summary: str,
        is_business_hours: Optional[bool] = None,
    ) -> EscalationDecision:
        now = SystemClock.get_now()
        if is_business_hours is None:
            is_business_hours = SystemClock.is_business_hours(now)

        if sentiment_res.high_risk_issue:
            priority = "CRITICAL" if sentiment_res.high_risk_issue in ["AccountCompromise", "SeriousSecurityIssue", "LegalThreat"] else "HIGH"
            
            queue_type = "standard"
            if not is_business_hours:
                queue_type = "on_call_queue"

            return EscalationDecision(
                should_escalate=True,
                reason=f"High Risk Detected: {sentiment_res.high_risk_issue}",
                triggered_condition=f"HIGH_RISK_{sentiment_res.high_risk_issue.upper()}",
                priority=priority,
                queue_type=queue_type,
                summary=conversation_summary or f"Critical high-risk issue flagged: {sentiment_res.high_risk_issue}",
            )

        summary_lower = (conversation_summary or "").lower()
        is_severe_frustration = sentiment_res.emotion == "Frustrated" and (
            "nobody is helping" in summary_lower or "extremely frustrated" in summary_lower
        )
        if sentiment_res.is_repeated_negative or is_severe_frustration:
            priority = "HIGH"
            queue_type = "standard" if is_business_hours else ("on_call_queue" if sentiment_res.is_urgent else "scheduled_next_day")
            reason_text = "Severe customer frustration / unresolved support blockage" if is_severe_frustration else "Repeated customer negative messages / severe frustration"
            cond_text = "SEVERE_CUSTOMER_FRUSTRATION" if is_severe_frustration else "REPEATED_NEGATIVE_SENTIMENT"
            return EscalationDecision(
                should_escalate=True,
                reason=reason_text,
                triggered_condition=cond_text,
                priority=priority,
                queue_type=queue_type,
                summary=conversation_summary or "Customer frustration flagged for supervisor intervention",
            )

        if not is_business_hours and sentiment_res.is_urgent:
            return EscalationDecision(
                should_escalate=True,
                reason="Urgent complaint received outside business hours",
                triggered_condition="OFF_HOURS_URGENT",
                priority="HIGH",
                queue_type="on_call_queue",
                summary=conversation_summary or "Customer requested urgent resolution during off-hours",
            )

        if not is_business_hours:
            return EscalationDecision(
                should_escalate=False,
                reason="Normal complaint received outside business hours",
                triggered_condition="OFF_HOURS_NORMAL",
                priority="NORMAL",
                queue_type="scheduled_next_day",
                summary=conversation_summary or "Scheduled for processing on the next working day",
            )

        return EscalationDecision(
            should_escalate=False,
            reason=None,
            triggered_condition="STANDARD_RESOLUTION",
            priority="NORMAL",
            queue_type="standard",
            summary=conversation_summary,
        )

    @classmethod
    def check_unresolved_negative_conversations(cls, db: Session) -> int:
        now = SystemClock.get_now()
        minutes = int(runtime_config.get("escalation_config")["unresolved_negative_minutes"])
        threshold_time = now - timedelta(minutes=minutes)

        candidate_convs = db.query(Conversation).filter(
            Conversation.status.in_(["active", "waiting_agent"]),
            Conversation.current_sentiment == "Negative",
            Conversation.escalation_status != "Escalated",
        ).all()

        escalated_count = 0
        for conv in candidate_convs:
            from app.models.session import Message
            first_neg = (db.query(Message).filter(Message.conversation_id == conv.id, Message.sender_type == "customer",
                                                  Message.sentiment == "Negative").order_by(Message.created_at.asc()).first())
            created = first_neg.created_at if first_neg and first_neg.created_at else conv.created_at
            if created is None:
                continue
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            
            if created <= threshold_time:
                cls.record_escalation(
                    db=db,
                    conversation=conv,
                    reason=f"Negative conversation unresolved for more than {minutes} minutes",
                    condition=f"UNRESOLVED_NEGATIVE_{minutes}MIN",
                    priority="HIGH",
                    summary=f"Conversation #{conv.id} has had negative sentiment for > {minutes} minutes without resolution.",
                )
                conv.escalation_status = "Escalated"
                conv.status = "escalated"
                escalated_count += 1

        if escalated_count > 0:
            db.commit()

        return escalated_count

    @classmethod
    def record_escalation(
        cls,
        db: Session,
        conversation: Optional[Conversation] = None,
        ticket: Optional[Ticket] = None,
        reason: str = "Automated Escalation",
        condition: str = "MANUAL_OR_TRIGGER",
        priority: str = "HIGH",
        summary: str = "",
        is_after_hours: Optional[bool] = None,
    ) -> Escalation:
        now = SystemClock.get_now()
        if is_after_hours is None:
            is_after_hours = not SystemClock.is_business_hours(now)

        on_call_agent = None
        if is_after_hours:
            on_call_agent = db.query(Agent).filter(Agent.is_on_call == True).first()

        destination = f"on_call:{on_call_agent.name}" if on_call_agent else ("senior_support" if priority in ("HIGH", "CRITICAL") else "support_queue")
        escalation = Escalation(
            conversation_id=conversation.id if conversation else None,
            ticket_id=ticket.id if ticket else None,
            escalation_reason=reason,
            triggered_condition=condition,
            conversation_summary=summary,
            priority=priority,
            is_after_hours=is_after_hours,
            assigned_on_call_agent_id=on_call_agent.id if on_call_agent else None,
            resolved=False,
            destination=destination,
            status="OPEN",
            created_at=now,
        )
        db.add(escalation)

        audit = AuditLog(
            event_type="ESCALATION_TRIGGERED",
            actor_id="system_escalation_engine",
            resource_type="conversation" if conversation else "ticket",
            resource_id=str(conversation.id if conversation else (ticket.id if ticket else 0)),
            details={
                "reason": reason,
                "condition": condition,
                "priority": priority,
                "is_after_hours": is_after_hours,
                "on_call_agent": on_call_agent.email if on_call_agent else None,
            },
            created_at=now,
        )
        db.add(audit)
        db.commit()
        db.refresh(escalation)
        return escalation
