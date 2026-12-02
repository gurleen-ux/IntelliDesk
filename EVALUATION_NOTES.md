# IntelliDesk: evaluation notes

## Status per assignment (verified = covered by an automated test that passes)

| # | Assignment | Status |
|---|---|---|
| 1 | Sentiment & escalation | Implemented and tested: six labels with confidence/reason, calm high-risk escalation, repeated-negative, after-hours on-call vs next-day, 15-minute auto-escalation, simulated clock, escalation records with destination + status, management UI. |
| 2 | Tickets, priority, routing, SLA | Implemented and tested: chat to ticket, missing-info prompts, duplicate / same-issue update / separate unrelated tickets, priority, skills + availability + workload + business-hours routing, SLA with weekends/holidays/config, 75 % warning, breach escalation, runtime SLA change recalculation, masked handoff summary, dashboard. |
| 3 | KB update pipeline | Implemented and tested: PDF/DOCX/TXT, hash + near-duplicate detection, quarantine, versioning, rollback, quality gate vs active version, maintenance-window activation, 15/30/60 retries, 5-minute health check with auto-rollback, scheduled inbox scan (new/modified only), RBAC, injection neutralising, sensitive-data masking, audit log, monitoring. |
| 4 | RAG assistant | Implemented and tested: metadata, access/product/region filters, future/expired/historical/conflicting policies, citations, refusal on missing evidence, injection handling, unsupported-number detection, integrated with the chatbot. |
| 5 | Multimodal / OCR | Implemented and tested with real OCR (Tesseract): extraction, mismatch and blur handling, file validation, unsafe PDF/image rejection, hidden-instruction rejection, PII masking, background queue (> 30 s) with retries and customer notification, retention deletion. |
| 6 | Multilingual & sessions | Implemented and tested: detection, switching, Hinglish, spelling tolerance, preserved IDs/dates/codes/names, clarification when unsure, 30-min expiry, 24-h restore, isolation, configurable timers and languages. |

Automated tests: **178**, all passing (`cd backend && python -m pytest -q`).
Covered areas: auth, signup and RBAC; chat, languages, sessions and sentiment; chatbot pipeline and LLM providers (Anthropic, OpenAI, Gemini, OpenAI-compatible); config, SLA, routing and escalation; KB pipeline; OCR; demo data and dashboard KPIs.

## Limitations: please read before the evaluation
1. **No paid or hosted LLM was run by me** (no API key in my environment). The chat flow was verified in a real browser against a local mock model server, and the request/response format of every provider is unit-tested, but real answer quality must be checked by you. Tests replace it with a fake that proves the pipeline (history, evidence, language, actions, failure handling). The wording and quality of real answers must be checked by you with your key.
2. **Sentiment, risk, sarcasm, language detection are rule/lexicon based**, not trained models. They are deliberately broad, but unseen phrasing can be missed, and language detection only knows English, Spanish, French, Hindi/Hinglish and German vocabulary.
3. **Retrieval is lexical (TF-IDF)**, not embeddings: a question that shares no words with the document will not match.
4. **No order/account lookup**: there is no orders system, so the bot cannot state order status and says so (by design, it never invents it).
5. **OCR needs the Tesseract program installed** (English only). If missing, uploads report "OCR engine unavailable". Handwriting and very poor scans are unreliable.
6. **Background work is in-process** (threads + a 60-second APScheduler tick). Fine for one server; not a durable multi-server queue. A job running while the server restarts must be re-uploaded.
7. **Business hours/maintenance window are in UTC**; there is no per-customer time zone.
8. SQLite and single-process; no rate limiting, HTTPS, password reset or self-registration. Demo passwords are weak: change them.
9. The frontend was verified by a successful production build and by the API tests behind it, **not by browser end-to-end tests**; expect small visual polish items.
10. `/api/v1/multilingual/*` demo endpoints still exist beside the main chat (the main chat does not depend on them).

## Safe to say in the evaluation
"The chat endpoint runs all six modules in one pipeline with shared conversation, customer and ticket IDs; everything time-based uses one simulated-able clock; every threshold is stored in the database and editable at runtime."
