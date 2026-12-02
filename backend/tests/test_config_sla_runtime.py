from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.main import app
from app.models.agent import Agent
from app.models.system import Holiday
from app.models.ticket import Escalation, Ticket
from app.services.ticket import SLAEngine

client = TestClient(app)
WED_10 = datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc)
FRI_17 = datetime(2026, 11, 13, 17, 0, tzinfo=timezone.utc)
SAT_10 = datetime(2026, 11, 14, 10, 0, tzinfo=timezone.utc)


def put_cfg(key, value):
    return client.put(f"/api/v1/system/config/{key}", json=value)


def new_ticket(category="Technical", severity=3, customer_id=2):
    r = client.post("/api/v1/tickets/create", json={
        "customer_id": customer_id, "title": "Router drops connection", "description": "The router drops the connection every hour",
        "category": category, "severity": severity})
    assert r.status_code == 200, r.text
    return r.json()


def reset_agents(**kw):
    db = SessionLocal()
    try:
        for a in db.query(Agent).all():
            a.current_workload, a.is_available = 0, True
            for k, v in kw.items():
                setattr(a, k, v)
        db.commit()
    finally:
        db.close()


def test_deadline_skips_weekend_by_default():
    d = SLAEngine.calculate_deadline(FRI_17, 4.0, [])
    assert d == datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)


def test_configured_holiday_is_skipped():
    d = SLAEngine.calculate_deadline(FRI_17, 4.0, ["2026-11-16"])
    assert d == datetime(2026, 11, 17, 12, 0, tzinfo=timezone.utc)


def test_weekend_definition_is_configurable():
    assert put_cfg("business_hours_config", {"days": [0, 1, 2, 3, 4, 5]}).status_code == 200
    d = SLAEngine.calculate_deadline(FRI_17, 4.0, [])
    assert d == datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc)


def test_business_hours_are_configurable():
    put_cfg("business_hours_config", {"start": "08:00", "end": "20:00"})
    assert SLAEngine.calculate_deadline(WED_10, 12.0, []) == datetime(2026, 11, 12, 10, 0, tzinfo=timezone.utc)


def test_elapsed_excludes_weekend_and_holiday():
    mon = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)
    assert SLAEngine.calculate_elapsed_business_seconds(FRI_17, mon, []) == 4 * 3600
    assert SLAEngine.calculate_elapsed_business_seconds(FRI_17, mon, ["2026-11-16"]) == 3600


def test_invalid_config_is_rejected_with_clear_message():
    assert put_cfg("sla_hours_config", {"HIGH": -3}).status_code == 400
    assert put_cfg("business_hours_config", {"start": "19:00", "end": "09:00"}).status_code == 400
    assert put_cfg("nope", {"a": 1}).status_code == 400
    assert put_cfg("sla_config", {"warning_ratio": 1.5}).status_code == 400


def test_runtime_sla_change_recalculates_open_ticket_deadlines():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    t = new_ticket(severity=4)
    old_deadline = datetime.fromisoformat(t["sla_deadline"])
    res = put_cfg("sla_hours_config", {t["priority"]: 1.0})
    assert res.status_code == 200 and res.json()["tickets_recalculated"] >= 1
    again = client.get(f"/api/v1/tickets/{t['id']}").json()
    new_deadline = datetime.fromisoformat(again["sla_deadline"])
    assert again["sla_hours"] == 1.0 and new_deadline < old_deadline
    assert new_deadline == datetime(2026, 11, 11, 11, 0, tzinfo=timezone.utc)
    hist = client.get(f"/api/v1/tickets/{t['id']}/history").json()
    assert any(h["action"] == "sla_recalculated" for h in hist)


def test_adding_a_holiday_pushes_open_deadlines():
    SystemClock.set_simulated_time(FRI_17)
    reset_agents()
    t = new_ticket(severity=3)
    before = datetime.fromisoformat(t["sla_deadline"])
    r = client.post("/api/v1/system/holidays", json={"name": "Test Day", "date": "2026-11-16"})
    assert r.status_code == 200 and r.json()["tickets_recalculated"] >= 1
    after = datetime.fromisoformat(client.get(f"/api/v1/tickets/{t['id']}").json()["sla_deadline"])
    assert after > before
    hid = [h for h in client.get("/api/v1/system/holidays").json() if h["date"] == "2026-11-16"][0]["id"]
    client.delete(f"/api/v1/system/holidays/{hid}")
    assert datetime.fromisoformat(client.get(f"/api/v1/tickets/{t['id']}").json()["sla_deadline"]) == before


def test_75_percent_warning_then_breach_escalates_with_destination_and_status():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    put_cfg("sla_hours_config", {"MEDIUM": 4.0, "HIGH": 4.0, "CRITICAL": 4.0, "LOW": 4.0})
    t = new_ticket(severity=3)
    SystemClock.advance_time(hours=3, minutes=1)
    assert client.post("/api/v1/tickets/check-sla").json()["warnings_sent"] >= 1
    assert client.get(f"/api/v1/tickets/{t['id']}").json()["sla_warning_sent"] is True
    SystemClock.advance_time(hours=2)
    res = client.post("/api/v1/tickets/check-sla").json()
    assert res["breaches_escalated"] >= 1
    db = SessionLocal()
    try:
        esc = db.query(Escalation).filter(Escalation.ticket_id == t["id"]).first()
        assert esc and esc.destination == "supervisor" and esc.status == "OPEN" and esc.triggered_condition
    finally:
        db.close()


def test_warning_ratio_is_configurable():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    put_cfg("sla_hours_config", {"MEDIUM": 4.0, "HIGH": 4.0, "CRITICAL": 4.0, "LOW": 4.0})
    put_cfg("sla_config", {"warning_ratio": 0.5})
    t = new_ticket(severity=3)
    SystemClock.advance_time(hours=2, minutes=1)
    client.post("/api/v1/tickets/check-sla")
    assert client.get(f"/api/v1/tickets/{t['id']}").json()["sla_warning_sent"] is True


def test_after_hours_critical_goes_to_on_call_and_normal_waits():
    SystemClock.set_simulated_time(datetime(2026, 11, 11, 23, 0, tzinfo=timezone.utc))
    reset_agents()
    db = SessionLocal()
    try:
        agents = db.query(Agent).order_by(Agent.id).all()
        for a in agents:
            a.is_on_call = False
        agents[0].is_on_call = True
        oncall = agents[0].name
        db.commit()
    finally:
        db.close()
    critical = new_ticket(severity=5)
    normal = new_ticket(severity=1)
    assert critical["assigned_agent_name"] == oncall and "on-call" in critical["routing_note"].lower()
    assert normal["assigned_agent_name"] is None and "next working day" in normal["routing_note"].lower()


def test_all_agents_unavailable_leaves_ticket_in_queue_with_reason():
    SystemClock.set_simulated_time(WED_10)
    reset_agents(is_available=False)
    t = new_ticket()
    assert t["assigned_agent_name"] is None and "No agents available" in t["routing_note"]
    reset_agents()


def test_full_capacity_agents_are_skipped():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    db = SessionLocal()
    try:
        for a in db.query(Agent).all():
            a.current_workload = a.max_capacity
        db.commit()
    finally:
        db.close()
    t = new_ticket()
    assert t["assigned_agent_name"] is None and "full capacity" in t["routing_note"]
    reset_agents()


def test_ticket_has_structured_fields_and_masked_handoff():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    r = client.post("/api/v1/tickets/create", json={
        "customer_id": 2, "title": "Billing", "category": "Billing", "order_id": "ORD-909090",
        "description": "Charged twice for my router. Call me on +1 415 555 0134 or mail jane.roe@example.com, card 4111 1111 1111 1111"}).json()
    assert r["order_id"] == "ORD-909090" and r["product"] == "router"
    masked = r["handoff_summary_masked"]
    assert "jane.roe@example.com" not in masked and "4111 1111 1111 1111" not in masked


def test_configurable_unresolved_negative_minutes_and_escalation_fields():
    SystemClock.set_simulated_time(WED_10)
    put_cfg("escalation_config", {"unresolved_negative_minutes": 5})
    sid = "s-unres-1"
    client.post("/api/v1/chat/message", json={"session_id": sid, "customer_id": 3, "content": "This is terrible, I am very unhappy with the service"})
    SystemClock.advance_time(minutes=6)
    assert client.post("/api/v1/chat/check-escalations").json()["escalated_conversations"] >= 1
    db = SessionLocal()
    try:
        e = db.query(Escalation).filter(Escalation.triggered_condition == "UNRESOLVED_NEGATIVE_5MIN").order_by(Escalation.id.desc()).first()
        assert e and e.conversation_id and e.escalation_reason and e.conversation_summary and e.status == "OPEN" and e.created_at
    finally:
        db.close()


def test_escalation_management_list_filter_and_status_change():
    SystemClock.set_simulated_time(WED_10)
    r = client.post("/api/v1/chat/message", json={"session_id": "esc-1", "customer_id": 3, "content": "Someone hacked my account and changed my password"}).json()
    assert r["is_escalated"]
    rows = client.get("/api/v1/escalations?status=OPEN&priority=CRITICAL").json()
    assert rows and rows[0]["destination"] and rows[0]["trigger_condition"] and rows[0]["summary"] and rows[0]["status"] == "OPEN"
    eid = rows[0]["id"]
    assert client.patch(f"/api/v1/escalations/{eid}", json={"status": "ACKNOWLEDGED"}).json()["status"] == "ACKNOWLEDGED"
    assert client.patch(f"/api/v1/escalations/{eid}", json={"status": "RESOLVED"}).json()["status"] == "RESOLVED"
    assert client.patch(f"/api/v1/escalations/{eid}", json={"status": "bogus"}).status_code == 400
    assert client.patch("/api/v1/escalations/999999", json={"status": "OPEN"}).status_code == 404
    assert all(x["id"] != eid for x in client.get("/api/v1/escalations?status=OPEN").json())


def test_unrelated_issues_in_one_chat_become_separate_tickets():
    SystemClock.set_simulated_time(WED_10)
    reset_agents()
    sid = "unrel-1"
    a = client.post("/api/v1/chat/message", json={"session_id": sid, "customer_id": 3, "content": "Someone hacked my account"}).json()
    b = client.post("/api/v1/chat/message", json={"session_id": sid, "customer_id": 3, "content": "Also I was charged twice for order ORD-777888, please escalate"}).json()
    assert a["ticket_action"] == "created" and b["ticket_action"] == "created" and a["ticket_number"] != b["ticket_number"]
