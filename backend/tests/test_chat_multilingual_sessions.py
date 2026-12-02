import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.clock import SystemClock
from app.main import app
from app.models.ticket import Escalation
from app.core.database import SessionLocal

client = TestClient(app)
BIZ = datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc)
NIGHT = datetime(2026, 11, 11, 23, 30, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def base(fake_llm):
    SystemClock.set_simulated_time(BIZ)


def chat(content, sid=None, cid=1, **kw):
    r = client.post("/api/v1/chat/message", json={"session_id": sid or f"s-{uuid.uuid4()}", "customer_id": cid, "content": content, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def last_system(fake):
    return fake.calls[-1]["system"]


def test_language_switching_inside_one_conversation(fake_llm):
    sid = f"s-{uuid.uuid4()}"
    a = chat("Hello, I need help with my router please", sid)
    b = chat("Hola, necesito ayuda con mi pedido por favor", sid)
    c = chat("Bonjour, j'ai un problème avec ma commande", sid)
    assert (a["detected_language"], b["detected_language"], c["detected_language"]) == ("en", "es", "fr")
    assert "Spanish" in fake_llm.calls[-2]["system"] and "French" in fake_llm.calls[-1]["system"]


def test_hinglish_transliteration_and_mixed_language_with_preserved_ids(fake_llm):
    r = chat("mera order ORD-445566 abhi tak nahi aaya, please check karo")
    assert r["detected_language"] == "hi"
    assert "ORD-445566" in last_system(fake_llm) and "EXACTLY" in last_system(fake_llm)


def test_spelling_errors_are_tolerated(fake_llm):
    r = chat("Hoal nececito ayuda con mi pedidoo porfavor")
    assert r["detected_language"] == "es"


def test_names_dates_codes_and_amounts_are_marked_for_preservation(fake_llm):
    chat("I am Jean-Luc Picard, order ORD-123456 placed on 2026-03-05 for product QX-9000 costing $49.99")
    sys_prompt = last_system(fake_llm)
    for token in ("ORD-123456", "2026-03-05", "QX-9000"):
        assert token in sys_prompt


def test_unreadable_first_message_asks_for_clarification(fake_llm):
    r = chat("zzxq wvrt kkpl")
    assert r["needs_clarification"] is True and "UNCLEAR" in last_system(fake_llm)


def test_ambiguous_follow_up_inherits_previous_language_instead_of_guessing(fake_llm):
    sid = f"s-{uuid.uuid4()}"
    chat("Hola, necesito ayuda con mi pedido por favor", sid)
    r = chat("zzq ok?", sid)
    assert r["detected_language"] == "es" and r["needs_clarification"] is False


def test_unsupported_language_falls_back_to_primary_language(fake_llm):
    assert client.put("/api/v1/system/config/language_config",
                      json={"additional": ["es", "fr", "hi"]}).status_code == 200
    r = chat("Guten Tag, ich brauche Hilfe mit meiner Bestellung bitte")
    assert r["detected_language"] == "en"
    assert "Supported languages: en, es, fr, hi" in last_system(fake_llm)


def test_three_additional_languages_are_required_by_config():
    assert client.put("/api/v1/system/config/language_config", json={"additional": ["es", "fr"]}).status_code == 400


def test_multiple_requests_in_one_message_reach_the_model_intact(fake_llm):
    msg = "What is your refund policy? Also, where can I download the invoice? And how do I reset my password?"
    chat(msg)
    assert fake_llm.calls[-1]["messages"][-1]["content"].endswith(msg)
    assert "answer each one" in last_system(fake_llm)


def test_session_continues_within_30_minutes(fake_llm):
    a = chat("My router keeps rebooting")
    SystemClock.advance_time(minutes=29)
    b = chat("It happened again", a["session_id"])
    assert b["session_id"] == a["session_id"] and b["conversation_id"] == a["conversation_id"] and b["is_restored"] is False


def test_session_expires_after_30_minutes_and_summary_is_restored_within_24h(fake_llm):
    a = chat("My router keeps rebooting every hour")
    SystemClock.advance_time(minutes=31)
    b = chat("Any update?", a["session_id"])
    assert b["session_id"] != a["session_id"] and b["is_restored"] is True
    hist = client.get(f"/api/v1/chat/history?conversation_id={b['conversation_id']}").json()["messages"]
    assert any("Restored previous conversation context" in m["content"] and "router keeps rebooting" in m["content"] for m in hist)
    assert "RETURNING CUSTOMER" in last_system(fake_llm) and "router keeps rebooting" in last_system(fake_llm)


def test_new_conversation_after_24_hours_has_no_restored_summary(fake_llm):
    a = chat("My router keeps rebooting every hour")
    SystemClock.advance_time(hours=25)
    b = chat("Hello again", a["session_id"])
    assert b["is_restored"] is False and b["conversation_id"] != a["conversation_id"]
    assert "router keeps rebooting" not in " ".join(m["content"] for m in fake_llm.calls[-1]["messages"])


def test_session_timers_are_configurable():
    client.put("/api/v1/system/config/session_config", json={"inactivity_minutes": 5, "restore_window_hours": 1})
    a = chat("First message about billing")
    SystemClock.advance_time(minutes=6)
    assert chat("Second", a["session_id"])["is_restored"] is True
    c = chat("Third", chat("Another one", cid=2)["session_id"], cid=2)
    SystemClock.advance_time(hours=2)
    assert chat("Fourth", c["session_id"], cid=2)["is_restored"] is False


def test_at_least_ten_messages_of_context_are_kept(fake_llm):
    sid = f"s-{uuid.uuid4()}"
    for i in range(12):
        chat(f"Message number {i} about my router", sid)
    sent = " ".join(m["content"] for m in fake_llm.calls[-1]["messages"])
    for i in range(2, 11):
        assert f"Message number {i} " in sent


def test_concurrent_customers_never_see_each_others_messages(fake_llm):
    s1, s2 = f"s-{uuid.uuid4()}", f"s-{uuid.uuid4()}"
    chat("My secret order is ORD-111111", s1, cid=1)
    chat("My secret order is ORD-222222", s2, cid=2)
    chat("What was my order again?", s1, cid=1)
    sent1 = fake_llm.calls[-1]["system"] + " ".join(m["content"] for m in fake_llm.calls[-1]["messages"])
    assert "ORD-111111" in sent1 and "ORD-222222" not in sent1
    chat("What was my order again?", s2, cid=2)
    sent2 = fake_llm.calls[-1]["system"] + " ".join(m["content"] for m in fake_llm.calls[-1]["messages"])
    assert "ORD-222222" in sent2 and "ORD-111111" not in sent2


def test_sarcasm_is_detected(fake_llm):
    r = chat("Oh great, another three hours of waiting. Fantastic service, truly wonderful.")
    assert r["emotion"] == "Sarcastic" and r["sentiment"] == "Negative"


def test_frustration_is_detected_and_tone_is_adapted_without_changing_policy(fake_llm):
    r = chat("This is the third time I am asking and NOBODY helps me!!! This is ridiculous!")
    assert r["emotion"] in ("Frustrated", "Angry") and r["sentiment"] == "Negative"
    assert "empathetic" in last_system(fake_llm).lower() or "Calm, sincere" in last_system(fake_llm)
    assert "Tone changes how you speak, never the business policy" in last_system(fake_llm)


@pytest.mark.parametrize("msg,risk", [
    ("I noticed that someone logged into my account from another country last night.", "AccountCompromise"),
    ("Hello, my account was hacked and my password was changed.", "AccountCompromise"),
    ("I was charged twice for order ORD-111222, could you take a look please?", "DuplicatePayment"),
    ("If this is not resolved I will speak to my attorney.", "LegalThreat"),
    ("Mi cuenta fue hackeada y no puedo entrar.", "AccountCompromise"),
    ("Me han hecho un doble cargo en mi tarjeta.", "DuplicatePayment"),
])
def test_calm_high_risk_messages_escalate_regardless_of_sentiment(msg, risk, fake_llm):
    r = chat(msg)
    assert r["high_risk_issue"] == risk and r["is_escalated"] is True


def test_positive_message_is_not_escalated(fake_llm):
    r = chat("Thank you so much, that was really helpful and quick!")
    assert r["sentiment"] == "Positive" and r["is_escalated"] is False


@pytest.mark.parametrize("msg", ["Esto es inaceptable, estoy muy molesto con el servicio", "bahut bura service hai, bilkul bekaar"])
def test_multilingual_negative_sentiment(msg, fake_llm):
    assert chat(msg)["sentiment"] == "Negative"


def test_repeated_negative_messages_escalate(fake_llm):
    sid = f"s-{uuid.uuid4()}"
    first = chat("I am quite disappointed with this product, it is really bad", sid, cid=4)
    second = chat("Still terrible, this is the worst product I have ever bought", sid, cid=4)
    assert second["is_escalated"] is True
    db = SessionLocal()
    try:
        e = db.query(Escalation).filter(Escalation.conversation_id == second["conversation_id"]).first()
        assert e and e.triggered_condition and e.escalation_reason and e.conversation_summary and e.destination and e.status == "OPEN"
    finally:
        db.close()


def test_after_hours_urgent_goes_to_on_call_but_normal_is_scheduled_for_next_working_day(fake_llm):
    SystemClock.set_simulated_time(NIGHT)
    urgent = chat("URGENT: someone is draining my account right now, unauthorized transactions!", cid=2)
    assert urgent["is_escalated"] and urgent["queue_type"] == "on_call_queue"
    normal = chat("I would like to change my delivery address when possible, thanks", cid=3)
    assert normal["is_escalated"] is False and normal["queue_type"] == "scheduled_next_day"
    assert "next working day" in last_system(fake_llm)
