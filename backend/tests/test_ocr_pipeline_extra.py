import io
import os
import shutil
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core import runtime_config
from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.main import app
from app.models.upload import FileProcessingJob, Upload
from app.services.ocr import OCREngine, OCRProcessingService
from tests.test_task5_multimodal_ocr import render_text_png, needs_ocr

client = TestClient(app)


def set_ocr_cfg(**kw):
    db = SessionLocal()
    try:
        runtime_config.set_value(db, "ocr_config", kw)
    finally:
        db.close()


@needs_ocr
def test_real_ocr_extracts_order_date_amount_product_error():
    png = render_text_png("INVOICE ORD-554433\nDate: 2026-11-01\nProduct: QuantumRouter\nError: ERR-4021\nTotal Amount: $50.00")
    d = client.post("/api/v1/ocr/upload", files={"file": ("inv.png", png, "image/png")}).json()
    e = d["extracted_data"]
    assert (e["order_id"], e["invoice_date"], e["amount"], e["product"], e["error_code"]) == \
           ("ORD-554433", "2026-11-01", 50.0, "QuantumRouter", "ERR-4021")
    assert d["confidence"] > 0.6 and d["ocr_status"] == "COMPLETED"


@needs_ocr
def test_values_not_in_image_are_never_invented():
    png = render_text_png("Thank you for shopping with us\nHave a nice day")
    e = client.post("/api/v1/ocr/upload", files={"file": ("note.png", png, "image/png")}).json()["extracted_data"]
    assert all(v is None for v in e.values())


@needs_ocr
def test_order_id_conflict_with_customer_message_asks_clarification():
    png = render_text_png("INVOICE ORD-111111\nTotal Amount: $20.00")
    d = client.post("/api/v1/ocr/upload", files={"file": ("inv.png", png, "image/png")},
                    data={"customer_claim": "My order ORD-222222 is wrong"}).json()
    assert d["conflict_detected"] and "Order ID mismatch" in d["conflict_notes"]
    assert "confirm" in d["message"].lower()


@needs_ocr
def test_matching_order_id_with_or_without_dash_is_not_a_conflict():
    png = render_text_png("INVOICE ORD-111111\nTotal Amount: $20.00")
    d = client.post("/api/v1/ocr/upload", files={"file": ("inv.png", png, "image/png")},
                    data={"customer_claim": "order ORD111111, I paid $20.00"}).json()
    assert d["conflict_detected"] is False


@needs_ocr
def test_pii_is_masked_in_stored_text_and_logs():
    png = render_text_png("Contact: john.doe@example.com\nCard 4111 1111 1111 1111\nORD-777777")
    d = client.post("/api/v1/ocr/upload", files={"file": ("pii.png", png, "image/png")}).json()
    assert "john.doe@example.com" not in (d["extracted_text"] or "")
    assert "4111 1111 1111 1111" not in (d["extracted_text"] or "")
    assert d["extracted_data"]["order_id"] == "ORD-777777"
    db = SessionLocal()
    try:
        from app.models.system import AuditLog
        logs = " ".join(str(a.details) for a in db.query(AuditLog).filter(AuditLog.resource_id == str(d["upload_id"])).all())
        assert "john.doe@example.com" not in logs and "4111 1111 1111 1111" not in logs
    finally:
        db.close()


def test_path_traversal_filename_is_neutralised():
    png = render_text_png("hello world")
    res = client.post("/api/v1/ocr/upload", files={"file": ("../../../evil.png", png, "image/png")})
    assert res.status_code == 200
    db = SessionLocal()
    try:
        up = db.query(Upload).filter(Upload.id == res.json()["upload_id"]).first()
        assert ".." not in up.file_path and up.file_name == "evil.png"
        assert os.path.dirname(os.path.abspath(up.file_path)).endswith("uploads")
    finally:
        db.close()


def test_unsafe_pdf_with_javascript_is_rejected():
    pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog /OpenAction << /S /JavaScript /JS (app.alert(1)) >> >> endobj\n%%EOF"
    res = client.post("/api/v1/ocr/upload", files={"file": ("x.pdf", pdf, "application/pdf")})
    assert res.status_code == 400 and "Unsafe PDF" in res.json()["detail"]


def test_oversized_file_rejected_using_configurable_limit():
    set_ocr_cfg(max_upload_mb=1)
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 10)
    res = client.post("/api/v1/ocr/upload", files={"file": ("big.png", big, "image/png")})
    assert res.status_code == 400 and "exceeds" in res.json()["detail"]


def test_corrupt_image_with_valid_header_is_rejected():
    res = client.post("/api/v1/ocr/upload", files={"file": ("bad.png", b"\x89PNG\r\n\x1a\n" + b"garbage" * 20, "image/png")})
    assert res.status_code == 400


def test_blurry_image_is_not_read_and_asks_for_clearer_upload():
    img = Image.new("RGB", (400, 300), (200, 200, 200))
    buf = io.BytesIO(); img.save(buf, format="PNG")
    d = client.post("/api/v1/ocr/upload", files={"file": ("blur.png", buf.getvalue(), "image/png")}).json()
    assert d["is_blurry"] and "clearer" in d["message"].lower() and all(v is None for v in d["extracted_data"].values())


@needs_ocr
def test_slow_real_processing_moves_to_background_then_completes_and_notifies(monkeypatch):
    set_ocr_cfg(background_threshold_seconds=0.3)
    real = OCREngine.extract_text

    def slow(filename, content):
        time.sleep(1.2)
        return real(filename, content)

    monkeypatch.setattr(OCREngine, "extract_text", staticmethod(slow))
    from app.models.session import Conversation, Session as S
    db = SessionLocal()
    try:
        sess = S(customer_id=1); db.add(sess); db.flush()
        conv = Conversation(session_id=sess.id, customer_id=1); db.add(conv); db.commit(); conv_id = conv.id
    finally:
        db.close()
    png = render_text_png("INVOICE ORD-424242\nTotal Amount: $9.00")
    first = client.post("/api/v1/ocr/upload", files={"file": ("slow.png", png, "image/png")}, data={"conversation_id": conv_id}).json()
    assert first["ocr_status"] == "BACKGROUND"
    for _ in range(40):
        time.sleep(0.25)
        cur = client.get(f"/api/v1/ocr/{first['upload_id']}").json()
        if cur["ocr_status"] == "COMPLETED":
            break
    assert cur["ocr_status"] == "COMPLETED" and cur["extracted_data"]["order_id"] == "ORD-424242"
    hist = client.get(f"/api/v1/chat/history?conversation_id={conv_id}").json()
    assert any(m["sender_type"] == "system" and "finished processing" in m["content"] for m in hist["messages"])


def test_failed_job_is_retried_then_marked_failed(monkeypatch):
    calls = {"n": 0}

    def boom(filename, content):
        calls["n"] += 1
        raise RuntimeError("engine crashed")

    monkeypatch.setattr(OCREngine, "extract_text", staticmethod(boom))
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    set_ocr_cfg(max_retries=2)
    png = render_text_png("hello")
    up_id = client.post("/api/v1/ocr/upload", files={"file": ("f.png", png, "image/png")}).json()["upload_id"]
    assert client.get(f"/api/v1/ocr/{up_id}").json()["ocr_status"] == "RETRY"
    for _ in range(3):
        SystemClock.advance_time(minutes=5)
        client.post("/api/v1/ocr/process-queue")
    final = client.get(f"/api/v1/ocr/{up_id}").json()
    assert final["ocr_status"] == "FAILED" and calls["n"] == 3 and "upload it again" in final["message"]


def test_missing_ocr_engine_is_reported_honestly(monkeypatch):
    monkeypatch.setattr(OCREngine, "available", classmethod(lambda cls: False))
    png = render_text_png("INVOICE ORD-1")
    d = client.post("/api/v1/ocr/upload", files={"file": ("a.png", png, "image/png")}).json()
    assert d["ocr_status"] == "FAILED" and "unavailable" in d["message"].lower()
    assert all(v is None for v in d["extracted_data"].values())


@needs_ocr
def test_chat_receives_attachment_conflict_as_fact(fake_llm):
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    r1 = client.post("/api/v1/chat/message", json={"session_id": "s-ocr-1", "customer_id": 1, "content": "My order ORD-222222 has the wrong charge"}).json()
    png = render_text_png("INVOICE ORD-111111\nTotal Amount: $20.00")
    up = client.post("/api/v1/ocr/upload", files={"file": ("inv.png", png, "image/png")}, data={"conversation_id": r1["conversation_id"]}).json()
    assert up["conflict_detected"]
    client.post("/api/v1/chat/message", json={"session_id": r1["session_id"], "customer_id": 1, "content": "I attached my invoice"})
    system = fake_llm.calls[-1]["system"]
    assert "CONFLICT" in system and "ORD-111111" in system and "do not pick one" in system.lower()
