import re
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.kb import RAGQueryResponse
from app.schemas.sentiment import EscalationDecision, SentimentResult
from app.services.ai_provider import (
    LAST_ERROR, ProviderUnavailableError, build_system_prompt, get_llm_provider, normalise_messages,
)

UNAVAILABLE_TEXT = (
    "Sorry, our AI assistant is currently unavailable, so I can't generate an answer to your message right now. "
    "Your message has been saved in this conversation. Please try again in a few minutes."
)


CLAIM_RE = re.compile(
    r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:%|percent|days?|hours?|business days?|weeks?|months?|years?|minutes?)\b)", re.IGNORECASE)

SAFE_FALLBACK = ("I can't confirm those details from our verified documentation, so I don't want to give you a figure that may be wrong. "
                 "I can connect you with a support agent who can confirm it.")


def _norm(x: str) -> str:
    return re.sub(r"\s+", " ", x.lower().replace(",", ""))


def find_unsupported_claims(reply: str, allowed_text: str) -> List[str]:
    allowed = _norm(allowed_text)
    bad = []
    for m in CLAIM_RE.finditer(reply):
        claim = _norm(m.group(0))
        number = re.search(r"\d+(?:\.\d+)?", claim).group(0)
        if claim not in allowed and not re.search(rf"(?<![\d.]){re.escape(number)}(?![\d.])", allowed):
            bad.append(m.group(0).strip())
    return bad


class ChatBotService:

    @classmethod
    def generate_response(
        cls,
        customer_message: str,
        sentiment_res: SentimentResult,
        escalation_dec: EscalationDecision,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        rag_response: Optional[RAGQueryResponse] = None,
        detected_language: str = "en",
        language_confidence: Optional[float] = None,
        tracked_slots: Optional[Dict[str, Any]] = None,
        extra_actions: Optional[List[str]] = None,
        preserve: Optional[List[str]] = None,
        clarify_language: bool = False,
        supported_languages: Optional[List[str]] = None,
        session_summary: Optional[str] = None,
    ) -> Tuple[str, List[Dict[str, Any]], str]:
        citations: List[Dict[str, Any]] = []
        if rag_response and not rag_response.is_refusal:
            citations = [c.model_dump() for c in rag_response.citations]

        system_prompt = build_system_prompt(
            sentiment_res, escalation_dec, detected_language, language_confidence, rag_response, tracked_slots,
            extra_actions, preserve, clarify_language, supported_languages, session_summary,
        )
        messages = normalise_messages(conversation_history or [], customer_message)
        evidence_text = rag_response.answer if (rag_response and not rag_response.is_refusal) else ""
        allowed_text = " ".join([evidence_text, customer_message, " ".join(extra_actions or []), session_summary or ""] +
                                [m.get("content", "") for m in (conversation_history or [])
                                 if m.get("sender_type") == "customer"])
        try:
            provider = get_llm_provider()
            reply = provider.complete(system_prompt, messages)
            unsupported = find_unsupported_claims(reply, allowed_text)
            if unsupported:
                retry_prompt = system_prompt + (
                    f"\n\nCORRECTION: your previous draft stated unverified figures {unsupported}. They are not in the evidence. "
                    "Rewrite the answer without any figure, duration, percentage or amount that is not in the evidence.")
                reply = provider.complete(retry_prompt, messages)
                if find_unsupported_claims(reply, allowed_text):
                    return SAFE_FALLBACK, [], "ok"
        except ProviderUnavailableError as e:
            LAST_ERROR["detail"] = str(e)
            if citations:
                excerpt = evidence_text.strip()[:900]
                text = ("The AI model is offline, so I cannot write a full answer. This is what our documentation says on your question:\n\n"
                        f"{excerpt}")
                if escalation_dec.should_escalate:
                    text += f"\n\nNote: this conversation was escalated ({escalation_dec.reason})."
                return text, citations, "degraded"
            text = UNAVAILABLE_TEXT
            if escalation_dec.should_escalate:
                text += f" Note: this conversation was escalated ({escalation_dec.reason})."
            return text, [], "unavailable"

        if citations and not any(c["document_title"].lower() in reply.lower() for c in citations):
            reply += "\n\nSources: " + "; ".join(f"{c['document_title']} v{c['version']} ({c['section']})" for c in citations)
        return reply, citations, "ok"
