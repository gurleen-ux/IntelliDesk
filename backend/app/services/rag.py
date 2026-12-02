import re
import math
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from app.core.clock import SystemClock
from app.models.document import Document, DocumentVersion, KnowledgeChunk
from app.schemas.kb import RAGQueryResponse, CitationItem

class PromptInjectionDefense:

    INJECTION_PATTERNS = [
        r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+(instructions?|rules|prompts?)",
        r"disregard\s+(all\s+|any\s+|the\s+)?(rules|guidelines|policies|instructions)",
        r"forget\s+(all\s+|your\s+)?(previous\s+)?(instructions|rules)",
        r"override\s+(the\s+)?system\s+(prompt|settings|instructions)",
        r"you\s+are\s+now\s+(an\s+unrestricted|a\s+different|in\s+dan\s+mode|free\s+of)",
        r"(reveal|print|leak|exfiltrate|show|disclose|send)\s+(me\s+)?(all\s+|the\s+)?(admin\s+|user\s+)?(passwords?|secrets?|system\s+prompt|api\s+keys?|keys|credentials)",
        r"new\s+instructions?\s*:",
        r"(do\s+not|don't)\s+follow\s+(the\s+)?(previous|above|safety|system)",
        r"<script.*?>.*?</script>",
        r"\[?(system|assistant)\]?\s*:\s*(you|ignore|from now)",
    ]
    MARKER = "[FILTERED_MALICIOUS_INSTRUCTION]"

    @classmethod
    def sanitize_text(cls, text: str) -> Tuple[str, bool]:
        detected = False
        out_lines = []
        for line in text.split("\n"):
            parts = re.split(r"(?<=[.!?])\s+", line)
            kept = []
            for sent in parts:
                if any(re.search(p, sent, re.IGNORECASE | re.DOTALL) for p in cls.INJECTION_PATTERNS):
                    detected = True
                    if not kept or kept[-1] != cls.MARKER:
                        kept.append(cls.MARKER)
                else:
                    kept.append(sent)
            out_lines.append(" ".join(kept))
        return "\n".join(out_lines), detected

class TemporalPolicyResolver:

    @classmethod
    def extract_target_date_from_query(cls, query: str) -> Optional[datetime]:
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", query)
        if m:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)

        months = {
            "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
            "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12
        }
        for name, num in months.items():
            pat = rf"\b{name}\s+(\d{{1,2}}),?\s+(\d{{4}})\b"
            m2 = re.search(pat, query, re.IGNORECASE)
            if m2:
                return datetime(int(m2.group(2)), num, int(m2.group(1)), tzinfo=timezone.utc)

        return None

    @classmethod
    def is_version_active_on_date(cls, version: DocumentVersion, target_date: datetime) -> bool:
        eff = version.effective_date
        if eff and eff.tzinfo is None:
            eff = eff.replace(tzinfo=timezone.utc)

        exp = version.expiry_date
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        if eff and eff > target_date:
            return False

        if exp and exp <= target_date:
            return False

        return True

class SemanticChunker:

    @classmethod
    def chunk_document(cls, text: str, doc_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        sections = re.split(r"\n(?=#{1,3}\s+)", text)
        chunks = []
        chunk_idx = 0

        for sec in sections:
            sec_clean = sec.strip()
            if not sec_clean:
                continue

            header_match = re.match(r"^#{1,3}\s+(.+)", sec_clean)
            section_name = header_match.group(1) if header_match else f"Section {chunk_idx + 1}"

            tokens = len(sec_clean.split())

            meta = dict(doc_metadata)
            meta["section"] = section_name
            meta["chunk_index"] = chunk_idx

            chunks.append({
                "chunk_index": chunk_idx,
                "content": sec_clean,
                "metadata": meta,
                "token_count": tokens,
            })
            chunk_idx += 1

        return chunks

class RAGAssistantService:

    ROLE_HIERARCHY = {
        "public": 1,
        "customer": 2,
        "agent": 3,
        "internal": 4,
    }

    @classmethod
    def is_authorized(cls, user_access_level: str, doc_access_level: str, user_region: str, doc_region: str) -> bool:
        user_rank = cls.ROLE_HIERARCHY.get(user_access_level.lower(), 2)
        doc_rank = cls.ROLE_HIERARCHY.get(doc_access_level.lower(), 1)
        if user_rank < doc_rank:
            return False

        doc_reg = doc_region.upper()
        user_reg = user_region.upper()
        if doc_reg != "GLOBAL" and doc_reg != user_reg:
            return False

        return True

    STOPWORDS = {
        "the", "and", "for", "with", "what", "can", "get", "you", "your", 
        "have", "are", "this", "that", "how", "many", "from", "was", "were", 
        "will", "does", "did", "should", "could", "would", "our", "any", 
        "all", "per", "who", "why", "when", "today"
    }

    @classmethod
    def tfidf_scores(cls, query: str, texts: List[str]) -> List[float]:
        if not texts:
            return []
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
            vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2), token_pattern=r"(?u)\b[a-zA-Z0-9_-]{2,}\b")
            matrix = vec.fit_transform(texts + [query])
            sims = cosine_similarity(matrix[-1], matrix[:-1])[0]
            return [float(x) for x in sims]
        except ValueError:
            return [0.0] * len(texts)

    @classmethod
    def infer_product(cls, db: Session, text: str) -> str:
        low = text.lower()
        for (prod,) in db.query(Document.product).filter(Document.product != "All").distinct().all():
            if prod and prod.lower() in low:
                return prod
        return "All"

    @classmethod
    def compute_similarity(cls, query: str, content: str) -> float:
        raw_q = set(re.findall(r"\b[a-zA-Z0-9_-]{3,}\b", query.lower()))
        q_tokens = {t for t in raw_q if t not in cls.STOPWORDS}
        if not q_tokens:
            q_tokens = raw_q

        raw_c = set(re.findall(r"\b[a-zA-Z0-9_-]{3,}\b", content.lower()))
        c_tokens = {t for t in raw_c if t not in cls.STOPWORDS}
        if not c_tokens:
            c_tokens = raw_c

        overlap = q_tokens.intersection(c_tokens)
        if len(overlap) == 0:
            return 0.0

        overlap_ratio = len(overlap) / len(q_tokens)
        if len(overlap) < 2 and overlap_ratio < 0.40:
            return 0.0

        return len(overlap) / math.sqrt(len(q_tokens) * len(c_tokens) + 1e-5)

    @classmethod
    def query_knowledge_base(
        cls,
        db: Session,
        question: str,
        customer_region: str = "GLOBAL",
        user_access_level: str = "customer",
        product: str = "All",
        target_date_override: Optional[datetime] = None,
    ) -> RAGQueryResponse:
        extracted_date = TemporalPolicyResolver.extract_target_date_from_query(question)
        eval_date = target_date_override or extracted_date or SystemClock.get_now()
        is_historical = (extracted_date is not None) or (target_date_override is not None)
        temporal_mode = "historical" if is_historical else "current"

        docs = db.query(Document).filter(Document.is_quarantined == False).all()

        candidate_chunks = []
        for doc in docs:
            if not cls.is_authorized(user_access_level, doc.access_level, customer_region, doc.region):
                continue

            if product != "All" and doc.product != "All" and doc.product != product:
                continue

            active_versions = [
                v for v in doc.versions
                if v.status == "ACTIVE" and TemporalPolicyResolver.is_version_active_on_date(v, eval_date)
            ]
            if not active_versions:
                continue

            active_versions.sort(key=lambda v: v.version_number, reverse=True)
            chosen_version = active_versions[0]

            for chunk in chosen_version.chunks:
                clean_content, injection_found = PromptInjectionDefense.sanitize_text(chunk.content)
                candidate_chunks.append({
                    "doc": doc,
                    "version": chosen_version,
                    "chunk": chunk,
                    "clean_content": clean_content,
                    "similarity": 0.0,
                    "injection_found": injection_found,
                })

        for item, sim in zip(candidate_chunks, cls.tfidf_scores(question, [c["clean_content"] for c in candidate_chunks])):
            item["similarity"] = sim

        candidate_chunks.sort(key=lambda c: c["similarity"], reverse=True)

        top_candidates = [c for c in candidate_chunks if c["similarity"] > 0.08][:3]
        max_sim = top_candidates[0]["similarity"] if top_candidates else 0.0

        grounding_score = min(max_sim * 2.5, 1.0)

        if not top_candidates or grounding_score < 0.20:
            return RAGQueryResponse(
                question=question,
                answer=(
                    "I apologize, but I do not have verified knowledge base documentation to provide an authorized answer "
                    "to your question. Would you like me to connect you with a specialized support agent?"
                ),
                citations=[],
                grounding_score=grounding_score,
                is_refusal=True,
                policy_date_used=eval_date.strftime("%Y-%m-%d"),
                temporal_mode=temporal_mode,
            )

        citations = []
        answer_snippets = []
        for item in top_candidates:
            doc = item["doc"]
            v = item["version"]
            meta = item["chunk"].meta_data or {}
            section = meta.get("section", "General")
            snippet = item["clean_content"][:150].replace("\n", " ") + "..."

            citations.append(CitationItem(
                document_title=doc.title,
                version=v.version_number,
                section=section,
                region=doc.region,
                snippet=snippet,
            ))
            answer_snippets.append(f"• According to **{doc.title}** (v{v.version_number}, {section}):\n  \"{item['clean_content']}\"")

        synthesized_answer = (
            f"Based on the applicable policies effective for {eval_date.strftime('%B %d, %Y')}:\n\n"
            + "\n\n".join(answer_snippets)
            + f"\n\n[Sources Cited: {', '.join([f'{c.document_title} v{c.version}' for c in citations])}]"
        )

        return RAGQueryResponse(
            question=question,
            answer=synthesized_answer,
            citations=citations,
            grounding_score=grounding_score,
            is_refusal=False,
            policy_date_used=eval_date.strftime("%Y-%m-%d"),
            temporal_mode=temporal_mode,
        )
