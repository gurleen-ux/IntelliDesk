import hashlib
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core import runtime_config
from app.core.clock import SystemClock
from app.core.config import settings
from app.models.document import Document, DocumentVersion
from app.models.pipeline import KBUpdateJob
from app.models.system import AuditLog, SystemSetting
from app.models.ticket import Escalation
from app.services import monitoring
from app.services.kb import KnowledgeBaseService, ServiceUnavailableError
from app.services.rag import RAGAssistantService

logger = logging.getLogger(__name__)
SUPPORTED_EXT = {".pdf", ".docx", ".txt", ".md"}
INBOX_DIR = settings.DOCUMENT_PATH / "inbox"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class InvalidFileError(Exception):
    pass


def extract_text(filename: str, data: bytes) -> Tuple[str, str]:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXT:
        raise InvalidFileError(f"Unsupported file type '{ext or 'none'}' (allowed: pdf, docx, txt, md)")
    max_mb = runtime_config.get("ocr_config")["max_upload_mb"]
    if len(data) > max_mb * 1024 * 1024:
        raise InvalidFileError(f"File larger than {max_mb} MB")
    if not data:
        raise InvalidFileError("File is empty")

    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise InvalidFileError("File content is not a PDF (bad magic bytes)")
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise InvalidFileError("Encrypted PDF cannot be processed")
            parts = []
            for i, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    parts.append(f"## Page {i}\n{txt}")
            text = "\n\n".join(parts)
        except InvalidFileError:
            raise
        except Exception as e:
            raise InvalidFileError(f"Corrupt PDF: {type(e).__name__}")
        ftype = "pdf"
    elif ext == ".docx":
        if not data.startswith(b"PK"):
            raise InvalidFileError("File content is not a DOCX (bad magic bytes)")
        try:
            from docx import Document as DocxDocument
            d = DocxDocument(io.BytesIO(data))
            lines = []
            for p in d.paragraphs:
                t = p.text.strip()
                if not t:
                    continue
                style = (p.style.name or "") if p.style is not None else ""
                m = re.match(r"Heading (\d)", style)
                lines.append(f"{'#' * min(int(m.group(1)), 3)} {t}" if m or style == "Title" else t)
            for table in d.tables:
                for row in table.rows:
                    lines.append(" | ".join(c.text.strip() for c in row.cells))
            text = "\n".join(lines)
        except Exception as e:
            raise InvalidFileError(f"Corrupt DOCX: {type(e).__name__}")
        ftype = "docx"
    else:
        if b"\x00" in data[:4096]:
            raise InvalidFileError("Binary content in a text file")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise InvalidFileError("Text file is not valid UTF-8")
        ftype = "markdown" if ext == ".md" else "txt"

    if len(text.strip()) < 20:
        raise InvalidFileError("No extractable text found (empty or scanned document)")
    return text.strip(), ftype


def _parse_dt(v: Optional[str]) -> Optional[datetime]:
    if not v:
        return None
    dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class KBPipeline:
    @classmethod
    def submit_file(cls, db: Session, filename: str, data: bytes, meta: Dict[str, Any], actor: str = "admin",
                    source: str = "upload", title: Optional[str] = None) -> KBUpdateJob:
        now = SystemClock.get_now()
        raw_hash = hashlib.sha256(data).hexdigest()
        title = title or meta.get("title") or Path(filename).stem.replace("_", " ").replace("-", " ").title()
        job = KBUpdateJob(filename=filename, title=title, file_hash=raw_hash, source=source, created_by=actor,
                          payload={}, status="PENDING", created_at=now, updated_at=now)
        db.add(job)
        db.flush()
        try:
            text, ftype = extract_text(filename, data)
        except InvalidFileError as e:
            job.status, job.last_error = "QUARANTINED", f"Invalid file quarantined: {e}"
            db.add(AuditLog(event_type="FILE_QUARANTINED", actor_id=actor, resource_type="kb_job", resource_id=str(job.id),
                            details={"filename": filename, "reason": str(e)}, created_at=now))
            db.commit()
            return job
        job.payload = {**{k: meta.get(k) for k in ("category", "access_level", "region", "product", "effective_date",
                                                  "expiry_date", "force_activation")},
                       "content": text, "file_type": ftype}
        db.commit()
        return cls.process_job(db, job)

    @classmethod
    def process_job(cls, db: Session, job: KBUpdateJob) -> KBUpdateJob:
        now = SystemClock.get_now()
        p = job.payload or {}
        job.attempts = (job.attempts or 0) + 1
        db.commit()
        try:
            doc, ver, report = KnowledgeBaseService.ingest_document(
                db=db, title=job.title, content=p["content"], category=p.get("category") or "policy",
                access_level=p.get("access_level") or "public", region=p.get("region") or "GLOBAL",
                product=p.get("product") or "All", effective_date=_parse_dt(p.get("effective_date")),
                expiry_date=_parse_dt(p.get("expiry_date")), force_activation=bool(p.get("force_activation")),
                file_type=p.get("file_type", "markdown"), actor=job.created_by or "system")
            job.document_id, job.version_id = doc.id, ver.id
            job.status = "ACTIVATED" if ver.status == "ACTIVE" else "APPROVED_SCHEDULED"
            job.last_error, job.next_retry_at = None, None
        except ServiceUnavailableError as e:
            db.rollback()
            cls._schedule_retry(db, job, str(e))
        except ValueError as e:
            db.rollback()
            msg = str(e).lower()
            job.status = ("QUARANTINED" if "quarantined" in msg else "REJECTED_DUPLICATE" if "duplicate" in msg
                          else "REJECTED_QUALITY")
            job.last_error = str(e)
            monitoring.record(db, "kb_job_rejected", 1, job.status)
        except Exception as e:
            db.rollback()
            logger.exception("KB job %s crashed", job.id)
            cls._schedule_retry(db, job, f"Unexpected error: {type(e).__name__}")
        job.updated_at = now
        db.commit()
        db.refresh(job)
        return job

    @classmethod
    def _schedule_retry(cls, db: Session, job: KBUpdateJob, error: str) -> None:
        now = SystemClock.get_now()
        delays = runtime_config.get("kb_config")["retry_minutes"]
        job = db.merge(job)
        job.last_error = error
        monitoring.record(db, "kb_job_failure", 1, error[:90])
        if job.attempts <= len(delays):
            job.status = "RETRY_WAIT"
            job.next_retry_at = now + timedelta(minutes=delays[job.attempts - 1])
            event = "KB_UPDATE_RETRY_SCHEDULED"
        else:
            job.status, job.next_retry_at = "FAILED", None
            event = "KB_UPDATE_FAILED_FINAL"
            db.add(Escalation(escalation_reason="Knowledge-base update failed after all retries",
                              triggered_condition="KB_UPDATE_FAILED_FINAL",
                              conversation_summary=f"Update '{job.title}' failed {job.attempts} times: {error}",
                              priority="HIGH", destination="kb_admin", status="OPEN", created_at=now))
        db.add(AuditLog(event_type=event, actor_id="pipeline", resource_type="kb_job", resource_id=str(job.id),
                        details={"attempts": job.attempts, "error": error,
                                 "next_retry_at": job.next_retry_at.isoformat() if job.next_retry_at else None},
                        created_at=now))
        db.commit()

    @classmethod
    def health_check(cls, db: Session, version: DocumentVersion, simulated_failure: bool = False) -> Tuple[bool, Dict[str, Any]]:
        outage = bool(runtime_config.get("kb_config")["simulate_outage"]) or simulated_failure
        chunks = [c.content for c in version.chunks]
        smoke = False
        if chunks:
            scores = RAGAssistantService.tfidf_scores(chunks[0], chunks)
            smoke = bool(scores) and scores.index(max(scores)) == 0
        checks = {"service_available": not outage, "has_chunks": bool(chunks), "retrieval_smoke_test": smoke}
        return all(checks.values()), checks

    @classmethod
    def run_health_checks(cls, db: Session, simulated_failure: bool = False) -> int:
        now = SystemClock.get_now()
        window = runtime_config.get("kb_config")["health_check_minutes"]
        recent = db.query(DocumentVersion).filter(
            DocumentVersion.status == "ACTIVE", DocumentVersion.activated_at >= now - timedelta(minutes=window)).all()
        rolled = 0
        for v in recent:
            ok, checks = cls.health_check(db, v, simulated_failure)
            if ok:
                continue
            prev = (db.query(DocumentVersion).filter(
                DocumentVersion.document_id == v.document_id, DocumentVersion.version_number < v.version_number,
                DocumentVersion.status.in_(["ACTIVE", "ARCHIVED_ROLLBACK", "ARCHIVED_SUPERSEDED"]))
                .order_by(DocumentVersion.version_number.desc()).first())
            doc = db.query(Document).filter(Document.id == v.document_id).first()
            if prev:
                KnowledgeBaseService.rollback_version(db, v.document_id, prev.version_number)
            else:
                v.status = "ARCHIVED_ROLLBACK"
                doc.active_version_id = None
                db.commit()
            db.add(AuditLog(event_type="AUTO_ROLLBACK", actor_id="pipeline", resource_type="document", resource_id=str(v.document_id),
                            details={"failed_version": v.version_number, "restored_version": prev.version_number if prev else None,
                                     "checks": checks, "minutes_after_activation": round((now - _aware(v.activated_at)).total_seconds() / 60, 1)},
                            created_at=now))
            monitoring.record(db, "kb_job_failure", 1, "health_check_failed")
            job = db.query(KBUpdateJob).filter(KBUpdateJob.version_id == v.id).first()
            if job:
                job.status = "ROLLED_BACK"
                cls._schedule_retry(db, job, f"Post-activation health check failed: {checks}")
            db.commit()
            rolled += 1
        return rolled

    @classmethod
    def _state(cls, db: Session) -> SystemSetting:
        row = db.query(SystemSetting).filter(SystemSetting.key == "kb_pipeline_state").first()
        if not row:
            row = SystemSetting(key="kb_pipeline_state", value={"last_scan_date": None}, description="KB pipeline scheduler state")
            db.add(row)
            db.commit()
        return row

    @classmethod
    def scan_due(cls, db: Session) -> bool:
        now = SystemClock.get_now()
        h, m = map(int, runtime_config.get("kb_config")["update_time"].split(":"))
        return (now.hour, now.minute) >= (h, m) and cls._state(db).value.get("last_scan_date") != now.strftime("%Y-%m-%d")

    @classmethod
    def scan_inbox(cls, db: Session, actor: str = "scheduler") -> Dict[str, int]:
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        now = SystemClock.get_now()
        res = {"scanned": 0, "new_or_modified": 0, "skipped_unchanged": 0}
        for f in sorted(INBOX_DIR.iterdir()):
            if not f.is_file() or f.name.endswith(".meta.json") or f.name.startswith("."):
                continue
            res["scanned"] += 1
            data = f.read_bytes()
            h = hashlib.sha256(data).hexdigest()
            if db.query(KBUpdateJob).filter(KBUpdateJob.file_hash == h, KBUpdateJob.status != "FAILED").first():
                res["skipped_unchanged"] += 1
                continue
            meta = {}
            side = f.with_name(f.name + ".meta.json")
            if side.exists():
                try:
                    meta = json.loads(side.read_text())
                except ValueError:
                    meta = {}
            cls.submit_file(db, f.name, data, meta, actor=actor, source="scheduled_scan")
            res["new_or_modified"] += 1
        state = cls._state(db)
        state.value = {"last_scan_date": now.strftime("%Y-%m-%d"), "last_result": res}
        db.add(AuditLog(event_type="KB_SCHEDULED_SCAN", actor_id=actor, resource_type="kb", details=res, created_at=now))
        db.commit()
        return res

    @classmethod
    def run_cycle(cls, db: Session) -> Dict[str, Any]:
        now = SystemClock.get_now()
        out: Dict[str, Any] = {"time": now.isoformat(), "scan": None, "retried": 0, "activated": 0, "rolled_back": 0,
                               "in_maintenance_window": SystemClock.is_maintenance_window(now)}
        if cls.scan_due(db):
            out["scan"] = cls.scan_inbox(db)
        for job in db.query(KBUpdateJob).filter(KBUpdateJob.status == "RETRY_WAIT", KBUpdateJob.next_retry_at <= now).all():
            cls.process_job(db, job)
            out["retried"] += 1
        if out["in_maintenance_window"]:
            for v in db.query(DocumentVersion).filter(DocumentVersion.status == "APPROVED_SCHEDULED").all():
                KnowledgeBaseService.activate_version(db, v)
                job = db.query(KBUpdateJob).filter(KBUpdateJob.version_id == v.id).first()
                if job:
                    job.status = "ACTIVATED"
                out["activated"] += 1
            db.commit()
        out["rolled_back"] = cls.run_health_checks(db)
        return out
