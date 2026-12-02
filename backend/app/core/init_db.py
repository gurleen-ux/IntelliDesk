from sqlalchemy.orm import Session
from app.core.database import engine, SessionLocal, Base
from app.models import (
    User, Customer, Agent, Holiday, SystemSetting, Document, DocumentVersion, KnowledgeChunk
)
from app.core.security import get_password_hash
from app.core.clock import SystemClock

def init_db(db: Session) -> None:
    from app.core.migrations import ensure_schema
    ensure_schema()

    admin = db.query(User).filter(User.email == "admin@intellidesk.ai").first()
    if not admin:
        admin = User(
            email="admin@intellidesk.ai",
            hashed_password=get_password_hash("Admin@123"),
            full_name="System Administrator",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)

    agent_configs = [
        {
            "email": "agent.sarah@intellidesk.ai",
            "name": "Sarah Connor",
            "skills": ["Billing", "Refunds", "English", "Spanish", "General"],
            "max_capacity": 5,
            "is_on_call": False,
        },
        {
            "email": "agent.raj@intellidesk.ai",
            "name": "Raj Patel",
            "skills": ["Technical", "Hardware", "English", "Hindi", "General"],
            "max_capacity": 5,
            "is_on_call": False,
        },
        {
            "email": "agent.elena@intellidesk.ai",
            "name": "Elena Rostova",
            "skills": ["AccountSecurity", "Legal", "English", "French", "General"],
            "max_capacity": 5,
            "is_on_call": True,
        },
    ]

    for cfg in agent_configs:
        existing_user = db.query(User).filter(User.email == cfg["email"]).first()
        if not existing_user:
            user = User(
                email=cfg["email"],
                hashed_password=get_password_hash("Agent@123"),
                full_name=cfg["name"],
                role="agent",
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)

            agent = Agent(
                user_id=user.id,
                name=cfg["name"],
                email=cfg["email"],
                skills=cfg["skills"],
                max_capacity=cfg["max_capacity"],
                current_workload=0,
                is_available=True,
                is_on_call=cfg["is_on_call"],
            )
            db.add(agent)
            db.commit()

    customer_configs = [
        {"email": "customer.john@example.com", "name": "John Doe", "phone": "+1-555-0199", "tier": "standard"},
        {"email": "customer.maria@example.com", "name": "Maria Santos", "phone": "+1-555-0244", "tier": "premium"},
        {"email": "customer.amit@example.com", "name": "Amit Sharma", "phone": "+91-98765-43210", "tier": "enterprise"},
    ]

    for cust_cfg in customer_configs:
        existing_cust = db.query(Customer).filter(Customer.email == cust_cfg["email"]).first()
        if not existing_cust:
            user = db.query(User).filter(User.email == cust_cfg["email"]).first()
            if not user:
                user = User(
                    email=cust_cfg["email"],
                    hashed_password=get_password_hash("Customer@123"),
                    full_name=cust_cfg["name"],
                    role="customer",
                    is_active=True,
                )
                db.add(user)
                db.commit()
                db.refresh(user)

            cust = Customer(
                user_id=user.id,
                name=cust_cfg["name"],
                email=cust_cfg["email"],
                phone=cust_cfg["phone"],
                account_tier=cust_cfg["tier"],
                status="active",
            )
            db.add(cust)
            db.commit()

    settings_seed = [
        {
            "key": "sla_hours_config",
            "value": {"CRITICAL": 4.0, "HIGH": 8.0, "MEDIUM": 24.0, "LOW": 48.0},
            "description": "Allowed business hours per priority tier",
        },
        {
            "key": "business_hours_config",
            "value": {"start": "09:00", "end": "18:00", "days": [0, 1, 2, 3, 4]},
            "description": "Standard working hours and active weekdays",
        },
        {
            "key": "maintenance_window_config",
            "value": {"start": "02:00", "end": "04:00"},
            "description": "Approved window for document activations",
        },
        {
            "key": "confidence_thresholds",
            "value": {"sentiment": 0.65, "language": 0.70, "ocr": 0.60, "grounding": 0.75},
            "description": "Minimum confidence required for automated decisions",
        },
    ]

    for s in settings_seed:
        existing_s = db.query(SystemSetting).filter(SystemSetting.key == s["key"]).first()
        if not existing_s:
            setting = SystemSetting(
                key=s["key"],
                value=s["value"],
                description=s["description"],
            )
            db.add(setting)
            db.commit()

    holiday_seeds = [
        {"name": "New Year's Day", "date": "2026-01-01", "is_recurring": True},
        {"name": "Labor Day", "date": "2026-05-01", "is_recurring": True},
        {"name": "Christmas Day", "date": "2026-12-25", "is_recurring": True},
    ]

    for h in holiday_seeds:
        existing_h = db.query(Holiday).filter(Holiday.date == h["date"]).first()
        if not existing_h:
            holiday = Holiday(name=h["name"], date=h["date"], is_recurring=h["is_recurring"])
            db.add(holiday)
            db.commit()

    existing_doc = db.query(Document).filter(Document.title == "Refund Policy").first()
    if not existing_doc:
        import hashlib
        from datetime import datetime, timezone
        doc = Document(
            title="Refund Policy",
            slug="refund-policy",
            category="policy",
            access_level="public",
            region="GLOBAL",
            product="All",
            is_quarantined=False,
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        content_v2 = (
            "# Refund Policy v2\n\n"
            "## Hardware Returns & Refunds\n"
            "Customers may request a full refund within 30 days of delivery for hardware products returned in original packaging.\n"
            "Refunds are processed back to the original payment method within 3 to 5 business days.\n\n"
            "## Software Licenses\n"
            "Software and cloud subscriptions are eligible for refund within 14 days of purchase if unactivated."
        )
        h2 = hashlib.sha256(content_v2.encode("utf-8")).hexdigest()
        ver2 = DocumentVersion(
            document_id=doc.id,
            version_number=2,
            file_path="data/docs/refund-policy-v2.md",
            file_hash=h2,
            status="ACTIVE",
            effective_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            activated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        db.add(ver2)
        db.commit()
        db.refresh(ver2)

        doc.active_version_id = ver2.id
        doc.current_hash = h2

        chunk = KnowledgeChunk(
            document_version_id=ver2.id,
            chunk_index=0,
            content=content_v2,
            meta_data={"section": "Hardware Returns & Refunds"},
        )
        db.add(chunk)
        db.commit()

def run_init():
    db = SessionLocal()
    try:
        init_db(db)
    finally:
        db.close()

if __name__ == "__main__":
    run_init()
    print("IntelliDesk database initialized and seeded successfully.")
