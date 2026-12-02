from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, Float, Text, JSON, ForeignKey, DateTime
from app.core.database import Base

class Upload(Base):
    __tablename__ = "uploads"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_size = Column(Integer, default=0)
    file_path = Column(String(500), nullable=False)

    ocr_status = Column(String(50), default="PENDING")
    ocr_text = Column(Text, nullable=True)
    extracted_data = Column(JSON, default=dict)
    confidence = Column(Float, default=1.0)

    is_blurry = Column(Boolean, default=False)
    blur_score = Column(Float, default=0.0)
    conflict_detected = Column(Boolean, default=False)
    conflict_notes = Column(Text, nullable=True)
    prompt_injection_detected = Column(Boolean, default=False)

    customer_claim = Column(Text, nullable=True)
    status_message = Column(Text, nullable=True)

    is_deleted = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FileProcessingJob(Base):
    __tablename__ = "file_processing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    upload_id = Column(Integer, ForeignKey("uploads.id"), nullable=False, index=True)
    status = Column(String(20), default="QUEUED", index=True)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    next_attempt_at = Column(DateTime(timezone=True), nullable=True)
    ready_at = Column(DateTime(timezone=True), nullable=True)
    was_background = Column(Boolean, default=False)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
