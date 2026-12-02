import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app.main import app
from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.models.session import Conversation
from app.models.ticket import Escalation

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_system_clock():
    SystemClock.reset()
    yield
    SystemClock.reset()

def test_sarcastic_message_detection():
    SystemClock.set_simulated_time(datetime(2026, 11, 9, 11, 0, 0, tzinfo=timezone.utc))

    res = client.post("/api/v1/chat/message", json={
        "customer_id": 1,
        "content": "Oh wonderful, you charged me twice and locked my account!",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["sentiment"] == "Negative"
    assert data["emotion"] == "Sarcastic"
    assert data["confidence"] > 0.8
    assert data["high_risk_issue"] == "DuplicatePayment"
    assert data["is_escalated"] is True
    assert "empathetic_deescalating" in data["tone"]

def test_calm_high_risk_complaint():
    SystemClock.set_simulated_time(datetime(2026, 11, 9, 11, 0, 0, tzinfo=timezone.utc))

    res = client.post("/api/v1/chat/message", json={
        "customer_id": 1,
        "content": "Good morning. Please be advised that our attorney is preparing legal action regarding an unauthorized password reset.",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["high_risk_issue"] in ["AccountCompromise", "LegalThreat"]
    assert data["is_escalated"] is True
    assert "empathetic_deescalating" in data["tone"] or "reassuring_urgent" in data["tone"]

def test_repeated_negative_messages():
    SystemClock.set_simulated_time(datetime(2026, 11, 9, 11, 0, 0, tzinfo=timezone.utc))

    res1 = client.post("/api/v1/chat/message", json={
        "customer_id": 2,
        "content": "This application is completely broken and terrible.",
    })
    assert res1.status_code == 200
    session_id = res1.json()["session_id"]

    res2 = client.post("/api/v1/chat/message", json={
        "customer_id": 2,
        "session_id": session_id,
        "content": "Stop wasting my time! Your system is a complete joke!",
    })
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["sentiment"] == "Negative"
    assert data2["emotion"] == "Frustrated"
    assert data2["is_escalated"] is True
    assert "Repeated customer negative" in data2["escalation_reason"]

def test_after_hours_urgent_complaint(fake_llm):
    SystemClock.set_simulated_time(datetime(2026, 11, 7, 22, 0, 0, tzinfo=timezone.utc))

    res = client.post("/api/v1/chat/message", json={
        "customer_id": 1,
        "content": "URGENT: Our production database is down and we are completely stranded right now!",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["is_escalated"] is True
    assert data["queue_type"] == "on_call_queue"
    assert "on-call queue" in fake_llm.calls[-1]["system"]

def test_after_hours_normal_complaint(fake_llm):
    SystemClock.set_simulated_time(datetime(2026, 11, 7, 22, 0, 0, tzinfo=timezone.utc))

    res = client.post("/api/v1/chat/message", json={
        "customer_id": 1,
        "content": "Hello, could you tell me how to update the email address on my account?",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["is_escalated"] is False
    assert data["queue_type"] == "scheduled_next_day"
    assert "next working day" in fake_llm.calls[-1]["system"]

def test_simulated_15_minute_escalation():
    t0 = datetime(2026, 11, 9, 10, 0, 0, tzinfo=timezone.utc)
    SystemClock.set_simulated_time(t0)

    res = client.post("/api/v1/chat/message", json={
        "customer_id": 3,
        "content": "I am having an issue with my software update, it keeps failing.",
    })
    assert res.status_code == 200
    conv_id = res.json()["conversation_id"]

    db = SessionLocal()
    try:
        conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
        conv.status = "active"
        conv.current_sentiment = "Negative"
        conv.escalation_status = "None"
        conv.created_at = t0
        db.commit()
    finally:
        db.close()

    SystemClock.advance_time(minutes=16)

    check_res = client.post("/api/v1/chat/check-escalations")
    assert check_res.status_code == 200
    check_data = check_res.json()
    assert check_data["escalated_conversations"] >= 1

    db = SessionLocal()
    try:
        updated_conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
        assert updated_conv.escalation_status == "Escalated"
        assert updated_conv.status == "escalated"
        escalation_record = db.query(Escalation).filter(Escalation.conversation_id == conv_id).first()
        assert escalation_record is not None
        assert "15 minutes" in escalation_record.escalation_reason
    finally:
        db.close()
