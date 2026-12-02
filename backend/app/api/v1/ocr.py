from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core import runtime_config
from app.core.clock import SystemClock
from app.models.upload import Upload
from app.schemas.ocr import OCRUploadResponse, ExtractedEntities, RetentionCleanupResponse
from app.services.ocr import OCRProcessingService
from app.core.deps import AuthUser, get_current_user, require_roles
from app.models.session import Conversation, Message
from app.models.upload import FileProcessingJob

router = APIRouter(prefix="/ocr", tags=["Multimodal AI & OCR"])


def _job_status(db, upload_id):
    j = db.query(FileProcessingJob).filter(FileProcessingJob.upload_id == upload_id).order_by(FileProcessingJob.id.desc()).first()
    return j.status if j else None

@router.post("/upload", response_model=OCRUploadResponse)
async def upload_document_or_image(
    file: UploadFile = File(...),
    customer_claim: Optional[str] = Form(None),
    conversation_id: Optional[int] = Form(None),
    simulated_delay_seconds: Optional[float] = Form(0.0),
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
):
    if conversation_id is not None:
        conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if not conv or (user.role == "customer" and conv.customer_id != user.customer_id):
            raise HTTPException(status_code=404, detail="Conversation not found")
        if not customer_claim:
            msgs = (db.query(Message).filter(Message.conversation_id == conversation_id, Message.sender_type == "customer")
                    .order_by(Message.id.desc()).limit(6).all())
            customer_claim = " ".join(m.content for m in reversed(msgs)) or None
    elif user.role == "customer" and not user.auth_disabled:
        raise HTTPException(status_code=400, detail="conversation_id is required")
    max_bytes = int(runtime_config.get("ocr_config")["max_upload_mb"]) * 1024 * 1024
    try:
        content = await file.read(max_bytes + 1)
        content_type = file.content_type or "application/octet-stream"
        filename = file.filename or "upload.bin"

        upload_rec = OCRProcessingService.process_upload(
            db=db,
            filename=filename,
            content=content,
            content_type=content_type,
            customer_claim=customer_claim,
            conversation_id=conversation_id,
            simulated_duration_seconds=simulated_delay_seconds or 0.0,
        )

        extracted_dict = upload_rec.extracted_data or {}
        extracted_obj = ExtractedEntities(**extracted_dict)

        msg = upload_rec.status_message or "Document processed successfully."
        if upload_rec.ocr_status == "BACKGROUND":
            msg = "Processing exceeds 30s. Task moved to background queue; you will be notified upon completion."
        elif upload_rec.ocr_status in ("REJECTED", "FAILED", "RETRY"):
            msg = upload_rec.status_message or "File could not be processed."
        elif upload_rec.conflict_detected:
            msg = f"Discrepancy Detected: {upload_rec.conflict_notes}. Please confirm the correct details."
        elif upload_rec.is_blurry:
            msg = "Warning: Upload appears blurry or low quality. Please provide a clearer screenshot if details are missing."

        return OCRUploadResponse(
            upload_id=upload_rec.id,
            file_name=upload_rec.file_name,
            file_type=upload_rec.file_type,
            file_size=upload_rec.file_size,
            ocr_status=upload_rec.ocr_status,
            extracted_text=upload_rec.ocr_text,
            extracted_data=extracted_obj,
            confidence=upload_rec.confidence,
            is_blurry=upload_rec.is_blurry,
            blur_score=upload_rec.blur_score,
            conflict_detected=upload_rec.conflict_detected,
            conflict_notes=upload_rec.conflict_notes,
            prompt_injection_detected=upload_rec.prompt_injection_detected,
            expires_at=upload_rec.expires_at.isoformat() if upload_rec.expires_at else None,
            status_message=upload_rec.status_message,
            job_status=_job_status(db, upload_rec.id),
            message=msg,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{upload_id}", response_model=OCRUploadResponse)
def get_upload_status(upload_id: int, db: Session = Depends(get_db), user: AuthUser = Depends(get_current_user)):
    u = db.query(Upload).filter(Upload.id == upload_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Upload not found")
    if user.role == "customer":
        conv = db.query(Conversation).filter(Conversation.id == u.conversation_id).first() if u.conversation_id else None
        if not conv or conv.customer_id != user.customer_id:
            raise HTTPException(status_code=404, detail="Upload not found")

    extracted_dict = u.extracted_data or {}
    extracted_obj = ExtractedEntities(**extracted_dict)

    return OCRUploadResponse(
        upload_id=u.id,
        file_name=u.file_name,
        file_type=u.file_type,
        file_size=u.file_size,
        ocr_status=u.ocr_status,
        extracted_text=u.ocr_text,
        extracted_data=extracted_obj,
        confidence=u.confidence,
        is_blurry=u.is_blurry,
        blur_score=u.blur_score,
        conflict_detected=u.conflict_detected,
        conflict_notes=u.conflict_notes,
        prompt_injection_detected=u.prompt_injection_detected,
        expires_at=u.expires_at.isoformat() if u.expires_at else None,
        status_message=u.status_message,
        job_status=_job_status(db, u.id),
        message=u.status_message or "Upload retrieved.",
    )

@router.post("/process-queue", dependencies=[Depends(require_roles("agent", "admin"))])
def process_background_queue(db: Session = Depends(get_db)):
    return {"jobs_run": OCRProcessingService.process_queue(db)}


@router.post("/cleanup-expired", response_model=RetentionCleanupResponse, dependencies=[Depends(require_roles("admin"))])
def cleanup_expired_uploads(db: Session = Depends(get_db)):
    deleted_count = OCRProcessingService.cleanup_expired_files(db)
    now = SystemClock.get_now()
    return RetentionCleanupResponse(
        status="success",
        files_deleted=deleted_count,
        retention_cutoff=now.isoformat(),
    )
