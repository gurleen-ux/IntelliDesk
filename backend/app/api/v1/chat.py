from typing import List, Optional, Dict, Any
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core import runtime_config
from app.core.deps import AuthUser, get_current_user, require_roles, ROLE_ACCESS
from app.models.ticket import Escalation
from app.services.chat_tickets import handle_ticketing, ticket_fact
from app.services.attachments import attachment_context
from app.services import monitoring
from app.core.clock import SystemClock
from app.models.session import Conversation, Message
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse, ConversationHistoryResponse
from app.services.session import SessionService
from app.services.sentiment import SentimentAnalyzer
from app.services.escalation import EscalationEngine
from app.services.chat_bot import ChatBotService
from app.services.rag import RAGAssistantService
from app.services.multilingual import LanguageDetector
from app.services.slots import extract_slots, find_order_id_in_history

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat & Sentiment"])

@router.post("/message", response_model=ChatMessageResponse)
def send_chat_message(req: ChatMessageRequest, db: Session = Depends(get_db), user: AuthUser = Depends(get_current_user)):
    import time as _t
    t_start = _t.perf_counter()
    now = SystemClock.get_now()

    if user.role == "customer":
        if req.customer_id not in (None, user.customer_id):
            raise HTTPException(status_code=403, detail="You can only chat as yourself")
        customer_id = user.customer_id
    else:
        customer_id = req.customer_id or 1

    session_obj, conv_obj, is_restored = SessionService.get_or_create_session(
        db=db, customer_id=customer_id, session_id=req.session_id,
    )

    window = max(10, int(runtime_config.get("session_config")["context_messages"]))
    context_msgs = SessionService.get_conversation_context(db, conv_obj.id, limit=window)

    extracted_slots = extract_slots(req.content)
    tracked_slots: Dict[str, Any] = {}
    if extracted_slots.get("order_id"):
        tracked_slots["order_id"] = extracted_slots["order_id"]
    else:
        prev_order = find_order_id_in_history(context_msgs)
        if prev_order:
            tracked_slots["order_id"] = prev_order

    session_summary = session_obj.summary if is_restored else None
    if not tracked_slots.get("order_id") and session_summary:
        carried = extract_slots(session_summary).get("order_id")
        if carried:
            tracked_slots["order_id"] = carried

    lang_cfg = runtime_config.get("language_config")
    supported = [lang_cfg["primary"]] + list(lang_cfg["additional"])
    lang_res = LanguageDetector.detect_language(req.content)
    detected_language = req.language or lang_res.detected_language
    language_confidence = None if req.language else lang_res.confidence
    clarify_language = False
    if language_confidence is not None and language_confidence < lang_cfg["low_confidence_threshold"]:
        prev_langs = [m.get("detected_language") for m in context_msgs if m.get("sender_type") == "customer" and m.get("detected_language")]
        if prev_langs:
            detected_language = prev_langs[-1]
        else:
            clarify_language = len(req.content.split()) >= 1
    elif (not req.language and len(req.content.split()) <= 3 and lang_res.detected_language == "en" and not lang_res.is_code_switched):
        prev_langs = [m.get("detected_language") for m in context_msgs if m.get("sender_type") == "customer" and m.get("detected_language")]
        if prev_langs and prev_langs[-1] != "en":
            detected_language = prev_langs[-1]
    if detected_language not in supported:
        clarify_language = clarify_language or False
        detected_language = lang_cfg["primary"]
    flat_preserved = LanguageDetector.collect_preserved_values(req.content)

    sentiment_res = SentimentAnalyzer.analyze_message(current_message=req.content, conversation_history=context_msgs)

    escalation_dec = EscalationEngine.evaluate_message_escalation(sentiment_res=sentiment_res, conversation_summary=req.content)

    escalation_record = None
    if escalation_dec.should_escalate:
        already = (db.query(Escalation).filter(Escalation.conversation_id == conv_obj.id,
                                               Escalation.triggered_condition == (escalation_dec.triggered_condition or "UNKNOWN")).first())
        if already is None:
            escalation_record = EscalationEngine.record_escalation(
                db=db, conversation=conv_obj, reason=escalation_dec.reason or "High risk condition",
                condition=escalation_dec.triggered_condition or "UNKNOWN", priority=escalation_dec.priority,
                summary=escalation_dec.summary or req.content)
        else:
            escalation_record = already
        conv_obj.escalation_status = "Escalated"
        conv_obj.status = "escalated"

    attachment_facts, evidence = attachment_context(db, conv_obj.id, tracked_slots.get("order_id"))

    ticket_result = handle_ticketing(db, conv_obj, customer_id, req.content, sentiment_res, escalation_dec,
                                     escalation_record, tracked_slots, context_msgs, evidence)
    extra_actions = [f for f in [ticket_fact(ticket_result)] + attachment_facts if f]

    rag_resp = None
    t_rag = _t.perf_counter()
    retrieval_query = req.content
    if len(req.content.split()) < 6:
        prev_customer = [m["content"] for m in context_msgs if m.get("sender_type") == "customer"]
        if prev_customer:
            retrieval_query = f"{prev_customer[-1]} {req.content}"
    try:
        rag_resp = RAGAssistantService.query_knowledge_base(
            db=db, question=retrieval_query, customer_region=req.region or "GLOBAL",
            user_access_level="customer",
            product=RAGAssistantService.infer_product(db, retrieval_query),
        )
    except Exception:
        logger.exception("RAG retrieval failed; continuing without evidence")

    rag_ms = (_t.perf_counter() - t_rag) * 1000

    bot_reply_text, citations, ai_status = ChatBotService.generate_response(
        customer_message=req.content, sentiment_res=sentiment_res, escalation_dec=escalation_dec,
        conversation_history=context_msgs, rag_response=rag_resp, detected_language=detected_language,
        language_confidence=language_confidence, tracked_slots=tracked_slots, extra_actions=extra_actions,
        preserve=flat_preserved, clarify_language=clarify_language, supported_languages=supported,
        session_summary=session_summary,
    )

    llm_ms = (_t.perf_counter() - t_rag) * 1000 - rag_ms

    msg_entities = {"intent": sentiment_res.intent, "high_risk": sentiment_res.high_risk_issue}
    if extracted_slots.get("order_id"):
        msg_entities["order_id"] = extracted_slots["order_id"]
    db.add(Message(
        conversation_id=conv_obj.id, sender_type="customer", content=req.content,
        original_language=detected_language, detected_language=detected_language,
        sentiment=sentiment_res.sentiment, emotion=sentiment_res.emotion, confidence=sentiment_res.confidence,
        tone=sentiment_res.recommended_tone, entities=msg_entities, created_at=now))
    bot_msg = Message(
        conversation_id=conv_obj.id, sender_type="assistant", content=bot_reply_text,
        detected_language=detected_language, tone=sentiment_res.recommended_tone,
        confidence=1.0 if ai_status == "ok" else 0.0, entities={"ai_status": ai_status},
        citations=citations, created_at=now)
    db.add(bot_msg)

    conv_obj.current_sentiment = sentiment_res.sentiment
    conv_obj.current_emotion = sentiment_res.emotion
    conv_obj.risk_level = "HighRisk" if sentiment_res.high_risk_issue else "Normal"
    db.commit()
    db.refresh(bot_msg)

    total_ms = (_t.perf_counter() - t_start) * 1000
    if total_ms > 5000:
        logger.warning("slow chat turn: total %.1fs (retrieval %.1fs, model %.1fs)", total_ms / 1000, rag_ms / 1000, llm_ms / 1000)
    monitoring.record(db, "chat_latency_ms", total_ms)
    monitoring.record(db, "rag_latency_ms", rag_ms)
    monitoring.record(db, "llm_latency_ms", llm_ms)
    monitoring.record(db, "sentiment_confidence", sentiment_res.confidence)
    if rag_resp is not None:
        monitoring.record(db, "grounding", rag_resp.grounding_score, "refusal" if rag_resp.is_refusal else "grounded")
    if ai_status != "ok":
        monitoring.record(db, "ai_failure", 1, "provider_unavailable" if ai_status == "unavailable" else "documentation_only")
    from app.services import ai_provider as _ap
    ai_error = _ap.LAST_ERROR["detail"] if ai_status != "ok" and user.role in ("admin", "agent") else None
    if escalation_dec.should_escalate:
        monitoring.record(db, "escalation", 1, escalation_dec.triggered_condition)
    t = ticket_result.get("ticket")
    return ChatMessageResponse(
        message_id=bot_msg.id, conversation_id=conv_obj.id, session_id=session_obj.id, sender_type="assistant",
        content=bot_reply_text, sentiment=sentiment_res.sentiment, emotion=sentiment_res.emotion,
        confidence=sentiment_res.confidence, tone=sentiment_res.recommended_tone,
        high_risk_issue=sentiment_res.high_risk_issue, is_escalated=escalation_dec.should_escalate,
        escalation_reason=escalation_dec.reason, queue_type=escalation_dec.queue_type, citations=citations,
        ai_status=ai_status, ai_error=ai_error, detected_language=detected_language, language_confidence=language_confidence,
        needs_clarification=clarify_language, is_restored=is_restored,
        ticket_number=t.ticket_number if t else None, ticket_action=ticket_result["action"],
        missing_ticket_info=ticket_result.get("missing"), created_at=bot_msg.created_at.isoformat(),
    )

@router.get("/history", response_model=ConversationHistoryResponse)
def get_chat_history(conversation_id: int, db: Session = Depends(get_db), user: AuthUser = Depends(get_current_user)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if user.role == "customer" and conv.customer_id != user.customer_id:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages_data = [
        {
            "id": m.id,
            "sender_type": m.sender_type,
            "content": m.content,
            "sentiment": m.sentiment,
            "emotion": m.emotion,
            "confidence": m.confidence,
            "tone": m.tone,
            "entities": m.entities,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in conv.messages
    ]

    return ConversationHistoryResponse(
        conversation_id=conv.id,
        session_id=conv.session_id,
        status=conv.status,
        current_sentiment=conv.current_sentiment or "Neutral",
        current_emotion=conv.current_emotion or "Neutral",
        risk_level=conv.risk_level or "Normal",
        escalation_status=conv.escalation_status or "None",
        messages=messages_data,
    )

@router.post("/check-unresolved", include_in_schema=False)
@router.post("/check-escalations")
def trigger_unresolved_escalation_check(db: Session = Depends(get_db), user: AuthUser = Depends(require_roles("agent", "admin"))):
    count = EscalationEngine.check_unresolved_negative_conversations(db)
    return {
        "status": "success",
        "escalated_conversations": count,
        "escalations_triggered": count,
        "current_time": SystemClock.get_now().isoformat(),
    }


@router.get("/ai-status")
def ai_status(test: bool = False, user: AuthUser = Depends(require_roles("admin"))):
    from app.services import ai_provider as ap
    info = {"configured": False, "provider": None, "model": None, "last_error": ap.LAST_ERROR["detail"]}
    try:
        prov = ap.get_llm_provider()
        info.update(configured=True, provider=prov.name, model=getattr(prov, "model", None))
    except ap.ProviderUnavailableError as e:
        info["last_error"] = str(e)
        return info
    if test:
        try:
            prov.complete("Reply with the single word OK.", [{"role": "user", "content": "ping"}])
            info.update(test="ok", last_error=None)
        except ap.ProviderUnavailableError as e:
            info.update(test="failed", last_error=str(e))
    return info


@router.get("/ai-health")
def ai_health():
    from app.services import ai_provider as ap
    try:
        ap.get_llm_provider()
        return {"configured": True}
    except ap.ProviderUnavailableError:
        return {"configured": False}
