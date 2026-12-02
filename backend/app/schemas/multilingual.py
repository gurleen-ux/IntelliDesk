from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class LanguageDetectionResult(BaseModel):
    detected_language: str
    confidence: float
    is_code_switched: bool
    code_switch_dialects: List[str] = []
    preserved_entities: Dict[str, Any] = {}

class MultilingualChatRequest(BaseModel):
    session_id: Optional[str] = None
    customer_id: int
    content: str
    language_override: Optional[str] = None

class MultilingualChatResponse(BaseModel):
    conversation_id: int
    session_id: str
    detected_language: str
    is_code_switched: bool
    confidence: float
    bot_response: str
    context_turn_count: int
    resolved_intent: str
    preserved_entities: Dict[str, Any]
    session_status: str
