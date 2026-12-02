import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.core.clock import SystemClock
from app.core.database import SessionLocal
from app.models.session import Session as CustomerSession

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_clock():
    SystemClock.reset()
    yield
    SystemClock.reset()

def test_multilingual_detection_and_code_switching_hinglish():
    res_es = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "¡Hola! Tengo un problema grave con mi pago del pedido ORD-778899 por favor ayuda.",
    })
    assert res_es.status_code == 200
    data_es = res_es.json()
    assert data_es["detected_language"] == "es"
    assert data_es["preserved_entities"]["order_id"] == "ORD-778899"
    assert "ORD-778899" in data_es["bot_response"]

    res_fr = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 2,
        "content": "Bonjour, j'ai un problème avec ma facture et mon compte pour la commande ORD-443322.",
    })
    assert res_fr.status_code == 200
    data_fr = res_fr.json()
    assert data_fr["detected_language"] == "fr"
    assert data_fr["preserved_entities"]["order_id"] == "ORD-443322"
    assert "ORD-443322" in data_fr["bot_response"]

    res_hi = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 3,
        "content": "Mera order ORD-998877 abhi tak deliver nahi hua, please refund karo!",
    })
    assert res_hi.status_code == 200
    data_hi = res_hi.json()
    assert data_hi["detected_language"] == "hi"
    assert data_hi["is_code_switched"] is True
    assert data_hi["preserved_entities"]["order_id"] == "ORD-998877"
    assert "ORD-998877" in data_hi["bot_response"]

def test_language_switching_within_same_conversation():
    res1 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "Hello, I need information about my warranty for ORD-12345.",
    })
    assert res1.status_code == 200
    session_id = res1.json()["session_id"]
    assert res1.json()["detected_language"] == "en"

    res2 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "session_id": session_id,
        "content": "¿Dónde puedo verificar el estado de mi pedido?",
    })
    assert res2.status_code == 200
    assert res2.json()["detected_language"] == "es"
    assert res2.json()["preserved_entities"]["order_id"] == "ORD-12345"

def test_ambiguous_follow_ups_and_corrected_information():
    res1 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "I am inquiring about order ORD-1111.",
    })
    assert res1.status_code == 200
    session_id = res1.json()["session_id"]

    res2 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "session_id": session_id,
        "content": "What about the second one?",
    })
    assert res2.status_code == 200
    assert res2.json()["resolved_intent"] == "OptionSelection_Second"
    assert "second option" in res2.json()["bot_response"].lower()

    res3 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "session_id": session_id,
        "content": "Actually my order is ORD-9999, not ORD-1111.",
    })
    assert res3.status_code == 200
    assert res3.json()["resolved_intent"] == "InformationCorrection"
    assert res3.json()["preserved_entities"]["order_id"] == "ORD-9999"
    assert "ORD-9999" in res3.json()["bot_response"]

    res4 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "session_id": session_id,
        "content": "Yes, please do that.",
    })
    assert res4.status_code == 200
    assert res4.json()["resolved_intent"] == "ConfirmedAction"
    assert "Confirmed" in res4.json()["bot_response"]

def test_ten_message_context_retention_and_session_isolation():
    res_a = None
    session_a = None
    for i in range(10):
        res_a = client.post("/api/v1/multilingual/chat", json={
            "customer_id": 1,
            "session_id": session_a,
            "content": f"Message turn {i+1} regarding ORD-AAA-100",
        })
        assert res_a.status_code == 200
        session_a = res_a.json()["session_id"]

    assert res_a.json()["context_turn_count"] >= 10
    assert res_a.json()["preserved_entities"]["order_id"] == "ORD-AAA-100"

    res_b = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 2,
        "content": "Hello, my distinct issue is with ORD-BBB-200",
    })
    assert res_b.status_code == 200
    assert res_b.json()["session_id"] != session_a
    assert res_b.json()["preserved_entities"]["order_id"] == "ORD-BBB-200"

def test_session_expiration_and_24_hour_restoration():
    t0 = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
    SystemClock.set_simulated_time(t0)

    res1 = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "Hello, my UltraDisplay screen is flickering for order ORD-3344.",
    })
    assert res1.status_code == 200
    session_id_1 = res1.json()["session_id"]
    assert res1.json()["session_status"] == "ACTIVE"

    SystemClock.advance_time(hours=2)

    res_restored = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "I am back now, can we continue?",
    })
    assert res_restored.status_code == 200
    assert res_restored.json()["session_status"] == "RESTORED"
    assert res_restored.json()["session_id"] != session_id_1
    assert res_restored.json()["preserved_entities"]["order_id"] == "ORD-3344"

    SystemClock.advance_time(hours=30)

    res_fresh = client.post("/api/v1/multilingual/chat", json={
        "customer_id": 1,
        "content": "A brand new day, hello!",
    })
    assert res_fresh.status_code == 200
    assert res_fresh.json()["session_status"] == "ACTIVE"
