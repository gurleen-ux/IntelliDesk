from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, JSON, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    skills = Column(JSON, default=list)
    max_capacity = Column(Integer, default=5)
    current_workload = Column(Integer, default=0)
    is_available = Column(Boolean, default=True)
    is_on_call = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="agent_profile")
    assigned_tickets = relationship("Ticket", back_populates="assigned_agent")
    assigned_escalations = relationship("Escalation", back_populates="assigned_on_call_agent")
