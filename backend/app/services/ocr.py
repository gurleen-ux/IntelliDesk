import io
import logging
import os
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pymupdf
from PIL import Image
from sqlalchemy.orm import Session

from app.core import runtime_config
from app.core.clock import SystemClock
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.session import Message
from app.models.system import AuditLog
from app.models.upload import FileProcessingJob, Upload
from app.schemas.ocr import ExtractedEntities
from app.services.rag import PromptInjectionDefense
from app.services.slots import ORDER_RE
from app.services.ticket import PIIMasker

logger = logging.getLogger(__name__)
Image.MAX_IMAGE_PIXELS = 50_000_000
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ocr")


class OCRUnavailableError(Exception):
    pass


class FileValidator:
    ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
    UNSAFE_PDF_MARKERS = (b"/JavaScript", b"/JS", b"/Launch", b"/EmbeddedFile", b"/RichMedia")

    @classmethod
    def validate_file(cls, filename: str, content: bytes, content_type: str) -> None:
        max_mb = runtime_config.get("ocr_config")["max_upload_mb"]
        if len(content) > max_mb * 1024 * 1024:
            raise ValueError(f"File size exceeds maximum allowed limit of {max_mb}MB ({len(content)/(1024*1024):.1f}MB).")
        if not content:
            raise ValueError("File is empty.")
        ext = Path(filename).suffix.lower()
        if ext not in cls.ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported file extension '{ext}'. Allowed: PNG, JPEG, WEBP, PDF.")
        if ext == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF format: File header does not match PDF signature.")
            if any(m in content for m in cls.UNSAFE_PDF_MARKERS):
                raise ValueError("Unsafe PDF rejected: contains active content (JavaScript / launch actions / embedded files).")
            return
        sigs = {".png": (b"\x89PNG\r\n\x1a\n", "PNG"), ".jpg": (b"\xff\xd8\xff", "JPEG"), ".jpeg": (b"\xff\xd8\xff", "JPEG")}
        if ext in sigs and not content.startswith(sigs[ext][0]):
            raise ValueError(f"Invalid {sigs[ext][1]} format: Header does not match {sigs[ext][1]} signature.")
        if ext == ".webp" and not (content.startswith(b"RIFF") and b"WEBP" in content[:16]):
            raise ValueError("Invalid WEBP format: Header does not match WEBP signature.")
        try:
            img = Image.open(io.BytesIO(content))
            img.verify()
        except Exception:
            raise ValueError(f"Corrupt or unsafe image: cannot be decoded as {ext[1:].upper()}.")


class BlurDetector:

    @classmethod
    def analyze_blur(cls, image_bytes: bytes) -> Tuple[bool, float]:
        try:
            img = Image.open(io.BytesIO(image_bytes)).convert("L")
            if min(img.size) < 16:
                return True, 0.0
            if max(img.size) > 1200:
                img.thumbnail((1200, 1200))
            a = np.asarray(img, dtype=np.float64)
            lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
            score = float(lap.var())
            return score < runtime_config.get("ocr_config")["min_sharpness"], round(score, 2)
        except Exception:
            return True, 0.0


class OCREngine:
    @classmethod
    def available(cls) -> bool:
        return shutil.which("tesseract") is not None

    @classmethod
    def _ocr_image(cls, img: Image.Image) -> Tuple[str, float]:
        if not cls.available():
            raise OCRUnavailableError("OCR engine (Tesseract) is not installed on the server")
        import pytesseract
        g = img.convert("L")
        if max(g.size) < 1000:
            f = 1000 / max(g.size)
            g = g.resize((int(g.width * f), int(g.height * f)))
        data = pytesseract.image_to_data(g, output_type=pytesseract.Output.DICT, config="--psm 6")
        words = [(w, float(c)) for w, c in zip(data["text"], data["conf"]) if w.strip() and float(c) >= 0]
        text = " ".join(w for w, _ in words)
        conf = (sum(c for _, c in words) / len(words) / 100.0) if words else 0.0
        try:
            text = pytesseract.image_to_string(g, config="--psm 6").strip() or text
        except Exception:
            pass
        return text, round(conf, 3)

    @classmethod
    def extract_text(cls, filename: str, content: bytes) -> Tuple[str, float]:
        if Path(filename).suffix.lower() == ".pdf":
            doc = pymupdf.open(stream=content, filetype="pdf")
            text = "\n".join(p.get_text() for p in doc).strip()
            if len(text) >= 20:
                return text, 0.99
            texts, confs = [], []
            for page in list(doc)[:3]:
                pix = page.get_pixmap(dpi=200)
                t, c = cls._ocr_image(Image.open(io.BytesIO(pix.tobytes("png"))))
                texts.append(t)
                confs.append(c)
            return "\n".join(texts).strip(), (sum(confs) / len(confs) if confs else 0.0)
        return cls._ocr_image(Image.open(io.BytesIO(content)))


DATE_PATTERNS = [
    r"\b\d{4}[-/]\d{2}[-/]\d{2}\b", r"\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b",
    r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}\b",
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b",
]
CURRENCY = r"(\$|€|£|₹|USD|EUR|GBP|INR|Rs\.?)"


class EntityExtractor:

    @classmethod
    def extract_all(cls, text: str) -> ExtractedEntities:
        order = ORDER_RE.search(text)
        inv_date = None
        for pat in DATE_PATTERNS:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                inv_date = m.group(0)
                break
        amount = currency = None
        m = re.search(CURRENCY + r"\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
        if m:
            currency, amount = m.group(1).upper().rstrip("."), float(m.group(2).replace(",", ""))
        else:
            m = re.search(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*" + CURRENCY, text, re.IGNORECASE)
            if m:
                amount, currency = float(m.group(1).replace(",", "")), m.group(2).upper().rstrip(".")
            else:
                m = re.search(r"(?:total|amount\s+paid|amount\s+due|grand\s+total)\D{0,12}([0-9][0-9,]*\.[0-9]{2})", text, re.IGNORECASE)
                if m:
                    amount = float(m.group(1).replace(",", ""))
        from app.services.ticket import TicketService
        product = TicketService.extract_entities(text).get("product")
        err = re.search(r"\b(ERR[-_ ]?[0-9]{3,5}|ERROR[-_ ]?[0-9]{3,5}|HTTP_[0-9]{3}|E_[A-Za-z0-9_]+|STATUS_[0-9]{3}|0x[0-9A-Fa-f]{4,8})\b", text)
        return ExtractedEntities(order_id=order.group(0).upper() if order else None, invoice_date=inv_date, amount=amount,
                                 currency=currency, product=product, error_code=err.group(0) if err else None)


def _norm_order(o: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", o.upper())


class InconsistencyChecker:
    @classmethod
    def verify_consistency(cls, customer_claim: str, extracted: ExtractedEntities) -> Tuple[bool, Optional[str]]:
        conflicts = []
        if extracted.amount is not None:
            claimed = [float(m[1].replace(",", "")) for m in
                       re.findall(CURRENCY + r"\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", customer_claim, re.IGNORECASE)]
            if claimed and all(abs(c - extracted.amount) > 0.01 for c in claimed):
                conflicts.append(f"Amount discrepancy: customer wrote {claimed[-1]:.2f} but the document shows {extracted.amount:.2f}")
        if extracted.order_id:
            claimed_orders = [m.group(0).upper() for m in ORDER_RE.finditer(customer_claim)]
            if claimed_orders and all(_norm_order(c) != _norm_order(extracted.order_id) for c in claimed_orders):
                conflicts.append(f"Order ID mismatch: customer wrote {claimed_orders[-1]} but the document shows {extracted.order_id}")
        return (True, " | ".join(conflicts)) if conflicts else (False, None)


class OCRProcessingService:
    @classmethod
    def process_upload(cls, db: Session, filename: str, content: bytes, content_type: str,
                       customer_claim: Optional[str] = None, conversation_id: Optional[int] = None,
                       simulated_duration_seconds: float = 0.0) -> Upload:
        now = SystemClock.get_now()
        cfg = runtime_config.get("ocr_config")
        safe_original = Path(filename).name[:120] or "upload"
        FileValidator.validate_file(safe_original, content, content_type)

        ext = Path(safe_original).suffix.lower()
        save_path = Path(settings.UPLOAD_PATH) / f"{uuid.uuid4().hex}{ext}"
        save_path.write_bytes(content)

        is_blurry, blur_score = (BlurDetector.analyze_blur(content) if ext != ".pdf" else (False, 100.0))
        up = Upload(conversation_id=conversation_id, file_name=safe_original, file_type=content_type, file_size=len(content),
                    file_path=str(save_path), ocr_status="PENDING", extracted_data={}, confidence=0.0, is_blurry=is_blurry,
                    blur_score=blur_score, customer_claim=customer_claim, is_deleted=False,
                    expires_at=now + timedelta(days=cfg["retention_days"]), created_at=now)
        db.add(up)
        db.flush()
        job = FileProcessingJob(upload_id=up.id, status="QUEUED", max_attempts=int(cfg["max_retries"]) + 1, created_at=now)
        db.add(job)
        db.commit()

        threshold = float(cfg["background_threshold_seconds"])
        if simulated_duration_seconds > threshold:
            job.status, job.was_background = "BACKGROUND", True
            job.ready_at = now + timedelta(seconds=simulated_duration_seconds)
            up.ocr_status = "BACKGROUND"
            up.status_message = "Processing is taking longer than expected and continues in the background."
            db.commit()
            db.refresh(up)
            return up

        future = _executor.submit(cls.execute_job, job.id)
        try:
            future.result(timeout=threshold)
        except FutureTimeout:
            db.expire_all()
            j = db.query(FileProcessingJob).filter(FileProcessingJob.id == job.id).first()
            if j and j.status in ("QUEUED", "RUNNING"):
                j.status, j.was_background = "BACKGROUND", True
                u = db.query(Upload).filter(Upload.id == up.id).first()
                u.ocr_status = "BACKGROUND"
                u.status_message = "Processing is taking longer than expected and continues in the background."
                db.commit()
        db.expire_all()
        return db.query(Upload).filter(Upload.id == up.id).first()

    @classmethod
    def execute_job(cls, job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.query(FileProcessingJob).filter(FileProcessingJob.id == job_id).first()
            up = db.query(Upload).filter(Upload.id == job.upload_id).first()
            if not job or not up or up.is_deleted:
                return
            now = SystemClock.get_now()
            job.status, job.attempts, job.started_at = ("RUNNING" if not job.was_background else "BACKGROUND"), job.attempts + 1, now
            if not job.was_background:
                up.ocr_status = "PROCESSING"
            db.commit()
            try:
                cls._run_pipeline(db, up)
                job.status, job.finished_at, job.error = "COMPLETED", SystemClock.get_now(), None
            except Exception as e:
                logger.error("OCR job %s failed (attempt %s): %s", job.id, job.attempts, type(e).__name__)
                job.error = f"{type(e).__name__}: {str(e)[:200]}"
                if job.attempts < job.max_attempts and not isinstance(e, OCRUnavailableError):
                    job.status = "RETRY"
                    job.next_attempt_at = SystemClock.get_now() + timedelta(minutes=job.attempts)
                    up.ocr_status, up.status_message = "RETRY", f"Processing failed, retry {job.attempts} scheduled."
                else:
                    job.status, job.finished_at = "FAILED", SystemClock.get_now()
                    up.ocr_status = "FAILED"
                    up.status_message = ("The OCR engine is unavailable. Please try again later." if isinstance(e, OCRUnavailableError)
                                         else "We could not process this file. Please upload it again.")
            db.commit()
            if job.was_background and job.status in ("COMPLETED", "FAILED"):
                cls._notify(db, up)
        finally:
            db.close()

    @classmethod
    def _run_pipeline(cls, db: Session, up: Upload) -> None:
        content = Path(up.file_path).read_bytes()
        if up.is_blurry:
            up.ocr_status, up.confidence = "COMPLETED", 0.0
            up.status_message = "The image is too blurry to read. Please upload a clearer image."
            return
        text, confidence = OCREngine.extract_text(up.file_name, content)
        _, injected = PromptInjectionDefense.sanitize_text(text)
        if injected:
            up.prompt_injection_detected, up.ocr_status, up.ocr_text, up.extracted_data = True, "REJECTED", None, {}
            up.status_message = "The file contains hidden instructions and was rejected."
            db.add(AuditLog(event_type="UPLOAD_REJECTED_INJECTION", actor_id="ocr", resource_type="upload", resource_id=str(up.id),
                            details={"file": up.file_name}, created_at=SystemClock.get_now()))
            return
        entities = EntityExtractor.extract_all(text)
        up.ocr_text = PIIMasker.mask_all(text)[:5000]
        up.extracted_data = entities.model_dump()
        up.confidence = confidence
        min_conf = runtime_config.get("confidence_thresholds")["ocr"]
        if not text.strip() or confidence < min_conf:
            up.is_blurry = up.is_blurry or confidence < min_conf
            up.status_message = "The text could not be read reliably. Please upload a clearer file."
        if up.customer_claim:
            up.conflict_detected, up.conflict_notes = InconsistencyChecker.verify_consistency(up.customer_claim, entities)
        up.ocr_status = "COMPLETED"
        up.status_message = up.status_message or "Processed."
        db.add(AuditLog(event_type="DOCUMENT_UPLOAD_PROCESSED", actor_id="ocr", resource_type="upload", resource_id=str(up.id),
                        details={"masked_preview": PIIMasker.mask_all(text)[:100], "conflict": up.conflict_detected,
                                 "blurry": up.is_blurry}, created_at=SystemClock.get_now()))

    @classmethod
    def _notify(cls, db: Session, up: Upload) -> None:
        if not up.conversation_id:
            return
        if up.ocr_status == "COMPLETED":
            body = f"Your attachment '{up.file_name}' has finished processing."
            if up.conflict_detected:
                body += f" We noticed a discrepancy: {up.conflict_notes}. Please confirm which is correct."
            elif up.is_blurry:
                body += " It was hard to read; please upload a clearer version."
        else:
            body = f"We could not process your attachment '{up.file_name}'. Please upload it again."
        db.add(Message(conversation_id=up.conversation_id, sender_type="system", content=body, created_at=SystemClock.get_now()))
        db.commit()

    @classmethod
    def process_queue(cls, db: Session) -> int:
        now = SystemClock.get_now()
        n = 0
        for job in db.query(FileProcessingJob).filter(FileProcessingJob.status == "BACKGROUND", FileProcessingJob.ready_at != None,  # noqa: E711
                                                      FileProcessingJob.ready_at <= now).all():
            cls.execute_job(job.id)
            n += 1
        for job in db.query(FileProcessingJob).filter(FileProcessingJob.status == "RETRY", FileProcessingJob.next_attempt_at <= now).all():
            cls.execute_job(job.id)
            n += 1
        return n

    @classmethod
    def cleanup_expired_files(cls, db: Session) -> int:
        now = SystemClock.get_now()
        deleted = 0
        for up in db.query(Upload).filter(Upload.is_deleted == False, Upload.expires_at <= now).all():  # noqa: E712
            try:
                if os.path.exists(up.file_path):
                    os.remove(up.file_path)
            except OSError:
                logger.error("could not delete %s", up.id)
            up.is_deleted, up.ocr_text, up.extracted_data = True, None, {}
            up.status_message = "File deleted after the retention period."
            db.add(AuditLog(event_type="UPLOAD_DELETED_RETENTION", actor_id="retention", resource_type="upload",
                            resource_id=str(up.id), created_at=now))
            deleted += 1
        db.commit()
        return deleted
