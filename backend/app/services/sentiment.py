from app.core import runtime_config
import re
from typing import List, Dict, Any, Optional, Tuple
from app.schemas.sentiment import SentimentResult

class SentimentAnalyzer:

    HIGH_RISK_PATTERNS = {
        "AccountCompromise": [
            r"\b(unauthorized|unauthorised)\b.*\b(access|login|transaction|charge)\b",
            r"\b(account|password|credentials|profile)\b.*\b(hacked|compromised|stolen|breached)\b",
            r"\bsomeone\s+(logged|accessed|took\s+over)\s+my\s+account\b",
            r"\bsomeone\b.{0,30}\b(logged|signed|accessed|entered|got)\b.{0,20}\b(my|the)\s+account\b",
            r"\b(logged|signed)\s+in\s+(from|to|on)\b.{0,40}\b(another|different|unknown|foreign|strange)\s+(country|location|device|city|ip)\b",
            r"\bunauthorized\s+password\s+reset\b",
            r"\b(hacked|compromised|hijacked|breached|stolen)\b.{0,40}\b(account|password|profile|credentials|login)\b",
            r"\b(took|taken|taking)\s+over\s+my\s+account\b",
            r"\bsomeone\s+(is\s+)?(using|in|inside)\s+my\s+account\b",
            r"\b(suspicious|unknown|strange|unrecognized|unrecognised)\s+(login|log-in|sign-in|device|activity)\b",
            r"\b(i\s+did\s*n[o']?t|i\s+never)\s+(make|authorize|authorise|do)\s+(this|that|these)\s+(transaction|payment|purchase|login|change)",
            r"\b(hackeada|hackeado|hackearon|robada|vulnerada|piratée|piraté|volé)\b",
            r"\b(account|khata)\s+(hack|hacked)\s+ho\b|\bmera\s+account\s+hack\b",
        ],
        "DuplicatePayment": [
            r"\b(charged|billed|deducted)\s+(twice|two\s+times|double|again)\b",
            r"\bduplicate\s+(charge|payment|transaction|deduction|billing)\b",
            r"\b(double\s+charged|charged\s+me\s+twice)\b",
            r"\b(doble\s+cargo|cobrado\s+dos\s+veces|cargo\s+duplicado|débité\s+deux\s+fois|double\s+prélèvement)\b",
            r"\bpaisa\s+do\s+baar\s+(kat|cut|deduct)",
            r"\btwo\s+charges\s+for\s+the\s+same\b",
        ],
        "LegalThreat": [
            r"\b(legal\s+action|lawsuit|lawyer|attorney|sue\s+you|court\s+notice)\b",
            r"\btake\s+you\s+to\s+court\b",
            r"\bcontacting\s+my\s+attorney\b",
            r"\bconsumer\s+(protection|court|complaints\s+board)\b",
            r"\blegal\s+counsel\b",
            r"\b(abogado|demanda\s+judicial|avocat|vakil|court\s+mein)\b",
        ],
        "SeriousSecurityIssue": [
            r"\b(data\s+leak|data\s+breach|security\s+vulnerability|sql\s+injection|cve|zero-day|exploit)\b",
            r"\b(exposed|leaked)\s+(database|credentials|passwords|credit\s+cards)\b",
            r"\bransomware\b",
        ],
    }

    INTENT_PATTERNS = {
        "Billing": [r"\b(refund|invoice|receipt|charge|payment|billing|credit\s+card|subscription|price)\b"],
        "Technical": [r"\b(bug|error|crash|broken|not\s+working|fail|exception|glitch|timeout|down)\b"],
        "AccountSecurity": [r"\b(password|login|2fa|otp|authenticate|profile|credential|verify|pin)\b"],
        "Legal": [r"\b(legal|lawyer|sue|terms\s+of\s+service|compliance|gdpr|breach|court)\b"],
        "Shipping": [r"\b(delivery|shipping|package|courier|tracking|order\s+status|delayed|dispatch)\b"],
    }

    SARCASM_POSITIVE_ANCHORS = [
        r"\b(oh\s+)?(wonderful|great|brilliant|fantastic|superb|loved\s+it|thanks\s+a\s+lot|stellar|genius|amazing|awesome)\b",
        r"\bgreat\s+job\b",
    ]
    SARCASM_NEGATIVE_CONTRASTS = [
        r"\bcharged\s+(me\s+)?(twice|two\s+times|double|again)\b",
        r"\b(double\s+charge|duplicate\s+charge|never\s+arrived|nothing\s+works|crashed|locked\s+out|locked\s+my\s+account|broke|broken|useless|horrible|terrible|wait\s+forever|wasted)\b",
    ]

    SARCASM_SITUATION_CUES = [
        r"\b(another|again|still|yet\s+again|once\s+more|as\s+usual|as\s+always)\b.{0,30}\b(hours?|days?|weeks?|delay|delayed|wait|waiting|problem|issue|error|crash|outage|late)\b",
        r"\b(hours?|days?|weeks?)\s+of\s+(waiting|nothing|delays?|silence)\b",
        r"\bthanks\s+for\s+nothing\b", r"\byeah,?\s+right\b", r"\bjust\s+what\s+i\s+needed\b", r"\bnice\s+job\s+breaking\b",
        r"\b(great|fantastic|wonderful|amazing)\s+service\b.{0,30}\b(not|never|nothing|again|waiting)\b", "\U0001F644", "\U0001F44F",
        r"\b(oh\s+)?(great|wow|perfect),?\s+(another|more|just)\b",
    ]

    NEGATIVE_PATTERNS = [
        r"\b(disappointed|disappointing|unhappy|dissatisfied|upset|poor\s+(service|quality)|not\s+happy|bad|worse|useless|annoyed|annoying|complaint|complain|regret)\b",
        r"\b(molesto|molesta|decepcionado|decepcionada|malo|mala|mal\s+servicio|insatisfecho|enojado|enojada)\b",
        r"\b(déçu|déçue|mauvais|mauvaise|pas\s+content|mécontent|insatisfait)\b",
        r"\b(bura|buri|kharab|kharaab|naraaz|naraz|gussa|pareshan|pareshaan|dukhi)\b",
        r"\b(enttäuscht|schlecht|unzufrieden|verärgert)\b",
    ]

    FRUSTRATION_PATTERNS = [
        r"\b(inaceptable|vergüenza|furioso|furiosa|pésimo|pésima|indignante|harto|harta|estafa|inadmisible)\b",
        r"\b(inacceptable|scandaleux|furieux|furieuse|nul|honteux|arnaque|marre|catastrophique)\b",
        r"\b(bakwas|bakvaas|ghatiya|bekaar|bekar|faltu|bekaaar|bilkul\s+bekaar)\b",
        r"\b(inakzeptabel|wütend|katastrophe|unverschämt)\b",
        r"\b(unacceptable|ridiculous|terrible|awful|worst|horrible|furious|disgusted|tired\s+of|fed\s+up|garbage|joke|scam)\b",
        r"\b(frustrated|frustrating|frustration|nobody\s+is\s+helping|no\s+one\s+is\s+helping)\b",
        r"\b(stop\s+wasting\s+my\s+time|give\s+me\s+my\s+money\s+back|how\s+hard\s+is\s+it)\b",
        r"\b(hate|pissed\s+off|appalling)\b",
        r"!{2,}",
    ]

    URGENCY_PATTERNS = [
        r"\b(urgent|urgently|immediately|asap|critical|emergency|right\s+now|at\s+once|time\s+sensitive)\b",
        r"\b(business\s+is\s+down|production\s+down|system\s+down|stranded)\b",
    ]

    POSITIVE_PATTERNS = [
        r"\b(thank\s+you|thanks|great|awesome|helpful|excellent|happy|pleased|appreciate|good\s+job|solved|wonderful|gracias|merci|shukriya|dhanyavaad|dhanyavad|danke|excelente|perfecto|genial|parfait)\b"
    ]

    @classmethod
    def detect_high_risk(cls, text: str) -> Optional[str]:
        text_lower = text.lower()
        for risk_name, patterns in cls.HIGH_RISK_PATTERNS.items():
            for pat in patterns:
                if re.search(pat, text_lower):
                    return risk_name
        return None

    @classmethod
    def detect_intent(cls, text: str) -> str:
        text_lower = text.lower()
        for intent_name, patterns in cls.INTENT_PATTERNS.items():
            for pat in patterns:
                if re.search(pat, text_lower):
                    return intent_name
        return "General"

    @classmethod
    def detect_sarcasm(cls, text: str, high_risk_issue: Optional[str] = None) -> Tuple[bool, float]:
        text_lower = text.lower()
        has_positive_anchor = any(re.search(pat, text_lower) for pat in cls.SARCASM_POSITIVE_ANCHORS)
        has_negative_contrast = any(re.search(pat, text_lower) for pat in cls.SARCASM_NEGATIVE_CONTRASTS)

        has_situation = any(re.search(pat, text_lower) for pat in cls.SARCASM_SITUATION_CUES)

        if has_positive_anchor and (has_negative_contrast or has_situation or high_risk_issue is not None):
            return True, 0.94
        if has_situation and re.search(r"\b(thanks|thank\s+you|nice|perfect)\b", text_lower):
            return True, 0.85

        if re.search(r"\b(wow|thanks|congratulations)\b.*(broken|failed|locked|error|loss|stolen)", text_lower):
            return True, 0.88

        return False, 0.0

    @classmethod
    def analyze_message(
        cls, 
        current_message: str, 
        conversation_history: Optional[List[Dict[str, Any]]] = None
    ) -> SentimentResult:
        text = current_message.strip()
        text_lower = text.lower()
        history = conversation_history or []

        high_risk_issue = cls.detect_high_risk(text)

        intent = cls.detect_intent(text)
        if high_risk_issue in ["AccountCompromise", "SeriousSecurityIssue"]:
            intent = "AccountSecurity"
        elif high_risk_issue == "DuplicatePayment":
            intent = "Billing"
        elif high_risk_issue == "LegalThreat":
            intent = "Legal"

        is_sarcastic, sarcasm_conf = cls.detect_sarcasm(text, high_risk_issue=high_risk_issue)

        is_urgent = any(re.search(p, text_lower) for p in cls.URGENCY_PATTERNS)
        if high_risk_issue:
            is_urgent = True

        is_frustrated = any(re.search(p, text_lower) for p in cls.FRUSTRATION_PATTERNS)
        is_negative = any(re.search(p, text_lower) for p in cls.NEGATIVE_PATTERNS)

        negative_count = 0
        needed = int(runtime_config.get("escalation_config")["repeated_negative_count"]) - 1
        for prev in reversed(history[-(2 * needed + 4):]):
            if prev.get("sender_type") == "customer":
                prev_sent = prev.get("sentiment")
                prev_emot = prev.get("emotion")
                if prev_sent == "Negative" or prev_emot in ["Frustrated", "Sarcastic"]:
                    negative_count += 1
                else:
                    break
        is_repeated_negative = negative_count >= max(needed, 1) and (is_frustrated or is_sarcastic or is_negative or high_risk_issue is not None)

        if is_sarcastic:
            sentiment = "Negative"
            emotion = "Sarcastic"
            confidence = sarcasm_conf
            recommended_tone = "empathetic_deescalating"
        elif is_urgent and is_frustrated:
            sentiment = "Negative"
            emotion = "Frustrated"
            confidence = 0.95
            recommended_tone = "empathetic_deescalating"
        elif is_frustrated:
            sentiment = "Negative"
            emotion = "Frustrated"
            confidence = 0.90
            recommended_tone = "empathetic_deescalating"
        elif is_negative and not high_risk_issue:
            sentiment = "Negative"
            emotion = "Dissatisfied"
            confidence = 0.84
            recommended_tone = "empathetic_deescalating"
        elif is_urgent:
            sentiment = "Neutral" if not high_risk_issue else "Negative"
            emotion = "Urgent"
            confidence = 0.88
            recommended_tone = "reassuring_urgent"
        elif any(re.search(p, text_lower) for p in cls.POSITIVE_PATTERNS) and not high_risk_issue:
            sentiment = "Positive"
            emotion = "Satisfied"
            confidence = 0.91
            recommended_tone = "warm_helpful"
        else:
            sentiment = "Neutral"
            emotion = "Neutral"
            confidence = 0.82
            recommended_tone = "professional_courteous"

        explanation = None
        if high_risk_issue and sentiment == "Neutral":
            explanation = f"Calm message with high-risk condition: {high_risk_issue}"
            recommended_tone = "reassuring_urgent"
        elif is_sarcastic:
            explanation = "Sarcasm identified: positive tokens in failure context"
        elif is_repeated_negative:
            explanation = f"Customer has sent {negative_count + 1} consecutive negative messages"

        return SentimentResult(
            sentiment=sentiment,
            emotion=emotion,
            confidence=confidence,
            is_sarcastic=is_sarcastic,
            is_urgent=is_urgent,
            is_repeated_negative=is_repeated_negative,
            intent=intent,
            high_risk_issue=high_risk_issue,
            recommended_tone=recommended_tone,
            explanation=explanation,
        )
