from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.clock import SystemClock
from app.models.session import Message, Conversation
from app.schemas.multilingual import (
    LanguageDetectionResult, 
    MultilingualChatRequest, 
    MultilingualChatResponse
)
from app.services.session import SessionService
from app.services.multilingual import (
    LanguageDetector, 
    AmbiguousContextResolver, 
    MultilingualResponder
)

router = APIRouter(prefix="/multilingual", tags=["Multilingual Support & Context Resolution"])

@router.post("/detect", response_model=LanguageDetectionResult)
def detect_message_language(text: str):
    return LanguageDetector.detect_language(text)

@router.post("/chat", response_model=MultilingualChatResponse)
def multilingual_chat_turn(req: MultilingualChatRequest, db: Session = Depends(get_db)):
    now = SystemClock.get_now()
    customer_id = req.customer_id

    session_obj, conv_obj, is_restored = SessionService.get_or_create_session(
        db=db,
        customer_id=customer_id,
        session_id=req.session_id,
    )

    context_msgs = SessionService.get_conversation_context(db, conv_obj.id, limit=10)

    det_res = LanguageDetector.detect_language(req.content)
    primary_lang = req.language_override or det_res.detected_language

    resolved_intent, updated_entities = AmbiguousContextResolver.resolve_ambiguity(
        current_message=req.content,
        conversation_history=context_msgs,
        current_entities=det_res.preserved_entities,
    )

    bot_reply = MultilingualResponder.generate_multilingual_reply(
        lang=primary_lang,
        resolved_intent=resolved_intent,
        entities=updated_entities,
        is_code_switched=det_res.is_code_switched,
    )

    cust_msg = Message(
        conversation_id=conv_obj.id,
        sender_type="customer",
        content=req.content,
        original_language=primary_lang,
        detected_language=primary_lang,
        entities=updated_entities,
        created_at=now,
    )
    db.add(cust_msg)

    bot_msg = Message(
        conversation_id=conv_obj.id,
        sender_type="assistant",
        content=bot_reply,
        original_language=primary_lang,
        detected_language=primary_lang,
        created_at=now,
    )
    db.add(bot_msg)
    db.commit()

    return MultilingualChatResponse(
        conversation_id=conv_obj.id,
        session_id=session_obj.id,
        detected_language=primary_lang,
        is_code_switched=det_res.is_code_switched,
        confidence=det_res.confidence,
        bot_response=bot_reply,
        context_turn_count=len(context_msgs) + 1,
        resolved_intent=resolved_intent,
        preserved_entities=updated_entities,
        session_status="RESTORED" if is_restored else ("ACTIVE" if session_obj.is_active else "EXPIRED"),
    )
