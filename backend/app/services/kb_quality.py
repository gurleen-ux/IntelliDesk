import re
from typing import Any, Dict, List, Tuple

from app.services.rag import PromptInjectionDefense, RAGAssistantService

CARD_RE = re.compile(r"\b(?:\d[ -]?){13,16}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
SECRET_RE = re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*\S+")


def mask_sensitive(text: str) -> Tuple[str, int]:
    n = 0
    for rx, repl in ((CARD_RE, "[MASKED_CARD]"), (SSN_RE, "[MASKED_SSN]"), (SECRET_RE, lambda m: f"{m.group(1)}=[MASKED_SECRET]")):
        text, k = rx.subn(repl, text)
        n += k
    return text, n


def _shingles(text: str, n: int = 5) -> set:
    words = re.findall(r"[a-z0-9]+", text.lower())
    if len(words) <= n:
        return {" ".join(words)}
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def content_similarity(a: str, b: str) -> float:
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _query_for(chunk: Dict[str, Any]) -> str:
    section = (chunk.get("metadata") or {}).get("section", "")
    first = re.split(r"(?<=[.!?])\s+", re.sub(r"^#+\s*.+\n", "", chunk["content"]).strip())[0]
    return f"{section} {first}"


def grounding_quality(chunks: List[Dict[str, Any]]) -> float:
    if not chunks:
        return 0.0
    good = 0
    for i, c in enumerate(chunks):
        clean, _ = PromptInjectionDefense.sanitize_text(c["content"])
        substantial = len(clean.replace("[FILTERED_MALICIOUS_INSTRUCTION]", "").split()) >= 5
        dup = any(content_similarity(c["content"], o["content"]) > 0.9 for o in chunks[:i])
        good += 1 if (substantial and not dup) else 0
    return good / len(chunks)


def count_injections(chunks: List[Dict[str, Any]]) -> int:
    return sum(1 for c in chunks if PromptInjectionDefense.sanitize_text(c["content"])[1])


def self_retrieval(chunks: List[Dict[str, Any]]) -> float:
    if len(chunks) < 1:
        return 0.0
    texts = [c["content"] for c in chunks]
    hits = 0
    for i, c in enumerate(chunks):
        scores = RAGAssistantService.tfidf_scores(_query_for(c), texts)
        if scores and max(range(len(scores)), key=scores.__getitem__) == i:
            hits += 1
    return hits / len(chunks)


def regression_retrieval(active_chunks: List[Dict[str, Any]], cand_chunks: List[Dict[str, Any]], min_sim: float = 0.15) -> float:
    if not active_chunks:
        return 1.0
    texts = [c["content"] for c in cand_chunks]
    if not texts:
        return 0.0
    ok = sum(1 for c in active_chunks if max(RAGAssistantService.tfidf_scores(_query_for(c), texts) or [0.0]) >= min_sim)
    return ok / len(active_chunks)


def quality_metrics(cand_chunks: List[Dict[str, Any]], active_chunks: List[Dict[str, Any]] = None) -> Dict[str, float]:
    grounding = grounding_quality(cand_chunks)
    retrieval = regression_retrieval(active_chunks, cand_chunks) if active_chunks else self_retrieval(cand_chunks)
    return {"retrieval": round(retrieval, 3), "grounding": round(grounding, 3), "quality": round(0.5 * retrieval + 0.5 * grounding, 3)}
