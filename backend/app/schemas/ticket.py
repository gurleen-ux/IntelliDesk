from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

class TicketCreateRequest(BaseModel):
    conversation_id: Optional[int] = None
    customer_id: int
    title: str
    description: str
    category: str = "General"
    order_id: Optional[str] = None
    product: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    severity: int = Field(default=2, ge=1, le=5)
    customer_impact: int = Field(default=2, ge=1, le=5)

class TicketUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_agent_id: Optional[int] = None
    priority: Optional[str] = None
    notes: Optional[str] = None

class TicketResponse(BaseModel):
    id: int
    ticket_number: str
    conversation_id: Optional[int] = None
    customer_id: int
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    assigned_agent_id: Optional[int] = None
    assigned_agent_name: Optional[str] = None
    title: str
    description: str
    category: str
    priority: str
    status: str
    severity: int
    customer_impact: int
    sla_hours: float
    sla_deadline: Optional[str] = None
    sla_warning_sent: bool
    sla_breached: bool
    is_duplicate: bool
    duplicate_of_id: Optional[int] = None
    parent_ticket_id: Optional[int] = None
    handoff_summary_masked: Optional[str] = None
    order_id: Optional[str] = None
    product: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    evidence: Optional[List[Dict[str, Any]]] = None
    sentiment: Optional[str] = None
    routing_note: Optional[str] = None
    created_at: str
    updated_at: str

class TicketHistoryResponse(BaseModel):
    id: int
    ticket_id: int
    actor_id: Optional[str] = None
    actor_role: str
    action: str
    from_state: Optional[str] = None
    to_state: Optional[str] = None
    notes: Optional[str] = None
    created_at: str

class MissingInfoValidation(BaseModel):
    is_valid: bool
    missing_fields: List[str] = []
    prompt_message: Optional[str] = None
