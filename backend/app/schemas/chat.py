from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

class ChatMessageRequest(BaseModel):
    session_id: Optional[str] = None
    customer_id: Optional[int] = None
    content: str
    language: Optional[str] = None
    region: Optional[str] = "GLOBAL"

class ChatMessageResponse(BaseModel):
    message_id: int
    conversation_id: int
    session_id: str
    sender_type: str
    content: str
    sentiment: Optional[str] = None
    emotion: Optional[str] = None
    confidence: float
    tone: Optional[str] = None
    high_risk_issue: Optional[str] = None
    is_escalated: bool
    escalation_reason: Optional[str] = None
    queue_type: Optional[str] = None
    citations: List[Dict[str, Any]] = []
    ai_error: Optional[str] = None
    ai_status: str = "ok"
    detected_language: Optional[str] = None
    language_confidence: Optional[float] = None
    needs_clarification: bool = False
    is_restored: bool = False
    ticket_number: Optional[str] = None
    ticket_action: Optional[str] = None
    missing_ticket_info: Optional[List[str]] = None
    created_at: str

class ConversationHistoryResponse(BaseModel):
    conversation_id: int
    session_id: str
    status: str
    current_sentiment: str
    current_emotion: str
    risk_level: str
    escalation_status: str
    messages: List[Dict[str, Any]]
