import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.models.agent import Agent
from app.models.ticket import Ticket, Escalation
from app.models.system import Holiday
from app.services.ticket import SLAEngine

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_system_clock():
    SystemClock.reset()
    yield
    SystemClock.reset()

def test_missing_mandatory_information_prompting():
    res = client.post("/api/v1/tickets/create", json={
        "customer_id": 1,
        "title": "Refund Request",
        "description": "Please give me a refund for my order.",
        "category": "Billing",
    })
    assert res.status_code == 400
    data = res.json()["detail"]
    assert data["error"] == "MISSING_MANDATORY_INFO"
    assert "order_id" in data["missing_fields"]
    assert "Order ID" in data["message"]

def test_duplicate_ticket_detection():
    import uuid
    unique_order = f"ORD-{uuid.uuid4().hex[:6].upper()}"

    res1 = client.post("/api/v1/tickets/create", json={
        "customer_id": 1,
        "title": f"Delivery Delay for {unique_order}",
        "description": f"Order {unique_order} is delayed and hasn't arrived.",
        "category": "Shipping",
        "order_id": unique_order,
    })
    assert res1.status_code == 200
    ticket1 = res1.json()
    assert ticket1["is_duplicate"] is False

    res2 = client.post("/api/v1/tickets/create", json={
        "customer_id": 1,
        "title": f"Where is my delivery for {unique_order}?",
        "description": f"Still waiting on {unique_order} delivery.",
        "category": "Shipping",
        "order_id": unique_order,
    })
    assert res2.status_code == 200
    ticket2 = res2.json()
    assert ticket2["is_duplicate"] is True
    assert ticket2["duplicate_of_id"] == ticket1["id"]

def test_agent_workload_routing_and_unavailability():
    from datetime import datetime, timezone
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    db = SessionLocal()
    try:
        for a in db.query(Agent).all():
            a.current_workload = 0
            a.is_available = True
        db.commit()
    finally:
        db.close()

    res = client.post("/api/v1/tickets/create", json={
        "customer_id": 2,
        "title": "Billing Query for Cloud Backup",
        "description": "Need itemized receipt for order ORD-112233.",
        "category": "Billing",
        "order_id": "ORD-112233",
    })
    assert res.status_code == 200
    ticket = res.json()
    assert ticket["assigned_agent_name"] == "Sarah Connor"

    db = SessionLocal()
    try:
        sarah = db.query(Agent).filter(Agent.email == "agent.sarah@intellidesk.ai").first()
        sarah.is_available = False
        db.commit()
    finally:
        db.close()

    res2 = client.post("/api/v1/tickets/create", json={
        "customer_id": 2,
        "title": "Second billing query",
        "description": "Need invoice clarification for ORD-445566.",
        "category": "Billing",
        "order_id": "ORD-445566",
    })
    assert res2.status_code == 200
    ticket2 = res2.json()
    assert ticket2["assigned_agent_name"] != "Sarah Connor"

    db = SessionLocal()
    try:
        sarah = db.query(Agent).filter(Agent.email == "agent.sarah@intellidesk.ai").first()
        sarah.is_available = True
        db.commit()
    finally:
        db.close()

def test_weekend_and_holiday_sla_calculation():
    friday_1600 = datetime(2026, 11, 13, 16, 0, 0, tzinfo=timezone.utc)
    holidays = ["2026-11-16"]

    deadline = SLAEngine.calculate_deadline(
        start_dt=friday_1600,
        allowed_hours=4.0,
        holidays=holidays,
    )

    assert deadline.year == 2026
    assert deadline.month == 11
    assert deadline.day == 17
    assert deadline.hour == 11
    assert deadline.minute == 0

def test_sla_75_percent_warning_and_breach():
    monday_0900 = datetime(2026, 11, 9, 9, 0, 0, tzinfo=timezone.utc)
    SystemClock.set_simulated_time(monday_0900)

    res = client.post("/api/v1/tickets/create", json={
        "customer_id": 3,
        "title": "QuantumRouter Complete Failure",
        "description": "Entire network is offline, ORD-778899 completely dead.",
        "category": "Technical",
        "severity": 5,
        "customer_impact": 5,
        "order_id": "ORD-778899",
    })
    assert res.status_code == 200
    ticket = res.json()
    ticket_id = ticket["id"]
    assert ticket["sla_hours"] == 4.0
    assert ticket["sla_warning_sent"] is False
    assert ticket["sla_breached"] is False

    SystemClock.advance_time(hours=3, minutes=10)
    sla_check1 = client.post("/api/v1/tickets/check-sla")
    assert sla_check1.status_code == 200
    assert sla_check1.json()["warnings_sent"] >= 1

    t_after_warn = client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert t_after_warn["sla_warning_sent"] is True
    assert t_after_warn["sla_breached"] is False

    SystemClock.advance_time(hours=1)
    sla_check2 = client.post("/api/v1/tickets/check-sla")
    assert sla_check2.status_code == 200
    assert sla_check2.json()["breaches_escalated"] >= 1

    t_after_breach = client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert t_after_breach["sla_breached"] is True
    assert t_after_breach["status"] == "ESCALATED"
