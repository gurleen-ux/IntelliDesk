from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel

class ExtractedEntities(BaseModel):
    order_id: Optional[str] = None
    invoice_date: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    product: Optional[str] = None
    error_code: Optional[str] = None

class OCRUploadResponse(BaseModel):
    upload_id: int
    file_name: str
    file_type: str
    file_size: int
    ocr_status: str
    extracted_text: Optional[str] = None
    extracted_data: ExtractedEntities
    confidence: float
    is_blurry: bool
    blur_score: float
    conflict_detected: bool
    conflict_notes: Optional[str] = None
    prompt_injection_detected: bool
    expires_at: Optional[str] = None
    status_message: Optional[str] = None
    job_status: Optional[str] = None
    message: str

class RetentionCleanupResponse(BaseModel):
    status: str
    files_deleted: int
    retention_cutoff: str
