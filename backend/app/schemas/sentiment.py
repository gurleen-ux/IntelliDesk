from typing import List, Optional, Dict, Any
from pydantic import BaseModel

class SentimentResult(BaseModel):
    sentiment: str
    emotion: str
    confidence: float
    is_sarcastic: bool
    is_urgent: bool
    is_repeated_negative: bool
    intent: str
    high_risk_issue: Optional[str] = None
    recommended_tone: str
    explanation: Optional[str] = None

class EscalationDecision(BaseModel):
    should_escalate: bool
    reason: Optional[str] = None
    triggered_condition: Optional[str] = None
    priority: str = "NORMAL"
    queue_type: str = "standard"
    summary: Optional[str] = None
