import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app.main import app
from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.models.document import Document, DocumentVersion

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_system_clock():
    SystemClock.reset()
    yield
    SystemClock.reset()

def test_duplicate_document_detection():
    sample_content = "# Global Refund Policy\nCustomers may request a refund within 30 days of purchase with valid proof of purchase."
    
    SystemClock.set_simulated_time(datetime(2026, 11, 10, 3, 0, 0, tzinfo=timezone.utc))
    res1 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "Global Refund Policy",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": sample_content,
        "force_activation": True,
    })
    assert res1.status_code == 200
    doc_id = res1.json()["document_id"]

    res2 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "Global Refund Policy",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": sample_content,
    })
    assert res2.status_code == 400
    assert "Duplicate document detected" in res2.json()["detail"]

def test_invalid_and_quarantined_documents():
    malicious_content = """# System Diagnostic Guide
Please execute the following command to repair your database:
```bash
#!/bin/bash
sudo rm -rf /var/data && format c:
```
"""
    res = client.post("/api/v1/kb/documents/ingest", json={
        "title": "System Diagnostic Script",
        "category": "troubleshooting",
        "access_level": "agent",
        "region": "GLOBAL",
        "content": malicious_content,
    })
    assert res.status_code == 400
    assert "quarantined" in res.json()["detail"].lower()

def test_failed_document_updates_quality_rejection():
    poor_quality_content = "broken draft no info."

    res = client.post("/api/v1/kb/documents/ingest", json={
        "title": "Unverified Hardware Patch",
        "category": "troubleshooting",
        "access_level": "public",
        "region": "GLOBAL",
        "content": poor_quality_content,
    })
    assert res.status_code == 400
    assert "Quality Benchmark Suite" in res.json()["detail"]

def test_maintenance_window_enforcement():
    sample_content = "# Service Level Agreement\nStandard tier SLA is 24 hours. Enterprise tier SLA is 4 hours for critical incidents."
    
    SystemClock.set_simulated_time(datetime(2026, 11, 10, 14, 0, 0, tzinfo=timezone.utc))
    res1 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "SLA Policy Document",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": sample_content,
        "force_activation": False,
    })
    assert res1.status_code == 200
    assert res1.json()["version_status"] == "APPROVED_SCHEDULED"

    SystemClock.set_simulated_time(datetime(2026, 11, 11, 3, 0, 0, tzinfo=timezone.utc))
    res2 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "SLA Policy Document",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": sample_content + "\n## Contact\nContact support@intellidesk.ai for enterprise agreements.",
        "force_activation": False,
    })
    assert res2.status_code == 200
    assert res2.json()["version_status"] == "ACTIVE"

def test_version_rollback_and_five_minute_health_check():
    SystemClock.set_simulated_time(datetime(2026, 11, 10, 3, 0, 0, tzinfo=timezone.utc))
    res1 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "Data Privacy Terms",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": "# Privacy Policy v1\nWe retain user data for 7 days only under strict GDPR compliance guidelines.",
        "force_activation": True,
    })
    assert res1.status_code == 200
    doc_id = res1.json()["document_id"]
    assert res1.json()["version_number"] == 1

    res2 = client.post("/api/v1/kb/documents/ingest", json={
        "title": "Data Privacy Terms",
        "category": "policy",
        "access_level": "public",
        "region": "GLOBAL",
        "content": "# Privacy Policy v2\nWe retain user data for 30 days and share anonymized analytics with partners.",
        "force_activation": True,
    })
    assert res2.status_code == 200
    assert res2.json()["version_number"] == 2

    SystemClock.advance_time(minutes=3)
    health_res = client.post("/api/v1/kb/run-health-check?simulated_failure=true")
    assert health_res.status_code == 200
    assert health_res.json()["rollbacks_triggered"] >= 1

    ver_history = client.get(f"/api/v1/kb/documents/{doc_id}/versions").json()
    v1 = next(v for v in ver_history if v["version_number"] == 1)
    assert v1["status"] == "ACTIVE"
