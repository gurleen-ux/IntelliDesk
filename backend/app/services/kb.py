import hashlib
import re
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.core.clock import SystemClock
from app.core import runtime_config
from app.services.kb_quality import mask_sensitive, content_similarity, quality_metrics, count_injections
from app.core.config import settings
from app.models.document import Document, DocumentVersion, KnowledgeChunk
from app.models.system import AuditLog
from app.services.rag import SemanticChunker, PromptInjectionDefense

class ServiceUnavailableError(Exception):
    pass


class KnowledgeBaseService:

    SUSPICIOUS_PAYTERNS = [
        r"#!/bin/(ba)?sh",
        r"\b(rm\s+-rf|sudo\s+|chmod\s+777|format\s+c:)\b",
        r"<script.*?>.*?</script>",
        r"\b(exec|eval|system)\s*\(",
    ]

    @classmethod
    def compute_hash(cls, content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    @classmethod
    def scan_quarantine(cls, content: str) -> Tuple[bool, Optional[str]]:
        for pat in cls.SUSPICIOUS_PAYTERNS:
            if re.search(pat, content, re.IGNORECASE):
                return True, f"Dangerous execution pattern detected: {pat}"
        return False, None

    @classmethod
    def run_pre_activation_quality_test(cls, chunks: List[Dict[str, Any]], title: str) -> Tuple[bool, float, Dict[str, Any]]:
        if not chunks or len(chunks) == 0:
            return False, 0.0, {"error": "Document contains no readable content sections"}

        avg_tokens = sum(c["token_count"] for c in chunks) / len(chunks)
        has_headers = any(c["metadata"].get("section") != "Section 1" for c in chunks)
        
        score = 0.50
        if avg_tokens >= 20:
            score += 0.25
        if has_headers or len(chunks) >= 2:
            score += 0.20
        
        full_text = " ".join(c["content"] for c in chunks)
        if len(full_text.strip()) < 50:
            score = 0.30

        report = {
            "title": title,
            "chunk_count": len(chunks),
            "average_tokens": round(avg_tokens, 1),
            "grounding_score": round(score, 2),
            "passed": score >= 0.70,
            "checked_at": SystemClock.get_now().isoformat(),
        }

        return score >= 0.70, score, report

    @classmethod
    def ingest_document(
        cls,
        db: Session,
        title: str,
        content: str,
        category: str = "policy",
        access_level: str = "public",
        region: str = "GLOBAL",
        product: str = "All",
        effective_date: Optional[datetime] = None,
        expiry_date: Optional[datetime] = None,
        force_activation: bool = False,
        file_type: str = "markdown",
        actor: str = "admin",
    ) -> Tuple[Document, DocumentVersion, Dict[str, Any]]:
        now = SystemClock.get_now()
        kb_cfg = runtime_config.get("kb_config")
        if kb_cfg.get("simulate_outage"):
            raise ServiceUnavailableError("Knowledge-base indexing service is unavailable (simulated outage)")
        content, masked_count = mask_sensitive(content)
        content_hash = cls.compute_hash(content)
        slug = re.sub(r"[^a-zA-Z0-9_-]", "-", title.lower()).strip("-")

        doc = db.query(Document).filter(
            (Document.slug == slug) | (Document.title == title)
        ).first()

        if not doc:
            doc = Document(
                title=title,
                slug=slug,
                category=category,
                access_level=access_level,
                region=region,
                product=product,
                current_hash=content_hash,
                is_quarantined=False,
                created_at=now,
            )
            db.add(doc)
            db.flush()
        else:
            if doc.current_hash == content_hash:
                raise ValueError("Duplicate document detected: Content matches active hash exactly.")

        same = db.query(DocumentVersion).filter(DocumentVersion.file_hash == content_hash).first()
        if same is not None:
            owner = db.query(Document).filter(Document.id == same.document_id).first()
            if owner is not None and owner.id != doc.id:
                db.rollback()
                raise ValueError(f"Duplicate document detected: identical content already exists as '{owner.title}'.")

        active_chunk_dicts = cls._active_chunk_dicts(db, doc)
        if active_chunk_dicts:
            sim = content_similarity("\n".join(c["content"] for c in active_chunk_dicts), content)
            if sim >= kb_cfg["near_duplicate_similarity"]:
                db.commit()
                raise ValueError(f"Duplicate document detected: content is {sim:.0%} similar to the active version (no meaningful change).")

        is_quar, quar_reason = cls.scan_quarantine(content)
        if is_quar:
            if doc.active_version_id is None:
                doc.is_quarantined = True
                doc.quarantine_reason = quar_reason
            db.add(AuditLog(event_type="DOCUMENT_QUARANTINED", actor_id=actor, resource_type="document",
                            resource_id=str(doc.id), details={"reason": quar_reason, "title": title}, created_at=now))
            db.commit()
            raise ValueError(f"Document quarantined: {quar_reason}")

        latest_ver = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version_number.desc())
            .first()
        )
        version_num = (latest_ver.version_number + 1) if latest_ver else 1

        doc_meta = {
            "document_id": doc.id,
            "version": version_num,
            "title": title,
            "category": category,
            "region": region,
            "product": product,
            "access_level": access_level,
        }
        chunk_dicts = SemanticChunker.chunk_document(content, doc_meta)

        passed_quality, quality_score, quality_report = cls.run_pre_activation_quality_test(chunk_dicts, title)
        metrics = quality_metrics(chunk_dicts, active_chunk_dicts or None)
        active_metrics = quality_metrics(active_chunk_dicts) if active_chunk_dicts else None
        quality_report.update({
            "retrieval_test": metrics["retrieval"], "grounding_check": metrics["grounding"],
            "candidate_quality": metrics["quality"], "active_quality": active_metrics["quality"] if active_metrics else None,
            "masked_items": masked_count, "prompt_injection_chunks": count_injections(chunk_dicts),
        })
        if passed_quality and metrics["quality"] < kb_cfg["min_quality"]:
            passed_quality, quality_score = False, metrics["quality"]
            quality_report["rejection_reason"] = f"quality {metrics['quality']} below minimum {kb_cfg['min_quality']}"
        elif passed_quality and active_metrics and metrics["quality"] < active_metrics["quality"] - kb_cfg["max_quality_drop"]:
            passed_quality, quality_score = False, metrics["quality"]
            quality_report["rejection_reason"] = (f"quality {metrics['quality']} dropped more than {kb_cfg['max_quality_drop']} "
                                                  f"below the active version ({active_metrics['quality']})")
        if not passed_quality:
            rejected_ver = DocumentVersion(
                document_id=doc.id,
                version_number=version_num,
                file_path=f"data/documents/{slug}_v{version_num}.md",
                file_hash=content_hash,
                file_size=len(content),
                effective_date=effective_date or now,
                expiry_date=expiry_date,
                status="REJECTED_QUALITY",
                validation_score=quality_score,
                validation_report=quality_report,
                created_at=now,
            )
            db.add(rejected_ver)
            db.commit()
            raise ValueError(f"Update rejected by Quality Benchmark Suite (Score: {quality_score:.2f}): {quality_report.get('rejection_reason', 'below 0.70')}")

        is_mw = SystemClock.is_maintenance_window(now)
        if is_mw or force_activation:
            status = "ACTIVE"
            activated_at = now
            doc.active_version_id = None
            doc.current_hash = content_hash
        else:
            status = "APPROVED_SCHEDULED"
            activated_at = None

        new_version = DocumentVersion(
            document_id=doc.id,
            version_number=version_num,
            file_path=f"data/documents/{slug}_v{version_num}.md",
            file_hash=content_hash,
            file_size=len(content),
            effective_date=effective_date or now,
            expiry_date=expiry_date,
            status=status,
            validation_score=quality_score,
            validation_report=quality_report,
            scheduled_activation_at=None if status == "ACTIVE" else cls.next_maintenance_start(now),
            activated_at=activated_at,
            created_at=now,
        )
        db.add(new_version)
        db.flush()

        for cd in chunk_dicts:
            kc = KnowledgeChunk(
                document_version_id=new_version.id,
                chunk_index=cd["chunk_index"],
                content=cd["content"],
                meta_data=cd["metadata"],
                token_count=cd["token_count"],
                created_at=now,
            )
            db.add(kc)

        if status == "ACTIVE":
            doc.active_version_id = new_version.id

        audit = AuditLog(
            event_type="DOCUMENT_INGESTED",
            actor_id=actor,
            resource_type="document",
            resource_id=str(doc.id),
            details={
                "version": version_num,
                "status": status,
                "quality_score": quality_score,
                "is_maintenance_window": is_mw,
            },
            created_at=now,
        )
        db.add(audit)
        doc.file_type = file_type
        db.commit()
        db.refresh(doc)
        db.refresh(new_version)
        return doc, new_version, quality_report

    @classmethod
    def _active_chunk_dicts(cls, db: Session, doc: Document) -> List[Dict[str, Any]]:
        if not doc.id or not doc.active_version_id:
            return []
        ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.active_version_id).first()
        if not ver:
            return []
        return [{"content": c.content, "metadata": c.meta_data or {}} for c in ver.chunks]

    @classmethod
    def next_maintenance_start(cls, now: datetime) -> datetime:
        h, m = map(int, runtime_config.get("maintenance_window_config")["start"].split(":"))
        start = now.replace(hour=h, minute=m, second=0, microsecond=0)
        return start if start > now else start + timedelta(days=1)

    @classmethod
    def activate_version(cls, db: Session, version: DocumentVersion, actor: str = "pipeline") -> DocumentVersion:
        now = SystemClock.get_now()
        doc = db.query(Document).filter(Document.id == version.document_id).first()
        version.status = "ACTIVE"
        version.activated_at = now
        doc.active_version_id = version.id
        doc.current_hash = version.file_hash
        db.add(AuditLog(event_type="DOCUMENT_ACTIVATED", actor_id=actor, resource_type="document", resource_id=str(doc.id),
                        details={"version": version.version_number, "in_maintenance_window": SystemClock.is_maintenance_window(now)},
                        created_at=now))
        db.commit()
        return version

    @classmethod
    def rollback_version(cls, db: Session, document_id: int, target_version_number: int) -> DocumentVersion:
        now = SystemClock.get_now()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValueError("Document not found")

        target_ver = db.query(DocumentVersion).filter(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_number == target_version_number,
        ).first()

        if not target_ver:
            raise ValueError(f"Target version {target_version_number} does not exist for this document")

        active_vers = db.query(DocumentVersion).filter(
            DocumentVersion.document_id == document_id,
            DocumentVersion.status == "ACTIVE",
            DocumentVersion.version_number > target_version_number,
        ).all()
        for v in active_vers:
            v.status = "ARCHIVED_ROLLBACK"

        target_ver.status = "ACTIVE"
        target_ver.activated_at = now
        doc.active_version_id = target_ver.id
        doc.current_hash = target_ver.file_hash

        audit = AuditLog(
            event_type="DOCUMENT_ROLLBACK",
            actor_id="admin",
            resource_type="document",
            resource_id=str(doc.id),
            details={
                "restored_version": target_version_number,
                "reason": "Administrative version rollback",
            },
            created_at=now,
        )
        db.add(audit)
        db.commit()
        db.refresh(target_ver)
        return target_ver

    @classmethod
    def check_post_activation_health_and_autorollback(cls, db: Session, simulated_failure: bool = False) -> int:
        from app.services.kb_pipeline import KBPipeline
        return KBPipeline.run_health_checks(db, simulated_failure=simulated_failure)
