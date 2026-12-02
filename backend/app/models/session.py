import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, Float, Text, JSON, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

def generate_uuid() -> str:
    return str(uuid.uuid4())

class Session(Base):
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    session_token = Column(String(255), unique=True, index=True, default=generate_uuid)
    language = Column(String(10), default="en")
    is_active = Column(Boolean, default=True)
    last_activity_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expired_at = Column(DateTime(timezone=True), nullable=True)
    restored_at = Column(DateTime(timezone=True), nullable=True)
    summary = Column(Text, nullable=True)
    meta_data = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    customer = relationship("Customer", back_populates="sessions")
    conversations = relationship("Conversation", back_populates="session")

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    channel = Column(String(50), default="web_chat")
    status = Column(String(50), default="active")
    current_sentiment = Column(String(50), default="Neutral")
    current_emotion = Column(String(50), default="Neutral")
    risk_level = Column(String(50), default="Normal")
    escalation_status = Column(String(50), default="None")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", order_by="Message.created_at, Message.id")
    tickets = relationship("Ticket", back_populates="conversation")
    escalations = relationship("Escalation", back_populates="conversation")

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False, index=True)
    sender_type = Column(String(50), nullable=False)
    sender_id = Column(String(100), nullable=True)
    content = Column(Text, nullable=False)
    original_language = Column(String(10), default="en")
    detected_language = Column(String(10), default="en")
    sentiment = Column(String(50), nullable=True)
    emotion = Column(String(50), nullable=True)
    confidence = Column(Float, default=1.0)
    tone = Column(String(50), nullable=True)
    entities = Column(JSON, default=dict)
    citations = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="messages")
