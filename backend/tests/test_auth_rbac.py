import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.clock import SystemClock
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import _legacy_hash, get_password_hash, create_access_token
from app.main import app
from app.models.customer import Customer
from app.models.system import AuditLog
from app.models.user import User

client = TestClient(app)
PW = "Test-Passw0rd!"


@pytest.fixture(autouse=True)
def auth_on(fake_llm):
    settings.AUTH_ENABLED = True
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    yield
    settings.AUTH_ENABLED = False


def make_user(role, legacy=False):
    email = f"{role}-{uuid.uuid4().hex[:8]}@test.local"
    db = SessionLocal()
    try:
        u = User(email=email, full_name=f"{role} user", role=role, is_active=True,
                 hashed_password=_legacy_hash(PW) if legacy else get_password_hash(PW))
        db.add(u); db.flush()
        cid = None
        if role == "customer":
            c = Customer(user_id=u.id, name="Cust " + email[:6], email=email)
            db.add(c); db.flush(); cid = c.id
        db.commit()
        return email, cid
    finally:
        db.close()


def login(email, password=PW):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def hdr(email):
    return {"Authorization": f"Bearer {login(email).json()['access_token']}"}


def test_unauthenticated_requests_are_rejected():
    for method, url in [("get", "/api/v1/tickets"), ("get", "/api/v1/kb/documents"), ("get", "/api/v1/analytics/monitoring"),
                        ("post", "/api/v1/chat/message"), ("get", "/api/v1/system/config")]:
        assert getattr(client, method)(url).status_code == 401, url
    assert client.get("/api/v1/health").status_code == 200


def test_login_success_failure_and_audit():
    email, _ = make_user("agent")
    ok = login(email)
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "agent" and ok.json()["access_token"]
    assert login(email, "wrong").status_code == 401
    assert login("nobody@test.local").status_code == 401
    db = SessionLocal()
    try:
        events = {a.event_type for a in db.query(AuditLog).filter(AuditLog.actor_id == email).all()}
        assert {"LOGIN_SUCCESS", "LOGIN_FAILED"} <= events
    finally:
        db.close()


def test_legacy_sha256_hash_still_logs_in_and_is_upgraded_to_bcrypt():
    email, _ = make_user("agent", legacy=True)
    assert login(email).status_code == 200
    db = SessionLocal()
    try:
        assert db.query(User).filter(User.email == email).first().hashed_password.startswith("$2")
    finally:
        db.close()


def test_invalid_and_tampered_tokens_rejected():
    assert client.get("/api/v1/tickets", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    email, _ = make_user("agent")
    tok = login(email).json()["access_token"]
    assert client.get("/api/v1/tickets", headers={"Authorization": f"Bearer {tok[:-3]}xyz"}).status_code == 401


def test_customer_cannot_use_staff_or_admin_endpoints():
    email, _ = make_user("customer")
    h = hdr(email)
    assert client.get("/api/v1/tickets", headers=h).status_code == 403
    assert client.get("/api/v1/kb/documents", headers=h).status_code == 403
    assert client.get("/api/v1/analytics/monitoring", headers=h).status_code == 403
    assert client.put("/api/v1/system/config/sla_config", json={"warning_ratio": 0.5}, headers=h).status_code == 403
    assert client.post("/api/v1/kb/documents/ingest", headers=h, json={"title": "x", "content": "y" * 80}).status_code == 403


def test_agent_can_read_but_not_manage_knowledge_base_or_config():
    email, _ = make_user("agent")
    h = hdr(email)
    assert client.get("/api/v1/tickets", headers=h).status_code == 200
    assert client.get("/api/v1/kb/documents", headers=h).status_code == 200
    assert client.post("/api/v1/kb/documents/ingest", headers=h, json={"title": "x", "content": "y" * 80}).status_code == 403
    assert client.post("/api/v1/kb/documents/upload", headers=h, files={"file": ("a.txt", b"hello" * 20, "text/plain")}).status_code == 403
    assert client.post("/api/v1/kb/documents/1/rollback", headers=h, json={"target_version_number": 1}).status_code == 403
    assert client.put("/api/v1/system/config/sla_config", json={"warning_ratio": 0.5}, headers=h).status_code == 403
    assert client.post("/api/v1/system/clock/set", headers=h, json={"simulated_time": "2026-11-11T10:00:00Z"}).status_code == 403


def test_admin_can_manage_everything():
    email, _ = make_user("admin")
    h = hdr(email)
    assert client.put("/api/v1/system/config/sla_config", json={"warning_ratio": 0.8}, headers=h).status_code == 200
    assert client.get("/api/v1/system/audit-logs", headers=h).status_code == 200
    r = client.post("/api/v1/kb/documents/upload", headers=h, data={"force_activation": "true", "title": f"RBAC Doc {uuid.uuid4().hex[:6]}"},
                    files={"file": ("a.txt", b"# Shipping\nStandard shipping takes five working days within the country for all orders.\n", "text/plain")})
    assert r.status_code == 200, r.text


def test_denied_attempts_are_audited():
    email, _ = make_user("customer")
    client.get("/api/v1/tickets", headers=hdr(email))
    db = SessionLocal()
    try:
        row = db.query(AuditLog).filter(AuditLog.event_type == "ACCESS_DENIED", AuditLog.actor_id == email).first()
        assert row and "/api/v1/tickets" in row.resource_id
    finally:
        db.close()


def test_customer_cannot_chat_as_someone_else_or_read_other_conversations():
    e1, c1 = make_user("customer")
    e2, c2 = make_user("customer")
    h1, h2 = hdr(e1), hdr(e2)
    assert client.post("/api/v1/chat/message", headers=h1, json={"session_id": "x", "customer_id": c2, "content": "hi"}).status_code == 403
    own = client.post("/api/v1/chat/message", headers=h1, json={"session_id": "iso-1", "content": "My order ORD-424242 is late"})
    assert own.status_code == 200
    conv_id, sid = own.json()["conversation_id"], own.json()["session_id"]
    assert client.get(f"/api/v1/chat/history?conversation_id={conv_id}", headers=h1).status_code == 200
    assert client.get(f"/api/v1/chat/history?conversation_id={conv_id}", headers=h2).status_code == 404
    stolen = client.post("/api/v1/chat/message", headers=h2, json={"session_id": sid, "content": "what was my order number?"}).json()
    assert stolen["conversation_id"] != conv_id and stolen["session_id"] != sid
    assert "ORD-424242" not in fake_llm_last_text(stolen)


def fake_llm_last_text(_):
    from app.services.ai_provider import get_llm_provider
    call = get_llm_provider().calls[-1]
    return call["system"] + " ".join(m["content"] for m in call["messages"])


def test_kb_query_access_level_is_capped_by_role():
    admin_email, _ = make_user("admin")
    cust_email, _ = make_user("customer")
    title = f"Internal Runbook {uuid.uuid4().hex[:6]}"
    r = client.post("/api/v1/kb/documents/ingest", headers=hdr(admin_email), json={
        "title": title, "access_level": "internal", "force_activation": True,
        "content": "# Escalation Matrix\nZorblax escalation matrix: page the duty manager immediately for sev one incidents."})
    assert r.status_code == 200, r.text
    q = {"question": "What is the zorblax escalation matrix for sev one incidents?", "user_access_level": "internal"}
    assert client.post("/api/v1/kb/query", headers=hdr(cust_email), json=q).json()["is_refusal"] is True
    assert client.post("/api/v1/kb/query", headers=hdr(admin_email), json=q).json()["is_refusal"] is False


def test_inactive_user_cannot_login():
    email, _ = make_user("agent")
    db = SessionLocal()
    try:
        db.query(User).filter(User.email == email).first().is_active = False
        db.commit()
    finally:
        db.close()
    assert login(email).status_code == 401


def test_tokens_are_not_signed_with_a_hardcoded_secret():
    import inspect, app.core.security as sec
    assert "intellidesk-super-secret" not in inspect.getsource(sec) and "intellidesk-super-secret" not in open("app/core/config.py").read()
