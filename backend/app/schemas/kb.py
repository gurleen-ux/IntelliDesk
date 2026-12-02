from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

class DocumentIngestRequest(BaseModel):
    title: str
    category: str = "policy"
    access_level: str = "public"
    region: str = "GLOBAL"
    product: str = "All"
    content: str
    file_type: str = "markdown"
    effective_date: Optional[str] = None
    expiry_date: Optional[str] = None
    force_activation: bool = False

class RollbackRequest(BaseModel):
    target_version_number: int
    reason: Optional[str] = "Manual administrative rollback"

class RAGQueryRequest(BaseModel):
    question: str
    customer_region: str = "GLOBAL"
    user_access_level: str = "customer"
    product: Optional[str] = "All"
    target_date: Optional[str] = None

class CitationItem(BaseModel):
    document_title: str
    version: int
    section: str
    region: str
    snippet: str

class RAGQueryResponse(BaseModel):
    question: str
    answer: str
    citations: List[CitationItem] = []
    grounding_score: float
    is_refusal: bool = False
    policy_date_used: str
    temporal_mode: str

class DocumentResponse(BaseModel):
    id: int
    title: str
    slug: str
    category: str
    access_level: str
    region: str
    product: str
    active_version_id: Optional[int] = None
    active_version_number: Optional[int] = None
    current_hash: Optional[str] = None
    is_quarantined: bool
    quarantine_reason: Optional[str] = None
    created_at: str
    updated_at: str
