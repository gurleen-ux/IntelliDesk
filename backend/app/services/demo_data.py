import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.deps import AuthUser
from app.core.security import get_password_hash
from app.models.agent import Agent
from app.models.customer import Customer
from app.models.document import Document
from app.models.pipeline import MonitoringEvent
from app.models.session import Conversation, Message, Session as ChatSession
from app.models.system import AuditLog
from app.models.ticket import Escalation, SLARecord, Ticket, TicketHistory
from app.models.upload import Upload
from app.models.user import User
from app.schemas.chat import ChatMessageRequest
from app.services import ai_provider, monitoring
from app.services.kb import KnowledgeBaseService

DEMO_DOMAIN = "demo.intellidesk.test"

CUSTOMERS = [
    ("Aarav Mehta", "hi"), ("Sofia Garcia", "es"), ("Camille Laurent", "fr"), ("Liam OBrien", "en"),
    ("Priya Nair", "en"), ("Mateo Fernandez", "es"), ("Hannah Becker", "de"), ("Rohan Verma", "hi"),
    ("Emma Wilson", "en"), ("Chloe Martin", "fr"), ("Noah Johnson", "en"), ("Ananya Rao", "hi"),
]

SCENARIOS: Dict[str, List[Dict[str, Any]]] = {
    "en": [
        {"w": 4, "msgs": ["Thank you so much, the router setup guide was really helpful!"]},
        {"w": 5, "msgs": ["How do I reset my router to factory settings?"]},
        {"w": 4, "msgs": ["What is your refund policy for hardware?", "And how long does the refund take?"]},
        {"w": 5, "msgs": ["My order {o} has not arrived yet, it was due last week.", "Still nothing. I have waited long enough, this is really bad."]},
        {"w": 3, "msgs": ["This is the third time I am contacting you about {o} and NOBODY helps me!!! Ridiculous!"]},
        {"w": 3, "msgs": ["Oh great, another three hours of waiting. Fantastic service, truly wonderful."]},
        {"w": 2, "msgs": ["I noticed that someone logged into my account from another country last night."]},
        {"w": 2, "msgs": ["I was charged twice for order {o}, could you check please?"]},
        {"w": 1, "msgs": ["If this is not fixed this week I will speak to my attorney about the faulty laptop in {o}."]},
        {"w": 2, "msgs": ["URGENT: my payment failed and my subscription expires in one hour, please help now"]},
        {"w": 2, "msgs": ["it still doesn't work"]},
        {"w": 3, "msgs": ["How long is the warranty on the Zorblax router?"]},
        {"w": 2, "msgs": ["How many days does standard shipping take?"]},
    ],
    "es": [
        {"w": 3, "msgs": ["Hola, necesito ayuda con mi pedido {o}, no ha llegado."]},
        {"w": 2, "msgs": ["Esto es inaceptable, estoy muy molesto con el servicio."]},
        {"w": 1, "msgs": ["Mi cuenta fue hackeada y no puedo entrar."]},
        {"w": 1, "msgs": ["Me han hecho un doble cargo en mi tarjeta."]},
        {"w": 2, "msgs": ["Gracias, excelente servicio!"]},
    ],
    "fr": [
        {"w": 3, "msgs": ["Bonjour, j'ai un problème avec ma commande {o}."]},
        {"w": 2, "msgs": ["C'est inacceptable, je suis furieux."]},
        {"w": 2, "msgs": ["Merci beaucoup, très utile!"]},
    ],
    "hi": [
        {"w": 3, "msgs": ["mera order {o} abhi tak nahi aaya, please check karo"]},
        {"w": 2, "msgs": ["bahut bura service hai, bilkul bekaar"]},
        {"w": 2, "msgs": ["shukriya, aapne bahut madad ki"]},
        {"w": 1, "msgs": ["mera account hack ho gaya hai"]},
    ],
    "de": [
        {"w": 2, "msgs": ["Guten Tag, ich brauche Hilfe mit meiner Bestellung {o} bitte"]},
        {"w": 1, "msgs": ["Das ist inakzeptabel, ich bin wütend"]},
    ],
}

KB_DOCS = [
    ("Return and Refund Policy", "# Return Window\nCustomers may return unused hardware within 30 days of delivery for a full refund to the original payment method.\n# Refund Processing\nApproved refunds are processed within 5 business days after the returned item has been inspected."),
    ("Zorblax Router Warranty", "# Warranty Coverage\nThe Zorblax router is covered by a 24 month limited warranty from the date of purchase against manufacturing defects.\n# Reset Procedure\nHold the reset button on the Zorblax router for ten seconds until the status light blinks to restore factory settings."),
    ("Shipping Information", "# Standard Shipping\nStandard shipping takes 5 to 7 working days within the country and a tracking link is emailed once the order leaves the warehouse."),
]


class _DemoProvider(ai_provider.LLMProvider):
    name = "demo"

    def complete(self, system_prompt, messages):
        return "(demo traffic: no AI reply was generated for this message)"


def _pick(rng: random.Random, items: List[Dict[str, Any]]) -> Dict[str, Any]:
    return rng.choices(items, weights=[i["w"] for i in items], k=1)[0]


def _demo_customers(db: Session) -> List[Customer]:
    out = []
    for name, lang in CUSTOMERS:
        email = f"{name.lower().replace(' ', '.')}@{DEMO_DOMAIN}"
        c = db.query(Customer).filter(Customer.email == email).first()
        if not c:
            u = User(email=email, full_name=name, role="customer", is_active=False, hashed_password=get_password_hash(email + "x!"))
            db.add(u)
            db.flush()
            c = Customer(user_id=u.id, name=name, email=email, account_tier=random.choice(["standard", "premium", "enterprise"]))
            db.add(c)
            db.flush()
        c._demo_lang = lang
        out.append(c)
    db.commit()
    return out


def _ensure_kb(db: Session) -> None:
    for title, content in KB_DOCS:
        if not db.query(Document).filter(Document.title == title).first():
            KnowledgeBaseService.ingest_document(db=db, title=title, content=content, category="policy", force_activation=True, actor="demo")


def generate(db: Session, conversations: int = 40, days: int = 7, seed: int = 7) -> Dict[str, Any]:
    from app.api.v1.chat import send_chat_message
    from app.services.escalation import EscalationEngine
    from app.services.ticket import TicketService

    rng = random.Random(seed)
    was_simulated, saved_time = SystemClock.is_simulated(), SystemClock.get_now()
    previous_override = ai_provider._override
    _ensure_kb(db)
    customers = _demo_customers(db)
    admin = AuthUser(id=0, email="demo-generator", role="admin")
    ai_provider.set_llm_provider_override(_DemoProvider())
    monitoring.demo_mode = True
    sent = 0
    try:
        for i in range(conversations):
            cust = rng.choice(customers)
            lang = cust._demo_lang if rng.random() < 0.6 else "en"
            scenario = _pick(rng, SCENARIOS.get(lang) or SCENARIOS["en"])
            order = f"ORD-{rng.randint(100000, 999999)}"
            start = saved_time - timedelta(days=rng.random() * days, hours=rng.random() * 6)
            hour_pool = [9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 21, 23, 2]
            start = start.replace(hour=rng.choices(hour_pool, weights=[8, 9, 9, 7, 6, 9, 8, 7, 4, 2, 2, 1, 1])[0], minute=rng.randint(0, 59))
            sid = f"demo-{seed}-{i}"
            for j, msg in enumerate(scenario["msgs"]):
                SystemClock.set_simulated_time(start + timedelta(minutes=j * rng.randint(2, 6)))
                send_chat_message(ChatMessageRequest(session_id=sid, customer_id=cust.id, content=msg.format(o=order)), db, admin)
                sent += 1
        SystemClock.reset()
        TicketService.check_all_tickets_sla(db)
        EscalationEngine.check_unresolved_negative_conversations(db)
        _resolve_some_old_tickets(db, rng)
    finally:
        monitoring.demo_mode = False
        ai_provider.set_llm_provider_override(previous_override)
        if was_simulated:
            SystemClock.set_simulated_time(saved_time)
        else:
            SystemClock.reset()
    return stats(db)


def _resolve_some_old_tickets(db: Session, rng: random.Random) -> None:
    now = SystemClock.get_now()
    ids = [c.id for c in db.query(Customer).filter(Customer.email.like(f"%@{DEMO_DOMAIN}")).all()]
    for t in db.query(Ticket).filter(Ticket.customer_id.in_(ids), Ticket.status.in_(["OPEN", "IN_PROGRESS"])).all():
        created = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
        if now - created > timedelta(days=1) and rng.random() < 0.55:
            t.status = "RESOLVED"
            db.add(TicketHistory(ticket_id=t.id, actor_role="agent", action="status_changed", notes="Resolved (demo data)", created_at=now))
            if t.assigned_agent_id:
                a = db.query(Agent).filter(Agent.id == t.assigned_agent_id).first()
                if a and a.current_workload > 0:
                    a.current_workload -= 1
    db.commit()


def stats(db: Session) -> Dict[str, int]:
    ids = [c.id for c in db.query(Customer).filter(Customer.email.like(f"%@{DEMO_DOMAIN}")).all()]
    convs = [c.id for c in db.query(Conversation).filter(Conversation.customer_id.in_(ids)).all()] if ids else []
    return {
        "demo_customers": len(ids), "conversations": len(convs),
        "messages": db.query(Message).filter(Message.conversation_id.in_(convs)).count() if convs else 0,
        "tickets": db.query(Ticket).filter(Ticket.customer_id.in_(ids)).count() if ids else 0,
        "escalations": db.query(Escalation).filter(Escalation.conversation_id.in_(convs)).count() if convs else 0,
        "monitoring_events": db.query(MonitoringEvent).filter(MonitoringEvent.is_demo == True).count(),  # noqa: E712
    }


def purge(db: Session) -> Dict[str, int]:
    before = stats(db)
    custs = db.query(Customer).filter(Customer.email.like(f"%@{DEMO_DOMAIN}")).all()
    ids = [c.id for c in custs]
    if ids:
        convs = [c.id for c in db.query(Conversation).filter(Conversation.customer_id.in_(ids)).all()]
        tickets = [t.id for t in db.query(Ticket).filter(Ticket.customer_id.in_(ids)).all()]
        for t in db.query(Ticket).filter(Ticket.id.in_(tickets)).all():
            if t.assigned_agent_id and t.status in ("OPEN", "IN_PROGRESS", "ESCALATED"):
                a = db.query(Agent).filter(Agent.id == t.assigned_agent_id).first()
                if a and a.current_workload > 0:
                    a.current_workload -= 1
        if tickets:
            db.query(TicketHistory).filter(TicketHistory.ticket_id.in_(tickets)).delete(synchronize_session=False)
            db.query(SLARecord).filter(SLARecord.ticket_id.in_(tickets)).delete(synchronize_session=False)
            db.query(Escalation).filter(Escalation.ticket_id.in_(tickets)).delete(synchronize_session=False)
        if convs:
            db.query(Escalation).filter(Escalation.conversation_id.in_(convs)).delete(synchronize_session=False)
            db.query(Upload).filter(Upload.conversation_id.in_(convs)).delete(synchronize_session=False)
            db.query(Message).filter(Message.conversation_id.in_(convs)).delete(synchronize_session=False)
        db.query(Ticket).filter(Ticket.customer_id.in_(ids)).delete(synchronize_session=False)
        db.query(Conversation).filter(Conversation.customer_id.in_(ids)).delete(synchronize_session=False)
        db.query(ChatSession).filter(ChatSession.customer_id.in_(ids)).delete(synchronize_session=False)
        user_ids = [c.user_id for c in custs if c.user_id]
        db.query(Customer).filter(Customer.id.in_(ids)).delete(synchronize_session=False)
        if user_ids:
            db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    db.query(MonitoringEvent).filter(MonitoringEvent.is_demo == True).delete(synchronize_session=False)  # noqa: E712
    db.add(AuditLog(event_type="DEMO_DATA_REMOVED", actor_id="admin", resource_type="demo", details=before, created_at=SystemClock.get_now()))
    db.commit()
    return before
