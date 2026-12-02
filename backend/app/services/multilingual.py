import difflib
import re
from typing import Dict, Any, List, Optional, Tuple
from app.schemas.multilingual import LanguageDetectionResult

class LanguageDetector:

    LANGUAGE_VOCAB = {
        "es": {
            "hola", "gracias", "por", "favor", "pago", "cuenta", "pedido", "tengo", 
            "ayuda", "problema", "está", "esta", "reembolso", "tarjeta", "factura", 
            "cancelar", "dónde", "donde", "mi", "mis", "con", "para", "quiero"
        },
        "fr": {
            "bonjour", "merci", "compte", "facture", "problème", "probleme", "commande", 
            "remboursement", "aide", "carte", "annuler", "comment", "mon", "ma", 
            "avec", "pour", "je", "voudrais", "livraison"
        },
        "hi": {
            "namaste", "mera", "meri", "mere", "nahi", "hua", "karo", "kripya", "chahiye", 
            "paise", "bhejo", "kaise", "kya", "deliver", "kab", "aayega", "hogaya", "ho", 
            "gaya", "kat", "gaye", "batao", "madad", "kar", "kardo", "dijiye"
        },
        "de": {
            "hallo", "danke", "bitte", "rechnung", "konto", "bestellung", "hilfe", 
            "erstattung", "problem", "karte", "stornieren", "wo", "mein", "meine", "lieferung"
        },
        "en": {
            "hello", "thanks", "thank", "please", "payment", "account", "order", "have", 
            "help", "issue", "problem", "refund", "card", "invoice", "cancel", "where", 
            "delivery", "shipping", "status", "yes", "do", "that", "is", "it", "about", 
            "second", "one", "sure", "actually"
        },
    }

    @classmethod
    def detect_language(cls, text: str) -> LanguageDetectionResult:
        words = re.findall(r"\b[a-zA-Z\u0900-\u097F]{2,}\b", text.lower())
        if not words:
            return LanguageDetectionResult(
                detected_language="en",
                confidence=1.0,
                is_code_switched=False,
                code_switch_dialects=["en"],
                preserved_entities=cls.extract_preserved_entities(text),
            )

        scores = {"en": 0, "es": 0, "fr": 0, "hi": 0, "de": 0}
        flat = {}
        for lang, vocab in cls.LANGUAGE_VOCAB.items():
            for v in vocab:
                flat.setdefault(v, lang)
        for w in words:
            matched = False
            for lang, vocab in cls.LANGUAGE_VOCAB.items():
                if w in vocab:
                    scores[lang] += 1
                    matched = True
            if not matched and len(w) >= 5:
                close = difflib.get_close_matches(w, list(flat), n=1, cutoff=0.84)
                if close:
                    scores[flat[close[0]]] += 0.5

        hi_score = scores["hi"]
        en_score = scores["en"]
        is_code_switched = False
        dialects = []

        if hi_score >= 1 and en_score >= 1:
            is_code_switched = True
            dialects = ["hi", "en"]
            primary_lang = "hi"
            confidence = 0.92
        elif scores["es"] >= 1 and en_score >= 1:
            is_code_switched = True
            dialects = ["es", "en"]
            primary_lang = "es"
            confidence = 0.90
        else:
            sorted_langs = sorted(scores.items(), key=lambda item: item[1], reverse=True)
            top_lang, top_score = sorted_langs[0]
            if top_score > 0:
                primary_lang = top_lang
                confidence = min(0.70 + (top_score / len(words)) * 0.3, 0.98)
            else:
                primary_lang = "en"
                confidence = 0.55
            dialects = [primary_lang]

        entities = cls.extract_preserved_entities(text)

        return LanguageDetectionResult(
            detected_language=primary_lang,
            confidence=round(confidence, 2),
            is_code_switched=is_code_switched,
            code_switch_dialects=dialects,
            preserved_entities=entities,
        )

    @classmethod
    def extract_preserved_entities(cls, text: str) -> Dict[str, Any]:
        order_match = re.search(r"\b(ORD-[A-Za-z0-9_-]{3,16}|#[0-9]{4,8})\b", text, re.IGNORECASE)
        amount_match = re.search(r"(\$|€|£|USD|EUR)\s*([0-9]+(?:\.[0-9]{2})?)", text, re.IGNORECASE)
        date_match = re.search(r"\b(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})\b", text)
        error_match = re.search(r"\b(ERR-[0-9]{3,4}|HTTP_[0-9]{3}|E_[A-Za-z0-9_]+)\b", text)

        product = None
        for prod in ["IntelliCloud", "SmartServer", "QuantumRouter", "CloudBackup", "UltraDisplay"]:
            if prod.lower() in text.lower():
                product = prod
                break

        return {
            "order_id": order_match.group(0).upper() if order_match else None,
            "amount": amount_match.group(0) if amount_match else None,
            "date": date_match.group(0) if date_match else None,
            "error_code": error_match.group(0) if error_match else None,
            "product": product,
        }

    NAME_RE = re.compile(r"(?i:my\s+name\s+is|i\s+am|i'm|this\s+is|soy|me\s+llamo|je\s+suis|je\s+m'appelle|mera\s+naam|ich\s+bin)\s+([A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+){0,2})")

    @classmethod
    def collect_preserved_values(cls, text: str) -> List[str]:
        from app.services.slots import ORDER_RE
        found: List[str] = []
        patterns = [
            ORDER_RE,
            re.compile(r"\b[A-Z]{1,5}-\d{2,6}\b"),
            re.compile(r"\b\d{4}[-/]\d{2}[-/]\d{2}\b|\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b"),
            re.compile(r"(?:\$|€|£|₹|USD|EUR|INR|Rs\.?)\s*\d[\d,]*(?:\.\d+)?"),
            re.compile(r"\bhttp_\d{3}\b|\bE_[A-Za-z0-9_]+\b|\b0x[0-9A-Fa-f]{4,8}\b"),
        ]
        for rx in patterns:
            for m in rx.finditer(text):
                v = m.group(0).strip()
                if v and v not in found:
                    found.append(v)
        for m in cls.NAME_RE.finditer(text):
            if m.group(1) not in found:
                found.append(m.group(1))
        return found


class AmbiguousContextResolver:

    @classmethod
    def resolve_ambiguity(
        cls, 
        current_message: str, 
        conversation_history: List[Dict[str, Any]], 
        current_entities: Dict[str, Any]
    ) -> Tuple[str, Dict[str, Any]]:
        msg_lower = current_message.lower().strip()
        entities = dict(current_entities)

        correction_match = re.search(r"\b(actually|correction|i\s+meant|not)\b.*?(ORD-[A-Za-z0-9_-]{3,16})", current_message, re.IGNORECASE)
        if correction_match:
            new_order = correction_match.group(2).upper()
            entities["order_id"] = new_order
            return "InformationCorrection", entities

        if "second one" in msg_lower or "option 2" in msg_lower:
            return "OptionSelection_Second", entities
        elif "first one" in msg_lower or "option 1" in msg_lower:
            return "OptionSelection_First", entities

        if re.search(r"\b(yes|yeah|sure|please\s+do\s+that|go\s+ahead|proceed|confirm)\b", msg_lower):
            last_assistant_msg = next((m for m in reversed(conversation_history) if m.get("sender_type") == "assistant"), None)
            if last_assistant_msg:
                return "ConfirmedAction", entities

        if not entities.get("order_id"):
            for prev in reversed(conversation_history):
                prev_content = prev.get("content", "")
                m = re.search(r"\b(ORD-[A-Za-z0-9_-]{3,16})\b", prev_content, re.IGNORECASE)
                if m:
                    entities["order_id"] = m.group(1).upper()
                    break

        return "StandardInquiry", entities

class MultilingualResponder:

    GREETINGS = {
        "en": "Hello! I am pleased to assist you.",
        "es": "¡Hola! Con gusto le asisto con su consulta.",
        "fr": "Bonjour ! C'est un plaisir de vous aider aujourd'hui.",
        "hi": "नमस्ते! मैं आपकी सहायता करने के लिए तैयार हूँ।",
        "de": "Hallo! Gerne helfe ich Ihnen bei Ihrem Anliegen.",
    }

    @classmethod
    def generate_multilingual_reply(
        cls, 
        lang: str, 
        resolved_intent: str, 
        entities: Dict[str, Any], 
        is_code_switched: bool = False
    ) -> str:
        greeting = cls.GREETINGS.get(lang, cls.GREETINGS["en"])
        order_str = f" ({entities['order_id']})" if entities.get("order_id") else ""

        if resolved_intent == "InformationCorrection":
            if lang == "es":
                return f"{greeting} He actualizado su número de pedido a {entities.get('order_id')}. ¿En qué más puedo ayudarle?"
            elif lang == "fr":
                return f"{greeting} J'ai mis à jour votre numéro de commande à {entities.get('order_id')}. Comment puis-je vous aider ?"
            elif lang == "hi":
                return f"{greeting} मैंने आपका Order ID अपडेट करके {entities.get('order_id')} कर दिया है। मैं आपकी आगे क्या मदद करूँ?"
            else:
                return f"{greeting} I have updated your order reference to {entities.get('order_id')}. How can I assist you further?"

        if resolved_intent == "OptionSelection_Second":
            if lang == "es":
                return f"{greeting} Con respecto a la segunda opción, incluye soporte prioritario las 24 horas y reemplazo exprés."
            elif lang == "fr":
                return f"{greeting} Concernant la deuxième option, elle comprend une assistance prioritaire 24h/24 et un remplacement express."
            elif lang == "hi":
                return f"{greeting} दूसरे विकल्प के बारे में: इसमें 24/7 प्राथमिकता सहायता और एक्सप्रेस रिप्लेसमेंट शामिल है।"
            else:
                return f"{greeting} Regarding the second option: it includes 24/7 priority assistance and express replacement."

        if resolved_intent == "ConfirmedAction":
            if lang == "es":
                return f"{greeting} Confirmado. He procesado su solicitud para el pedido{order_str}. Recibirá una notificación por correo."
            elif lang == "fr":
                return f"{greeting} C'est confirmé. J'ai traité votre demande pour la commande{order_str}. Vous recevrez un e-mail de confirmation."
            elif lang == "hi":
                return f"{greeting} आपका अनुरोध स्वीकार कर लिया गया है{order_str}। आपको जल्द ही ईमेल पर पुष्टि प्राप्त होगी।"
            else:
                return f"{greeting} Confirmed. I have processed your request{order_str}. You will receive an email confirmation shortly."

        if lang == "es":
            return f"{greeting} He recibido su mensaje sobre el pedido{order_str}. ¿Desea que verifique el estado del envío o un reembolso?"
        elif lang == "fr":
            return f"{greeting} J'ai bien reçu votre message concernant la commande{order_str}. Souhaitez-vous vérifier le statut de livraison ou un remboursement ?"
        elif lang == "hi":
            if is_code_switched:
                return f"{greeting} Maine aapka message dekh liya hai regarding order{order_str}। Main refund ya tracking mein aapki poori madad karunga।"
            else:
                return f"{greeting} मुझे आपका संदेश प्राप्त हुआ है{order_str}। क्या आप डिलीवरी स्टेटस जानना चाहते हैं या रिफंड?"
        else:
            return f"{greeting} I have received your message regarding order{order_str}. Would you like me to check tracking or initiate a return?"
