import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.clock import SystemClock
from datetime import datetime, timezone

client = TestClient(app)

def test_health_check_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert "clock" in data
    assert "modules" in data
    assert data["modules"]["task_1_sentiment_escalation"] == "active"

def test_simulated_clock_flow():
    reset_res = client.post("/api/v1/system/clock/reset")
    assert reset_res.status_code == 200

    set_res = client.post("/api/v1/system/clock/set", json={"simulated_time": "2026-11-06T23:00:00Z"})
    assert set_res.status_code == 200
    assert set_res.json()["is_simulated"] is True

    clock_res = client.get("/api/v1/system/clock")
    assert clock_res.status_code == 200
    clock_data = clock_res.json()
    assert clock_data["is_simulated"] is True
    assert clock_data["is_business_hours"] is False

    adv_res = client.post("/api/v1/system/clock/advance", json={"hours": 60})
    assert adv_res.status_code == 200
    adv_data = adv_res.json()
    assert adv_data["is_simulated"] is True

    monday_res = client.get("/api/v1/system/clock")
    monday_data = monday_res.json()
    assert monday_data["is_business_hours"] is True
    assert monday_data["is_weekend"] is False

    client.post("/api/v1/system/clock/reset")
    assert SystemClock.is_simulated() is False
