import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple, Dict, Any, List
from sqlalchemy.orm import Session
from app.core.clock import SystemClock
from app.core import runtime_config
from app.services.ticket import PIIMasker


def _scfg():
    return runtime_config.get("session_config")
from app.models.session import Session as CustomerSession, Conversation, Message
from app.models.customer import Customer

class SessionService:

    @classmethod
    def get_or_create_session(
        cls, 
        db: Session, 
        customer_id: int, 
        session_id: Optional[str] = None
    ) -> Tuple[CustomerSession, Conversation, bool]:
        now = SystemClock.get_now()
        customer = db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            customer = db.query(Customer).first()
            customer_id = customer.id if customer else 1

        existing_session = None
        if session_id:
            existing_session = db.query(CustomerSession).filter(CustomerSession.id == session_id, CustomerSession.customer_id == customer_id).first()

        if not existing_session:
            existing_session = (
                db.query(CustomerSession)
                .filter(CustomerSession.customer_id == customer_id)
                .order_by(CustomerSession.last_activity_at.desc())
                .first()
            )

        if existing_session:
            last_activity = existing_session.last_activity_at
            if last_activity.tzinfo is None:
                last_activity = last_activity.replace(tzinfo=timezone.utc)
            
            idle_duration = now - last_activity

            if idle_duration < timedelta(minutes=_scfg()["inactivity_minutes"]):
                existing_session.last_activity_at = now
                conv = (
                    db.query(Conversation)
                    .filter(Conversation.session_id == existing_session.id)
                    .order_by(Conversation.created_at.desc())
                    .first()
                )
                if not conv:
                    conv = Conversation(session_id=existing_session.id, customer_id=customer_id, created_at=now)
                    db.add(conv)
                db.commit()
                return existing_session, conv, False

            elif idle_duration <= timedelta(hours=_scfg()["restore_window_hours"]):
                existing_session.is_active = False
                existing_session.expired_at = last_activity + timedelta(minutes=_scfg()["inactivity_minutes"])
                
                prev_conv = (
                    db.query(Conversation)
                    .filter(Conversation.session_id == existing_session.id)
                    .order_by(Conversation.created_at.desc())
                    .first()
                )
                summary_text = "Customer resumed conversation. Previous issues referenced in restored context."
                if prev_conv and prev_conv.messages:
                    last_msgs = [m.content for m in prev_conv.messages[-4:]]
                    summary_text = PIIMasker.mask_all(f"Restored previous conversation context: {' | '.join(last_msgs)}")

                new_session = CustomerSession(
                    id=str(uuid.uuid4()),
                    customer_id=customer_id,
                    is_active=True,
                    last_activity_at=now,
                    restored_at=now,
                    summary=summary_text,
                    created_at=now,
                )
                db.add(new_session)
                db.flush()

                new_conv = Conversation(
                    session_id=new_session.id,
                    customer_id=customer_id,
                    status="active",
                    created_at=now,
                )
                db.add(new_conv)
                db.flush()
                
                system_msg = Message(
                    conversation_id=new_conv.id,
                    sender_type="system",
                    content=f"Welcome back! {summary_text}",
                    created_at=now,
                )
                db.add(system_msg)
                db.commit()
                db.refresh(new_session)
                db.refresh(new_conv)
                return new_session, new_conv, True

            else:
                existing_session.is_active = False

        new_session = CustomerSession(
            id=str(uuid.uuid4()),
            customer_id=customer_id,
            is_active=True,
            last_activity_at=now,
            created_at=now,
        )
        db.add(new_session)
        db.flush()

        new_conv = Conversation(
            session_id=new_session.id,
            customer_id=customer_id,
            status="active",
            created_at=now,
        )
        db.add(new_conv)
        db.commit()
        db.refresh(new_session)
        db.refresh(new_conv)
        return new_session, new_conv, False

    @classmethod
    def get_conversation_context(cls, db: Session, conversation_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": m.id,
                "sender_type": m.sender_type,
                "content": m.content,
                "sentiment": m.sentiment,
                "emotion": m.emotion,
                "detected_language": m.detected_language,
                "tone": m.tone,
                "entities": m.entities,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in reversed(messages)
        ]
