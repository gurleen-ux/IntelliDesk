import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.customer import Customer
from app.models.user import User
from app.services import ai_provider as ap

client = TestClient(app)


@pytest.fixture
def auth_on():
    settings.AUTH_ENABLED = True
    yield
    settings.AUTH_ENABLED = False


def signup(email=None, password="Secret123", name="Test Person"):
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    return email, client.post("/api/v1/auth/register", json={"full_name": name, "email": email, "password": password})


def test_signup_creates_customer_who_can_log_in_and_chat(auth_on, fake_llm):
    email, r = signup()
    assert r.status_code == 201 and r.json()["user"]["role"] == "customer" and r.json()["user"]["customer_id"]
    login = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": "Secret123"})
    assert login.status_code == 200
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    chat = client.post("/api/v1/chat/message", headers=hdr, json={"session_id": "su-1", "content": "Hello, I need some help"})
    assert chat.status_code == 200
    assert client.get("/api/v1/tickets", headers=hdr).status_code == 403


def test_signup_rejects_duplicates_and_weak_input(auth_on):
    email, first = signup()
    assert first.status_code == 201
    assert signup(email)[1].status_code == 409
    assert signup(password="short1")[1].status_code == 400
    assert signup(password="onlyletters")[1].status_code == 400
    assert signup(password="12345678")[1].status_code == 400
    assert signup(email="not-an-email")[1].status_code == 400
    assert signup(name="x")[1].status_code == 400


def test_signup_never_creates_staff_without_the_access_code(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_SIGNUP_CODE", "")
    email = f"sneaky-{uuid.uuid4().hex[:6]}@example.com"
    r = client.post("/api/v1/auth/register", json={"full_name": "Sneaky", "email": email, "password": "Secret123", "role": "admin"})
    assert r.status_code == 403
    db = SessionLocal()
    try:
        assert db.query(User).filter(User.email == email).count() == 0
    finally:
        db.close()


class _R:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    def json(self):
        return self._p


def test_gemini_request_shape_and_parse(monkeypatch):
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, body=json)
        return _R(200, {"candidates": [{"content": {"parts": [{"text": "Hi "}, {"text": "there"}]}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    out = ap.GeminiProvider("key", "gemini-x", "https://g.example/v1beta").complete(
        "SYS", [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}])
    assert out == "Hi there"
    assert seen["url"] == "https://g.example/v1beta/models/gemini-x:generateContent" and seen["headers"]["x-goog-api-key"] == "key"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert [c["role"] for c in seen["body"]["contents"]] == ["user", "model", "user"]


def test_openai_compatible_works_with_and_without_key(monkeypatch):
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, body=json)
        return _R(200, {"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    assert ap.OpenAICompatibleProvider("http://localhost:11434/v1/", "", "llama3").complete("S", [{"role": "user", "content": "x"}]) == "ok"
    assert seen["url"] == "http://localhost:11434/v1/chat/completions" and seen["headers"] == {}
    ap.OpenAICompatibleProvider("https://api.groq.com/openai/v1", "k", "m").complete("S", [{"role": "user", "content": "x"}])
    assert seen["headers"]["Authorization"] == "Bearer k"


@pytest.mark.parametrize("cls,args", [(ap.GeminiProvider, ("k", "m", "https://x")), (ap.OpenAICompatibleProvider, ("https://x", "k", "m"))])
def test_new_providers_report_failures_as_unavailable(monkeypatch, cls, args):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R(429, {"error": {"message": "quota"}}))
    with pytest.raises(ap.ProviderUnavailableError, match="429"):
        cls(*args).complete("S", [{"role": "user", "content": "x"}])
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R(200, {"candidates": [], "choices": []}))
    with pytest.raises(ap.ProviderUnavailableError):
        cls(*args).complete("S", [{"role": "user", "content": "x"}])


def test_provider_selection_from_settings(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.setattr(settings, k, "")
    with pytest.raises(ap.ProviderUnavailableError):
        ap.get_llm_provider()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "g")
    assert ap.get_llm_provider().name == "gemini"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_BASE_URL", "http://localhost:11434/v1")
    with pytest.raises(ap.ProviderUnavailableError, match="LLM_MODEL"):
        ap.get_llm_provider()
    monkeypatch.setattr(settings, "LLM_MODEL", "llama3")
    assert ap.get_llm_provider().name == "compatible"


def test_ai_health_reports_configuration_without_secrets(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "LLM_BASE_URL"):
        monkeypatch.setattr(settings, k, "")
    assert client.get("/api/v1/chat/ai-health").json() == {"configured": False}
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "secret-value")
    body = client.get("/api/v1/chat/ai-health")
    assert body.json() == {"configured": True} and "secret-value" not in body.text


def test_demo_data_runs_through_real_pipeline_then_can_be_removed():
    r = client.post("/api/v1/system/demo-data", json={"conversations": 30, "days": 5, "seed": 11})
    assert r.status_code == 200
    s = r.json()
    assert s["demo_customers"] == 12 and s["messages"] >= 30 and s["tickets"] > 0 and s["escalations"] > 0 and s["monitoring_events"] > 0
    kpis = client.get("/api/v1/analytics/dashboard").json()
    assert sum(x["value"] if "value" in x else x.get("count", 0) for x in kpis["sentiment_distribution"]) > 0
    emotions = {m["emotion"] for m in []}
    db = SessionLocal()
    try:
        from app.models.session import Message
        seen = {m.emotion for m in db.query(Message).filter(Message.sender_type == "customer").all()}
        langs = {m.detected_language for m in db.query(Message).filter(Message.sender_type == "customer").all()}
        assert {"Sarcastic", "Frustrated"} & seen and len(langs) >= 3
        assert not any("AI" in (m.content or "") and "answer" in (m.content or "").lower() and m.sender_type == "assistant" and "demo traffic" not in m.content
                       for m in db.query(Message).filter(Message.sender_type == "assistant").all())
    finally:
        db.close()
    removed = client.delete("/api/v1/system/demo-data").json()["removed"]
    assert removed["messages"] == s["messages"]
    assert client.get("/api/v1/system/demo-data").json() == {k: 0 for k in s}


def test_demo_data_requires_admin_and_validates_input(auth_on):
    assert client.post("/api/v1/system/demo-data", json={}).status_code == 401
    settings.AUTH_ENABLED = False
    assert client.post("/api/v1/system/demo-data", json={"conversations": 0}).status_code == 400


def test_dashboard_kpis_count_escalated_tickets_as_open_and_do_not_fake_trends():
    from app.core.clock import SystemClock
    from datetime import datetime, timezone
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    client.post("/api/v1/chat/message", json={"session_id": "kpi-1", "customer_id": 3, "content": "Someone hacked my account and changed my password"})
    kpis = client.get("/api/v1/analytics/dashboard").json()["kpis"]
    assert kpis["open_tickets"] >= 1
    assert kpis["conversations_change_pct"] is None


def test_sentiment_slices_are_disjoint_and_sum_to_customer_messages(fake_llm):
    from app.core.clock import SystemClock
    from datetime import datetime, timezone
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc))
    for i, text in enumerate(["Thanks, that was really helpful!", "This is ridiculous, NOBODY helps me!!!", "How do I reset my router?"]):
        client.post("/api/v1/chat/message", json={"session_id": f"sl-{i}", "customer_id": 1 + i, "content": text})
    dist = {x["name"]: x["value"] for x in client.get("/api/v1/analytics/dashboard").json()["sentiment_distribution"]}
    assert sum(dist.values()) == 3 and dist["Positive"] == 1 and dist["Frustrated"] == 1 and dist["Neutral"] == 1


def staff_signup(role, code, email=None):
    email = email or f"{role}-{uuid.uuid4().hex[:8]}@example.com"
    return email, client.post("/api/v1/auth/register", json={"full_name": "Staff Person", "email": email, "password": "Secret123", "role": role, "access_code": code})


def test_staff_signup_needs_the_server_side_access_code(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "AGENT_SIGNUP_CODE", "")
    monkeypatch.setattr(settings, "ADMIN_SIGNUP_CODE", "")
    assert staff_signup("admin", "anything")[1].status_code == 403
    assert staff_signup("agent", "")[1].status_code == 403
    monkeypatch.setattr(settings, "ADMIN_SIGNUP_CODE", "adm-code-1")
    monkeypatch.setattr(settings, "AGENT_SIGNUP_CODE", "agt-code-1")
    assert staff_signup("admin", "wrong")[1].status_code == 403
    assert staff_signup("admin", "agt-code-1")[1].status_code == 403
    email, ok = staff_signup("admin", "adm-code-1")
    assert ok.status_code == 201 and ok.json()["user"]["role"] == "admin"
    hdr = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert client.get("/api/v1/system/config", headers=hdr).status_code == 200
    assert client.get("/api/v1/analytics/dashboard", headers=hdr).status_code == 200


def test_agent_signup_creates_a_routable_agent_without_admin_rights(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "AGENT_SIGNUP_CODE", "agt-code-2")
    email, r = staff_signup("agent", "agt-code-2")
    assert r.status_code == 201 and r.json()["user"]["role"] == "agent" and r.json()["user"]["customer_id"] is None
    hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/tickets", headers=hdr).status_code == 200
    assert client.put("/api/v1/system/config/sla_config", json={"warning_ratio": 0.5}, headers=hdr).status_code == 403
    from app.models.agent import Agent
    db = SessionLocal()
    try:
        a = db.query(Agent).filter(Agent.email == email).first()
        assert a and a.skills == ["General"]
    finally:
        db.close()


def test_unknown_role_is_rejected(auth_on):
    assert staff_signup("superuser", "x")[1].status_code == 400


def conn(**kw):
    return client.put("/api/v1/system/ai-connection", json=kw)


def test_ai_connection_saved_in_settings_is_used_and_key_is_never_returned(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "LLM_BASE_URL"):
        monkeypatch.setattr(settings, k, "")
    assert client.get("/api/v1/system/ai-connection").json()["source"] == "none"
    r = conn(provider="gemini", api_key="AIza-super-secret-1234", model="gemini-x")
    assert r.status_code == 200 and r.json()["source"] == "settings" and r.json()["key_hint"] == "...1234"
    assert "super-secret" not in r.text and "super-secret" not in client.get("/api/v1/system/ai-connection").text
    assert "super-secret" not in client.get("/api/v1/system/config").text
    assert ap.get_llm_provider().name == "gemini" and ap.get_llm_provider().model == "gemini-x"
    assert client.get("/api/v1/chat/ai-health").json() == {"configured": True}
    kept = conn(provider="gemini", model="gemini-y")
    assert kept.json()["key_hint"] == "...1234" and ap.get_llm_provider().model == "gemini-y"
    assert client.delete("/api/v1/system/ai-connection").json()["source"] == "none"
    assert client.get("/api/v1/chat/ai-health").json() == {"configured": False}


def test_ai_connection_validation_and_audit():
    assert conn(provider="nope", api_key="x").status_code == 400
    assert conn(provider="openai").status_code == 400
    assert conn(provider="compatible", base_url="http://localhost:11434/v1").status_code == 400
    assert conn(provider="compatible", base_url="http://localhost:11434/v1", model="llama3").status_code == 200
    assert ap.get_llm_provider().name == "compatible"
    logs = client.get("/api/v1/system/audit-logs?event_type=AI_CONNECTION_CHANGED").json()
    assert logs and "api_key" not in str(logs[0]["details"])


def test_ai_connection_test_endpoint_reports_success_and_failure(monkeypatch):
    conn(provider="openai", api_key="sk-test-0000", model="m")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R(200, {"choices": [{"message": {"content": "OK"}}]}))
    ok = client.post("/api/v1/system/ai-connection/test").json()
    assert ok["ok"] is True and ok["provider"] == "openai"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R(401, {"error": {"message": "Incorrect API key"}}))
    bad = client.post("/api/v1/system/ai-connection/test").json()
    assert bad["ok"] is False and "401" in bad["detail"] and "Incorrect API key" in bad["detail"]


def test_ai_connection_is_admin_only(auth_on):
    email, r = signup()
    hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/system/ai-connection", headers=hdr).status_code == 403
    assert client.put("/api/v1/system/ai-connection", json={"provider": "openai", "api_key": "k"}, headers=hdr).status_code == 403
    assert client.post("/api/v1/system/ai-connection/test", headers=hdr).status_code == 403


def test_staff_signup_works_without_any_env_code_using_the_generated_one(auth_on, monkeypatch):
    from app.core.signup_codes import get_code
    monkeypatch.setattr(settings, "ADMIN_SIGNUP_CODE", "")
    monkeypatch.setattr(settings, "AGENT_SIGNUP_CODE", "")
    code = get_code("admin")
    assert code.startswith("admin-") and get_code("admin") == code and get_code("agent") != code
    wrong = staff_signup("admin", "nope")[1]
    assert wrong.status_code == 403 and "backend terminal" in wrong.json()["detail"]
    ok = staff_signup("admin", f"  {code} ")[1]
    assert ok.status_code == 201 and ok.json()["user"]["role"] == "admin"
    assert staff_signup("agent", code)[1].status_code == 403


def test_env_code_wins_over_the_generated_one(auth_on, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_SIGNUP_CODE", "my-own-code")
    assert staff_signup("admin", "my-own-code")[1].status_code == 201


class _Broken(ap.LLMProvider):
    def complete(self, system_prompt, messages):
        raise ap.ProviderUnavailableError("gemini HTTP 404: model not found")


def _ingest_policy():
    client.post("/api/v1/kb/documents/ingest", json={
        "title": "Return Policy Doc", "category": "policy", "access_level": "public", "force_activation": True,
        "content": "# Return Window\nCustomers may return unused hardware within 30 days of delivery for a full refund.\n# Refunds\nApproved refunds are processed within 5 business days after inspection."})


def test_model_offline_but_documentation_found_gives_sourced_extract_not_a_fake_answer():
    _ingest_policy()
    ap.set_llm_provider_override(_Broken())
    body = client.post("/api/v1/chat/message", json={"session_id": "deg-1", "customer_id": 1, "content": "How many days do I have to return hardware for a refund?"}).json()
    assert body["ai_status"] == "degraded" and "30 days" in body["content"] and "offline" in body["content"]
    assert body["citations"] and body["citations"][0]["document_title"] == "Return Policy Doc"


def test_model_offline_and_no_documentation_stays_honest():
    ap.set_llm_provider_override(_Broken())
    body = client.post("/api/v1/chat/message", json={"session_id": "deg-2", "customer_id": 1, "content": "What is the weather on Mars today?"}).json()
    assert body["ai_status"] == "unavailable" and body["citations"] == [] and "unavailable" in body["content"].lower()


def test_failure_reason_is_shown_to_staff_but_never_to_customers(auth_on):
    ap.set_llm_provider_override(_Broken())
    email, cust = signup()
    ch = {"Authorization": f"Bearer {cust.json()['access_token']}"}
    r = client.post("/api/v1/chat/message", headers=ch, json={"session_id": "err-1", "content": "Hello there my friend"}).json()
    assert r["ai_status"] == "unavailable" and r["ai_error"] is None
    settings.AUTH_ENABLED = False
    r = client.post("/api/v1/chat/message", json={"session_id": "err-2", "customer_id": 1, "content": "Hello there my friend"}).json()
    assert "model not found" in r["ai_error"]
