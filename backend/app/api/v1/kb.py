from typing import Optional, List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import AuthUser, get_current_user, require_roles
from app.core.clock import SystemClock
from app.models.document import Document, DocumentVersion
from app.schemas.kb import (
    DocumentIngestRequest, 
    RollbackRequest, 
    RAGQueryRequest, 
    RAGQueryResponse, 
    DocumentResponse
)
from app.services.kb import KnowledgeBaseService
from app.services.rag import RAGAssistantService
from app.services.kb_pipeline import KBPipeline, SUPPORTED_EXT
from app.models.pipeline import KBUpdateJob
from app.core import runtime_config

ROLE_TO_LEVEL = {"customer": "customer", "agent": "agent", "admin": "internal"}
LEVEL_RANK = {"public": 1, "customer": 2, "agent": 3, "internal": 4}


def _effective_access_level(user, requested: str) -> str:
    if user.auth_disabled:
        return requested
    allowed = ROLE_TO_LEVEL.get(user.role, "customer")
    return requested if LEVEL_RANK.get(requested, 2) <= LEVEL_RANK[allowed] else allowed


router = APIRouter(prefix="/kb", tags=["Knowledge Base & RAG Assistant"])

@router.post("/documents/ingest", dependencies=[Depends(require_roles("admin"))])
def ingest_document(req: DocumentIngestRequest, db: Session = Depends(get_db)):
    try:
        eff_date = None
        if req.effective_date:
            clean_date = req.effective_date.replace("Z", "+00:00")
            eff_date = datetime.fromisoformat(clean_date)

        exp_date = None
        if req.expiry_date:
            clean_exp = req.expiry_date.replace("Z", "+00:00")
            exp_date = datetime.fromisoformat(clean_exp)

        doc, version, report = KnowledgeBaseService.ingest_document(
            db=db,
            title=req.title,
            content=req.content,
            category=req.category,
            access_level=req.access_level,
            region=req.region,
            product=req.product,
            effective_date=eff_date,
            expiry_date=exp_date,
            force_activation=req.force_activation,
        )

        return {
            "status": "success",
            "document_id": doc.id,
            "version_number": version.version_number,
            "version_status": version.status,
            "quality_report": report,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/documents", response_model=List[DocumentResponse], dependencies=[Depends(require_roles("agent", "admin"))])
def list_documents(db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    results = []
    for d in docs:
        active_ver_num = None
        if d.active_version_id:
            ver = db.query(DocumentVersion).filter(DocumentVersion.id == d.active_version_id).first()
            if ver:
                active_ver_num = ver.version_number

        results.append(DocumentResponse(
            id=d.id,
            title=d.title,
            slug=d.slug,
            category=d.category,
            access_level=d.access_level,
            region=d.region,
            product=d.product,
            active_version_id=d.active_version_id,
            active_version_number=active_ver_num,
            current_hash=d.current_hash,
            is_quarantined=d.is_quarantined,
            quarantine_reason=d.quarantine_reason,
            created_at=d.created_at.isoformat(),
            updated_at=d.updated_at.isoformat(),
        ))
    return results

@router.get("/documents/{document_id}/versions", dependencies=[Depends(require_roles("agent", "admin"))])
def get_document_versions(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    versions = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
        .all()
    )
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "file_hash": v.file_hash,
            "file_size": v.file_size,
            "status": v.status,
            "validation_score": v.validation_score,
            "validation_report": v.validation_report,
            "effective_date": v.effective_date.isoformat() if v.effective_date else None,
            "expiry_date": v.expiry_date.isoformat() if v.expiry_date else None,
            "activated_at": v.activated_at.isoformat() if v.activated_at else None,
            "created_at": v.created_at.isoformat(),
        }
        for v in versions
    ]

@router.post("/documents/{document_id}/rollback", dependencies=[Depends(require_roles("admin"))])
def rollback_document(
    document_id: int, 
    req: RollbackRequest, 
    db: Session = Depends(get_db)
):
    try:
        restored_ver = KnowledgeBaseService.rollback_version(
            db=db,
            document_id=document_id,
            target_version_number=req.target_version_number,
        )
        return {
            "status": "success",
            "message": f"Document successfully rolled back to version {req.target_version_number}",
            "active_version": restored_ver.version_number,
            "status_code": restored_ver.status,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/query", response_model=RAGQueryResponse)
def query_knowledge_base(req: RAGQueryRequest, db: Session = Depends(get_db), user: AuthUser = Depends(get_current_user)):
    target_dt = None
    if req.target_date:
        target_dt = datetime.fromisoformat(req.target_date.replace("Z", "+00:00"))

    res = RAGAssistantService.query_knowledge_base(
        db=db,
        question=req.question,
        customer_region=req.customer_region,
        user_access_level=_effective_access_level(user, req.user_access_level),
        product=req.product or "All",
        target_date_override=target_dt,
    )
    return res

@router.post("/run-health-check", dependencies=[Depends(require_roles("admin"))])
def run_post_activation_health_check(
    simulated_failure: bool = False, 
    db: Session = Depends(get_db)
):
    rollbacks = KnowledgeBaseService.check_post_activation_health_and_autorollback(
        db=db, 
        simulated_failure=simulated_failure
    )
    return {
        "status": "success",
        "rollbacks_triggered": rollbacks,
        "checked_at": SystemClock.get_now().isoformat(),
    }


def _utc(dt):
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _job_dict(j: KBUpdateJob) -> dict:
    return {"id": j.id, "filename": j.filename, "title": j.title, "status": j.status, "attempts": j.attempts,
            "next_retry_at": _utc(j.next_retry_at), "last_error": j.last_error,
            "document_id": j.document_id, "version_id": j.version_id, "source": j.source, "created_by": j.created_by,
            "created_at": _utc(j.created_at)}


@router.post("/documents/upload", dependencies=[Depends(require_roles("admin"))])
async def upload_document(
    file: UploadFile = File(...), title: Optional[str] = Form(None), category: str = Form("policy"),
    access_level: str = Form("public"), region: str = Form("GLOBAL"), product: str = Form("All"),
    effective_date: Optional[str] = Form(None), expiry_date: Optional[str] = Form(None),
    force_activation: bool = Form(False), db: Session = Depends(get_db), user: AuthUser = Depends(get_current_user),
):
    max_bytes = int(runtime_config.get("ocr_config")["max_upload_mb"]) * 1024 * 1024
    data = await file.read(max_bytes + 1)
    for d in (effective_date, expiry_date):
        if d:
            try:
                datetime.fromisoformat(d.replace("Z", "+00:00"))
            except ValueError:
                raise HTTPException(status_code=400, detail="Dates must be ISO format YYYY-MM-DD")
    job = KBPipeline.submit_file(db, file.filename or "upload", data, {
        "title": title, "category": category, "access_level": access_level, "region": region, "product": product,
        "effective_date": effective_date, "expiry_date": expiry_date, "force_activation": force_activation}, actor=user.email)
    return _job_dict(job)


@router.get("/jobs", dependencies=[Depends(require_roles("agent", "admin"))])
def list_jobs(status: Optional[str] = None, limit: int = 100, db: Session = Depends(get_db)):
    q = db.query(KBUpdateJob)
    if status:
        q = q.filter(KBUpdateJob.status == status)
    return [_job_dict(j) for j in q.order_by(KBUpdateJob.id.desc()).limit(min(limit, 500)).all()]


@router.post("/pipeline/run", dependencies=[Depends(require_roles("admin"))])
def run_pipeline_cycle(db: Session = Depends(get_db)):
    return KBPipeline.run_cycle(db)


@router.post("/pipeline/scan", dependencies=[Depends(require_roles("admin"))])
def run_inbox_scan(db: Session = Depends(get_db)):
    return KBPipeline.scan_inbox(db, actor="manual_scan")


@router.get("/pipeline/status", dependencies=[Depends(require_roles("agent", "admin"))])
def pipeline_status(db: Session = Depends(get_db)):
    now = SystemClock.get_now()
    cfg = runtime_config.get("kb_config")
    pending = db.query(DocumentVersion).filter(DocumentVersion.status == "APPROVED_SCHEDULED").count()
    counts = {}
    for j in db.query(KBUpdateJob).all():
        counts[j.status] = counts.get(j.status, 0) + 1
    return {"now": now.isoformat(), "in_maintenance_window": SystemClock.is_maintenance_window(now),
            "maintenance_window": runtime_config.get("maintenance_window_config"), "update_time": cfg["update_time"],
            "retry_minutes": cfg["retry_minutes"], "simulate_outage": cfg["simulate_outage"],
            "pending_activation": pending, "scan_due": KBPipeline.scan_due(db), "jobs_by_status": counts,
            "supported_types": sorted(SUPPORTED_EXT)}
