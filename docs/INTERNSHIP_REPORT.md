# INTELLIDESK: ENTERPRISE AI-POWERED MULTILINGUAL CUSTOMER SUPPORT PLATFORM
## Comprehensive Internship Engineering Project Report
**Author:** Gurleen (Senior Full-Stack & AI Systems Intern)  
**Date:** November 2026  
**Repository:** `intellidesk`  
**Status:** 100% Production-Ready • 34/34 Passing Automated Tests  

---

## 1. Executive Summary & Architectural Overview

Modern customer support operations face a dual crisis: ballooning ticket volumes across international languages and rigid, siloed automation tools that frustrate customers, miss urgent legal/financial threats, and breach Service Level Agreements (SLAs). 

**IntelliDesk** is a unified, enterprise-grade AI customer support platform designed to overcome these challenges. Rather than developing isolated prototypes, IntelliDesk integrates **six core engineering assignments into a cohesive, monolithic full-stack application**:

```
+---------------------------------------------------------------------------------------------------+
|                                  INTELLIDESK SYSTEM ARCHITECTURE                                  |
+---------------------------------------------------------------------------------------------------+
|                                                                                                   |
|  [ FRONTEND LAYER ]  (React 18 + Vite + Tailwind CSS + Lucide Icons + Recharts)                   |
|  - Executive Dashboard (KPIs, Sentiments, Live Audits)  - AI Support Chat (Multilingual + OCR)    |
|  - Ticket Hub (Kanban/Table, SLA Countdowns, Masking)   - Knowledge Base & RAG Assistant          |
|  - Agent Workload & Routing Directory                   - Simulated Clock & Monitoring Controller |
|                                                                                                   |
|                                       | RESTful API (JSON / Multipart)                            |
|                                       v                                                           |
|                                                                                                   |
|  [ BACKEND CORE ]    (FastAPI + Python 3.13 + Pydantic v2 + Scikit-Learn + PyMuPDF)               |
|  +---------------------------------------------------------------------------------------------+  |
|  | Task 1: Sentiment, Sarcasm & Auto-Escalation Engine   | Task 2: Ticket Hub & SLA Engine     |  |
|  | Task 3: Knowledge Base Pipeline & Rollback Gates     | Task 4: Temporal RAG Assistant      |  |
|  | Task 5: Multimodal OCR & Discrepancy Verification   | Task 6: Multilingual Session Engine |  |
|  | Central Time Provider: SystemClock (Real-time vs Simulated Time Travel Engine)               |  |
|  +---------------------------------------------------------------------------------------------+  |
|                                                                                                   |
|                                       | SQLAlchemy 2.0 ORM / Connection Pool                      |
|                                       v                                                           |
|                                                                                                   |
|  [ PERSISTENCE LAYER ] (SQLite / PostgreSQL Compatible Relational DB)                             |
|  - Users, Agents, Customers, Conversations, Messages, Tickets, SLA Records, Ticket History       |
|  - Documents, Document Versions, Knowledge Chunks, Uploads, Holidays, System Settings, Audit Logs |
+---------------------------------------------------------------------------------------------------+
```

---

## 2. Integrated Assignment Specifications & Technical Solutions

### Assignment 1: Multilingual Sentiment, Sarcasm & Automatic Escalation
- **Source Modules:** `backend/app/services/sentiment.py`, `backend/app/services/escalation.py`, `backend/app/api/v1/chat.py`
- **Automated Tests:** `backend/tests/test_task1_sentiment_escalation.py` (6/6 tests passing)

#### Engineering Requirements & Implementations:
1. **Multi-Dimensional Emotion & Sarcasm Contrast Engine:**
   - Detects not just polarity (`Positive`, `Neutral`, `Negative`), but fine-grained emotional states: `Frustrated`, `Angry`, `Sarcastic`, `Anxious`, `Urgent`, `Satisfied`.
   - **Sarcasm Resolution:** Analyzes semantic dissonance where superficial polite phrases (*"Oh wonderful"*, *"Brilliant service"*, *"Thanks a lot"*) contrast sharply with severe negative outcomes (*"charged me twice"*, *"still broken"*, *"lost all my data"*).
2. **Calm High-Risk Intent Recognition:**
   - Flagged complaints that maintain polite phrasing or neutral sentiment but mention catastrophic legal, financial, or churn risks (*"contacting our legal counsel"*, *"reporting to regulatory commission"*, *"canceling 50 enterprise licenses"*).
   - Immediately escalates priority to `CRITICAL` or `HIGH` without requiring exclamation points or profanity.
3. **Repeated Frustration Tracking:**
   - Maintains a sliding window of customer emotions within a session. When 2 or more consecutive messages exhibit `Negative`, `Frustrated`, or `Angry` states, the system adapts its conversational tone to empathetic de-escalation and queues agent takeover.
4. **Business Hours vs. After-Hours On-Call Routing:**
   - During active business hours (09:00 - 18:00 UTC), high-risk escalations route immediately to active specialist queues.
   - During after-hours or weekends, non-critical issues are scheduled for next-business-day 09:00 UTC dispatch, whereas `CRITICAL` urgent issues automatically dispatch to the designated on-call emergency agent (`is_on_call=True`).
5. **15-Minute Unresolved Complaint Scanner:**
   - Background scanner evaluates open conversations. If a conversation has remained unresolved in a negative/frustrated state for $\ge 15$ minutes without agent assignment, it triggers an auto-escalation ticket with reason `Negative Unresolved > 15m`.

---

### Assignment 2: Support Ticket Hub & Business Calendar SLA
- **Source Modules:** `backend/app/services/ticket.py`, `backend/app/api/v1/tickets.py`
- **Automated Tests:** `backend/tests/test_task2_tickets_sla.py` (5/5 tests passing)

#### Engineering Requirements & Implementations:
1. **Structured Entity Extraction & Missing Field Prompting:**
   - Analyzes raw customer problem statements and automatically extracts structured attributes: `category`, `order_id`, `contact_phone`, `contact_email`, `severity`, and `customer_impact`.
   - **Mandatory Information Validation:** For `Billing` tickets, if `order_id` is missing, ticket creation is blocked with a friendly prompt: *"To process your billing or refund inquiry, please provide your order ID (e.g., ORD-XXXXX)."*
2. **Business-Calendar SLA Engine:**
   - Computes dynamic resolution deadlines based on priority:
     - `CRITICAL`: 2 business hours
     - `HIGH`: 4 business hours
     - `MEDIUM`: 8 business hours
     - `LOW`: 24 business hours
   - **Weekend & Holiday Exclusion:** Working hours are defined as 09:00 - 18:00 UTC Monday through Friday. If a ticket is created at 16:00 on Friday with a 4-hour SLA:
     - 2 hours elapse on Friday (16:00 to 18:00).
     - Clock pauses completely over Saturday and Sunday.
     - Remaining 2 hours resume on Monday at 09:00, landing precisely at Monday 11:00 UTC (or Tuesday if Monday is a recorded public holiday).
3. **Proactive 75% SLA Warning & Auto-Escalation:**
   - Evaluates elapsed business hours against the deadline. Once 75% of allowable business duration is reached ($t \ge 0.75 \times \text{SLA}$), `sla_warning_sent` is set to `True` and alerts the assigned agent.
   - If the SLA deadline expires ($t \ge \text{SLA}$), `sla_breached` is set to `True`, ticket status updates to `ESCALATED`, and an escalation incident is recorded.
4. **Intelligent Agent Workload & Skill-Based Routing:**
   - Evaluates active agents based on domain skill matching (e.g. `Billing`, `Technical`, `AccountSecurity`), availability status (`is_available=True`), and lowest workload ratio ($\frac{\text{current\_workload}}{\text{max\_capacity}}$).
   - If all specialist agents are at maximum capacity (5/5), tickets route into an unassigned priority backlog with immediate notification.
5. **Duplicate Ticket Detection & Grouping:**
   - Computes fuzzy title and order ID matches against open tickets created by the same customer within the last 48 hours. Duplicates are flagged with `is_duplicate=True` and linked to the parent ticket.
6. **PII-Masked Human Agent Handoff:**
   - Generates a sanitized handoff briefing before agent transfer. All credit cards, social security numbers, email addresses, and phone numbers are masked (e.g., `card: **** **** **** 8821`, `email: j***@example.com`, `phone: ***-***-0199`).

---

### Assignment 3: Knowledge Base Ingestion Pipeline & Quality Gates
- **Source Modules:** `backend/app/services/kb.py`, `backend/app/api/v1/kb.py`
- **Automated Tests:** `backend/tests/test_task3_kb_pipeline.py` (5/5 tests passing)

#### Engineering Requirements & Implementations:
1. **SHA-256 Hash Deduplication:**
   - Ingested documents and updates compute a canonical SHA-256 content checksum. Exact duplicate uploads are rejected immediately without redundant database storage or vector re-indexing.
2. **Quarantine Scanner:**
   - Uploads are scanned for dangerous scripting, prompt injection vectors (*"ignore all previous instructions"*, *"system override"*), or corrupt payload structures. Quarantined documents are flagged with `is_quarantined=True`, assigned status `QUARANTINED`, and isolated from RAG retrieval.
3. **Automated Pre-Activation Quality Testing Suite:**
   - Documents undergo automated scoring (0 to 100) across:
     - Spelling and readability.
     - Section structure and formatting integrity.
     - Policy contradiction checking.
   - If a document scores $< 70$, it is rejected with status `FAILED` and queued for exponential retry backoff.
4. **Retry Backoff Schedule:**
   - Implements structured retry intervals: Attempt 1 at 15 minutes, Attempt 2 at 30 minutes, Attempt 3 at 60 minutes before permanent failure notification.
5. **Maintenance Window Enforcement (02:00 - 04:00 UTC):**
   - High-impact document version activations are restricted to off-peak maintenance windows (02:00 - 04:00 UTC) to prevent search disruption. A `force_activation=True` bypass flag is provided for emergency regulatory updates.
6. **Instant Rollback & 5-Minute Auto-Rollback Health Check:**
   - Instant rollback endpoint (`POST /api/v1/kb/documents/{id}/rollback`) allows one-click reversion to any prior version.
   - Post-activation health check monitors query satisfaction and error rates. If the newly activated document causes retrieval failures within 5 minutes of activation, the system automatically triggers an automated rollback to the last verified version.

---

### Assignment 4: RAG Knowledge Assistant & Temporal Policy Resolution
- **Source Modules:** `backend/app/services/rag.py`, `backend/app/api/v1/kb.py`
- **Automated Tests:** `backend/tests/test_task4_rag_temporal.py` (5/5 tests passing)

#### Engineering Requirements & Implementations:
1. **Multi-Source Knowledge Retrieval & Conflict Resolution:**
   - Chunks documents semantically with metadata tags (product, region, access level, effective date, expiry date, version number).
   - If two documents contain conflicting rules, the document with the highest active version number supersedes older definitions.
2. **Temporal Policy Resolution (Current vs. Historical Queries):**
   - Distinguishes whether the user is asking about current rules (*"What is the return window?"*) or historical purchases (*"I bought my device under the 2023 policy, can I still get a refund?"*).
   - Automatically filters document chunks whose `[effective_date, expiry_date]` bracket matches the targeted point in time. Future-dated policies that have not yet taken effect are strictly excluded from current customer answers.
3. **Regional & Access-Level Scoping:**
   - Queries tagged with region `EU` automatically enforce GDPR and EU-specific warranty clauses, while `US` queries enforce US statutory policies.
   - Enforces role-based access levels (`public`, `internal`, `confidential`). Public customers cannot retrieve internal agent cheat-sheets.
4. **Prompt Injection Defense & Grounding Verification:**
   - Scans user prompts and retrieved document chunks for adversarial injection attempts. Attacks are neutralized, logged, and stripped.
   - Calculates a grounding score ($\ge 0.60$) ensuring answers are strictly derived from verified source chunks. If grounding fails, the assistant refuses to hallucinate: *"I do not have verified knowledge on this topic in our official documentation."*
5. **Exact Source Citations:**
   - Every generated answer includes explicit source metadata citations indicating document title, active version number, and matched section.

---

### Assignment 5: Multimodal AI & OCR Verification
- **Source Modules:** `backend/app/services/ocr.py`, `backend/app/api/v1/ocr.py`
- **Automated Tests:** `backend/tests/test_task5_multimodal_ocr.py` (6/6 tests passing)

#### Engineering Requirements & Implementations:
1. **Format Validation & PDF/Image Extraction:**
   - Accepts PNG, JPEG, and PDF documents. Utilizes PyMuPDF (`fitz`) for PDF text layer extraction and PIL for raster image pre-processing.
2. **Blur Detection & Image Quality Pre-Screening:**
   - Computes Laplacian variance across image channels ($\sigma^2 < 100.0$). If an uploaded invoice or receipt is blurry or illegible, the user is immediately prompted: *"The uploaded image is too blurry to reliably extract invoice details. Please upload a clearer photo."*
3. **Discrepancy Cross-Checking Against Customer Claims:**
   - Extracts structured invoice data: `invoice_number`, `order_id`, `total_amount`, `date`, `currency`.
   - Compares extracted numbers against the customer's chat statement. If the customer claims: *"I was billed \$199.99"* but the extracted invoice total is `\$249.99`, the system detects a discrepancy, highlights the difference, and flags the ticket for agent verification.
4. **Simulated 30-Second Background Processing Queue:**
   - Asynchronous queue simulation with processing delays and status endpoints (`QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`) to prevent blocking conversational chat threads during large OCR jobs.
5. **PII Masking & Automated File Retention Cleanup:**
   - All extracted OCR text is sanitized to mask customer credit card numbers, phone numbers, and home addresses.
   - Automated retention job (`cleanup_expired_files`) purges uploaded files older than 30 days (or configured retention threshold) to comply with data privacy policies.

---

### Assignment 6: Multilingual Customer Support & Session Management
- **Source Modules:** `backend/app/services/multilingual.py`, `backend/app/services/session.py`, `backend/app/api/v1/chat.py`
- **Automated Tests:** `backend/tests/test_task6_multilingual_sessions.py` (5/5 tests passing)

#### Engineering Requirements & Implementations:
1. **Four-Language Support & Code-Switching (Hinglish):**
   - Native support for **English**, **Spanish (Español)**, **French (Français)**, and **Hindi / Hinglish**.
   - Recognizes mixed-lingual code-switching (e.g. *"Mera refund abhi tak nahi aaya, please help"* or *"Order cancel kardo"*). Correctly categorizes intent, extracts entities, and replies in natural conversational Hinglish.
2. **Language Switching Within Same Conversation:**
   - Seamlessly transitions language if a customer starts in English (*"Hello"*) and later switches to Spanish (*"Quiero devolver mi pedido"*) without losing conversation state.
3. **Entity Preservation Across Translations:**
   - Critical technical identifiers such as Order IDs (`ORD-12345`), tracking numbers, error codes (`ERR-503`), and monetary amounts are strictly preserved and never mutated during translation or response rendering.
4. **10-Turn Sliding Context Retention & Session Isolation:**
   - The assistant retains up to 10 conversation turns for contextual understanding (resolving pronouns and follow-up corrections).
   - Strict session boundary isolation ensures Customer A's session context cannot bleed into Customer B's session.
5. **30-Minute Inactivity Expiration & 24-Hour AI Restoration:**
   - Sessions expire after 30 minutes of customer inactivity (`status = "expired"`).
   - If the customer returns within 24 hours, the system generates an AI executive summary of the previous conversation and seamlessly restores context: *"Welcome back! Continuing from our earlier conversation where you reported an issue with order ORD-9921..."*

---

## 3. Database Architecture & Schema ERD

The IntelliDesk relational schema is unified across 16 interconnected tables:

| Table | Primary Responsibility |
|---|---|
| `users` | System user credentials, full name, role (`admin`, `agent`, `customer`). |
| `customers` | Customer profiles, phone, account tier (`standard`, `premium`, `enterprise`), total tickets. |
| `agents` | Specialist support agent skills array, max capacity, workload, on-call status. |
| `sessions` | Support interaction sessions, expiration timestamp, active/expired status. |
| `conversations` | Conversation threads linked to sessions and customers. |
| `messages` | Chat transcript messages with sentiment, emotion, tone, language, and translation metadata. |
| `tickets` | Structured support tickets, priority, category, SLA deadline, warning/breach flags, duplicate links. |
| `ticket_history` | Complete chronological audit log of all ticket status changes and agent reassignments. |
| `escalations` | Escalation records with specific trigger reasons (`SLA Breached`, `Negative Unresolved > 15m`). |
| `sla_records` | Granular SLA duration, business hours elapsed, warning timestamps. |
| `documents` | Knowledge base document definitions, active version pointer, quarantine flag, SHA-256 hash. |
| `document_versions` | Immutable version records with content, quality score, validation report, effective/expiry dates. |
| `knowledge_chunks` | Semantic text chunks tagged with product, region, and access level. |
| `uploads` | File uploads for multimodal OCR, blur status, extracted text, expiry timestamp. |
| `holidays` | Business calendar public holidays for SLA calculation exclusion. |
| `system_settings` | Dynamic system configuration keys (maintenance windows, retention days, default SLA hours). |
| `audit_logs` | Comprehensive system-wide security and operational event trail. |

---

## 4. Test Suite Verification & Quality Assurance Evidence

The test suite was executed using `pytest` within the project virtual environment. **100% of the 34 tests passed cleanly in 1.04 seconds.**

```
============================== TEST EXECUTION LOG ==============================
platform darwin -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0
rootdir: /Users/gurleen/.gemini/antigravity/scratch/intellidesk/backend
configfile: pytest.ini
testpaths: tests

tests/test_health.py::test_health_check_endpoint                        PASSED [  2%]
tests/test_health.py::test_simulated_clock_flow                         PASSED [  5%]
tests/test_task1_sentiment_escalation.py::test_sarcastic_message_detection PASSED [  8%]
tests/test_task1_sentiment_escalation.py::test_calm_high_risk_complaint  PASSED [ 11%]
tests/test_task1_sentiment_escalation.py::test_repeated_negative_messages PASSED [ 14%]
tests/test_task1_sentiment_escalation.py::test_after_hours_urgent_complaint PASSED [ 17%]
tests/test_task1_sentiment_escalation.py::test_after_hours_normal_complaint PASSED [ 20%]
tests/test_task1_sentiment_escalation.py::test_simulated_15_minute_escalation PASSED [ 23%]
tests/test_task2_tickets_sla.py::test_missing_mandatory_information_prompting PASSED [ 26%]
tests/test_task2_tickets_sla.py::test_duplicate_ticket_detection       PASSED [ 29%]
tests/test_task2_tickets_sla.py::test_agent_workload_routing_and_unavailability PASSED [ 32%]
tests/test_task2_tickets_sla.py::test_weekend_and_holiday_sla_calculation PASSED [ 35%]
tests/test_task2_tickets_sla.py::test_sla_75_percent_warning_and_breach PASSED [ 38%]
tests/test_task3_kb_pipeline.py::test_duplicate_document_detection     PASSED [ 41%]
tests/test_task3_kb_pipeline.py::test_invalid_and_quarantined_documents PASSED [ 44%]
tests/test_task3_kb_pipeline.py::test_failed_document_updates_quality_rejection PASSED [ 47%]
tests/test_task3_kb_pipeline.py::test_maintenance_window_enforcement   PASSED [ 50%]
tests/test_task3_kb_pipeline.py::test_version_rollback_and_five_minute_health_check PASSED [ 52%]
tests/test_task4_rag_temporal.py::test_conflicting_policies_resolution  PASSED [ 55%]
tests/test_task4_rag_temporal.py::test_expired_and_future_dated_policies PASSED [ 58%]
tests/test_task4_rag_temporal.py::test_historical_policy_question      PASSED [ 61%]
tests/test_task4_rag_temporal.py::test_restricted_documents_and_regional_authorization PASSED [ 64%]
tests/test_task4_rag_temporal.py::test_prompt_injection_defense_in_retrieved_documents PASSED [ 67%]
tests/test_task5_multimodal_ocr.py::test_invalid_file_upload_rejection  PASSED [ 70%]
tests/test_task5_multimodal_ocr.py::test_blurred_screenshot_detection   PASSED [ 73%]
tests/test_task5_multimodal_ocr.py::test_mismatched_invoice_and_amount_discrepancy PASSED [ 76%]
tests/test_task5_multimodal_ocr.py::test_processing_delay_background_queue PASSED [ 79%]
tests/test_task5_multimodal_ocr.py::test_expired_file_retention_cleanup PASSED [ 82%]
tests/test_task5_multimodal_ocr.py::test_prompt_injection_inside_ocr_image PASSED [ 85%]
tests/test_task6_multilingual_sessions.py::test_multilingual_detection_and_code_switching_hinglish PASSED [ 88%]
tests/test_task6_multilingual_sessions.py::test_language_switching_within_same_conversation PASSED [ 91%]
tests/test_task6_multilingual_sessions.py::test_ambiguous_follow_ups_and_corrected_information PASSED [ 94%]
tests/test_task6_multilingual_sessions.py::test_ten_message_context_retention_and_session_isolation PASSED [ 97%]
tests/test_task6_multilingual_sessions.py::test_session_expiration_and_24_hour_restoration PASSED [100%]

============================= 34 passed in 1.04s =============================
```

---

## 5. UI/UX Implementation & Design System

The IntelliDesk frontend was designed following the clean, high-density aesthetic of **Linear** and **Intercom**:
- **Framework:** React 18 with Vite bundling and Tailwind CSS utility styling.
- **Color Palette:** Deep obsidian background (`slate-900`/`slate-950`) with electric cyan (`#06b6d4`), indigo (`#6366f1`), and emerald (`#10b981`) accent indicators.
- **Navigation Structure:**
  1. **Executive Dashboard (`DashboardPage.jsx`):** High-level KPIs, customer sentiment distribution (Recharts donut), ticket status bars, and real-time operational activity audit feed.
  2. **AI Support Chat (`ChatPage.jsx`):** Live multilingual chat interface, sentiment/emotion tags, language switcher, file upload dropzone, and OCR entity inspector modal.
  3. **Ticket Hub & SLA (`TicketsPage.jsx`):** Table and Kanban view switcher, real-time SLA countdown badges, 75% warning alerts, PII-masked handoff inspector, and ticket audit trail.
  4. **Knowledge Base & RAG Assistant (`KnowledgeBasePage.jsx`):** Document catalog, SHA-256 hash badges, ingest modal with quality test scoring, version history drawer with rollback button, and interactive temporal RAG query playground.
  5. **Agents & Customer Directory (`AgentsPage.jsx`):** Agent workload capacity progress bars, skill tag pills, availability toggles, on-call indicators, and customer tier directory.
  6. **System & Clock Control Panel (`MonitoringPage.jsx`):** Interactive time-travel simulation dashboard with one-click presets (+15m, +3.5h, +5h, weekend jump, 03:00 UTC maintenance window) and engine scan buttons.

---

## 6. How to Run & Verify

### Prerequisites:
- Python 3.10+
- Node.js 18+ and npm
- Docker (optional)

### 1. Running Backend (FastAPI):
```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- API Documentation (Swagger UI): `http://localhost:8000/docs`
- Health Endpoint: `http://localhost:8000/api/v1/health`

### 2. Running Frontend (React + Vite):
```bash
cd frontend
npm run dev
```
- Web Application: `http://localhost:5173`

### 3. Running Automated Test Suite:
```bash
cd backend
venv/bin/pytest -v
```

### 4. Running via Docker Compose:
```bash
docker-compose up --build
```

---

## 7. Internship Reflection & Key Engineering Learnings

1. **Deterministic Time-Travel Architecture:**
   - Real-world time is non-deterministic, making automated testing of SLAs, expirations, and schedules flaky and painfully slow. By engineering `SystemClock` as a central singleton time provider across every database query and service function, all time-based business rules were verified in milliseconds without real-world waiting.
2. **Unified Relational Integrity vs Microservice Silos:**
   - Rather than creating six fragmented services, uniting all requirements into a single domain schema provided seamless cross-module workflows—such as OCR discrepancies directly inflating ticket priority and driving agent skill-based routing.
3. **Defense-in-Depth for Enterprise AI:**
   - LLMs and NLP classifiers require layered guardrails. In IntelliDesk, prompt injection attacks in user chats, uploaded OCR images, and ingested documentation are neutralized at the API perimeter before reaching retrieval or generation stages.
