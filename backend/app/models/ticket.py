from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, Float, Text, JSON, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_number = Column(String(50), unique=True, index=True, nullable=False)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    assigned_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)

    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(100), default="General")
    priority = Column(String(50), default="MEDIUM")
    status = Column(String(50), default="OPEN")

    severity = Column(Integer, default=2)
    customer_impact = Column(Integer, default=2)
    waiting_time_hours = Column(Float, default=0.0)

    sla_hours = Column(Float, default=24.0)
    sla_deadline = Column(DateTime(timezone=True), nullable=True)
    sla_warning_sent = Column(Boolean, default=False)
    sla_breached = Column(Boolean, default=False)

    order_id = Column(String(100), nullable=True)
    product = Column(String(150), nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(50), nullable=True)
    evidence = Column(JSON, nullable=True)
    sentiment = Column(String(50), nullable=True)
    routing_note = Column(String(255), nullable=True)

    handoff_summary_masked = Column(Text, nullable=True)

    parent_ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    is_duplicate = Column(Boolean, default=False)
    duplicate_of_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="tickets")
    customer = relationship("Customer", back_populates="tickets")
    assigned_agent = relationship("Agent", back_populates="assigned_tickets")
    history = relationship("TicketHistory", back_populates="ticket", order_by="TicketHistory.created_at")
    escalation = relationship("Escalation", back_populates="ticket", uselist=False)
    sla_record = relationship("SLARecord", back_populates="ticket", uselist=False)

class TicketHistory(Base):
    __tablename__ = "ticket_history"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False, index=True)
    actor_id = Column(String(100), nullable=True)
    actor_role = Column(String(50), default="system")
    action = Column(String(100), nullable=False)
    from_state = Column(String(50), nullable=True)
    to_state = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    ticket = relationship("Ticket", back_populates="history")

class Escalation(Base):
    __tablename__ = "escalations"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    escalation_reason = Column(String(255), nullable=False)
    triggered_condition = Column(String(255), nullable=False)
    conversation_summary = Column(Text, nullable=False)
    priority = Column(String(50), default="CRITICAL")
    is_after_hours = Column(Boolean, default=False)
    assigned_on_call_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    resolved = Column(Boolean, default=False)
    destination = Column(String(100), nullable=True)
    status = Column(String(30), default="OPEN")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="escalations")
    ticket = relationship("Ticket", back_populates="escalation")
    assigned_on_call_agent = relationship("Agent", back_populates="assigned_escalations")

class SLARecord(Base):
    __tablename__ = "sla_records"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False, unique=True)
    policy_name = Column(String(100), default="Standard SLA")
    allowed_hours = Column(Float, default=24.0)
    elapsed_business_seconds = Column(Float, default=0.0)
    is_75_warning = Column(Boolean, default=False)
    is_breached = Column(Boolean, default=False)
    breached_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    ticket = relationship("Ticket", back_populates="sla_record")
