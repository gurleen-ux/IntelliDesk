from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, Text, JSON, Boolean, ForeignKey, DateTime
from app.core.database import Base


class KBUpdateJob(Base):
    __tablename__ = "kb_update_jobs"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    title = Column(String(255), nullable=False)
    file_hash = Column(String(64), nullable=True, index=True)
    payload = Column(JSON, nullable=False)
    source = Column(String(30), default="upload")
    status = Column(String(30), default="PENDING", index=True)
    attempts = Column(Integer, default=0)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    version_id = Column(Integer, ForeignKey("document_versions.id"), nullable=True)
    created_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class MonitoringEvent(Base):
    __tablename__ = "monitoring_events"

    id = Column(Integer, primary_key=True, index=True)
    metric = Column(String(50), nullable=False, index=True)
    value = Column(Float, default=0.0)
    label = Column(String(100), nullable=True)
    is_demo = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
