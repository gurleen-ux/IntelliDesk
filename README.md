# IntelliDesk: AI-powered multilingual customer support platform

React + Vite frontend, FastAPI backend, SQLite, RAG over your own documents, OCR for attachments.

## 1. Run it

**Backend**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# OCR needs the Tesseract program:  Ubuntu: sudo apt install tesseract-ocr | macOS: brew install tesseract
#                                    Windows: https://github.com/UB-Mannheim/tesseract/wiki  (add to PATH)
cp ../.env.example ../.env        # then edit: JWT_SECRET and ONE provider (Anthropic, OpenAI, Gemini free tier, Groq or local Ollama)
uvicorn app.main:app --reload --port 8000
```
Check the AI connection: log in, then open `http://localhost:8000/api/v1/chat/ai-status?test=true` (admin token) or just chat.
Without a key the chatbot says honestly that the AI is unavailable. It never fakes an answer.

**Frontend**
```bash
cd frontend && npm install && npm run dev        # http://localhost:5173
```

**Accounts.** Anyone can **create their own account** on the login screen ("Create an account") and sign in with their own email and password. Choose the account type: *Customer* (chat only), *Support agent* or *Administrator* (full website). Staff types ask for an access code. When the backend starts it **prints both codes in the terminal** and saves them in `backend/data/staff_signup_codes.json`; to choose your own, set `AGENT_SIGNUP_CODE` / `ADMIN_SIGNUP_CODE` in `.env`. The seeded demo accounts below also exist (change their passwords for any real use).

**AI connection without `.env`.** As admin open Settings, then *AI model connection*: pick the provider, paste the key (Gemini has a free key), Save, then *Test connection*. The key is stored on the server and is never shown again.

**Demo accounts (created on first start)**

| Role | Email | Password |
|---|---|---|
| Admin | admin@intellidesk.ai | Admin@123 |
| Agent | agent.sarah@intellidesk.ai, agent.raj@intellidesk.ai, agent.elena@intellidesk.ai | Agent@123 |
| Customer | customer.john@example.com, customer.maria@example.com, customer.amit@example.com | Customer@123 |

Roles: **customer** sees only the chat; **agent** sees tickets, escalations, KB (read), chat, analytics; **admin** also manages the KB, settings, clock simulation and audit log.

**Demo traffic for the dashboards.** Settings (admin) has a "Demo traffic" section: choose how many conversations, over how many days, and a seed. It pushes synthetic customer messages (English, Spanish, French, Hinglish, German; calm, angry, sarcastic and high-risk) through the real pipeline, so the dashboard, tickets, escalations and monitoring show genuine analysis. No AI replies are faked, and "Remove demo data" deletes it all again.

**Tests** (use a temporary database, never your real data)
```bash
cd backend && python -m pytest -q
```

## 2. How one customer message flows (all six modules are one pipeline)
`POST /api/v1/chat/message` →
1. **Identity**: customers can only speak as themselves; a session id only works for its owner.
2. **Session**: idle < 30 min continues; 30 min to 24 h creates a new session with the earlier summary restored; > 24 h starts fresh (all configurable).
3. **Language**: detected per message (switching, Hinglish, spelling errors); short ambiguous replies keep the previous language; unclear input triggers a clarification.
4. **Sentiment + risk**: positive / neutral / negative / frustrated / urgent / sarcastic with confidence and reason. High-risk topics (account compromise, duplicate payment, legal, security) escalate **regardless of sentiment**.
5. **Escalation**: repeated negative, high risk, after-hours urgent → on-call queue, after-hours normal → next working day. Each escalation stores conversation, reason, trigger, time, summary, destination, status.
6. **Ticket**: escalated or "I want an agent" chats become a structured ticket (order, product, contact, evidence) with priority, SLA deadline and routing. Missing mandatory data (e.g. order ID) is **asked for, never invented**. Same issue → ticket updated, different issue → separate ticket.
7. **RAG**: only authorised, in-date, ACTIVE documents are retrieved (TF-IDF), latest applicable policy wins, historical dates use the policy valid on that date.
8. **Attachments**: OCR results of files uploaded in this conversation are given to the model as facts (conflicts / blur / background status).
9. **LLM answer** is built from the real message + history + evidence + the list of what the platform actually did. Numbers or amounts that are not in the evidence are removed (one retry, then a safe fallback).
10. Everything is persisted; the dashboards read the same tables; latency/failure/confidence/escalation metrics are recorded.

## 3. Demonstrating each assignment

Use **Monitoring → System & Clock Sim** (or `POST /api/v1/system/clock/set|advance`) to time-travel without waiting.

**1. Sentiment & escalation.** Chat as a customer: *"Oh great, another three hours of waiting. Fantastic service."* (sarcasm); *"I noticed someone logged into my account from another country."* (calm, high risk, escalates). Set the clock to 23:30, send an urgent hack message (on-call queue) and a normal one (next working day). Send one negative message, advance the clock 16 min, click *Check unresolved* (auto-escalation). See **Escalations** (acknowledge / resolve). Thresholds: **Settings → Escalation rules**.

**2. Tickets / SLA.** Escalated chats create tickets in **Support Ticket Hub** (filters, history, masked handoff summary). Change **Settings → SLA targets**: all open tickets' deadlines are recalculated at once. Add a holiday: deadlines move. Advance the clock to 75 % of an SLA and run *Check SLA* (warning), then past 100 % (breach escalates to the supervisor).

**3. Knowledge-base pipeline.** **Knowledge Base → Update pipeline**: upload PDF/DOCX/TXT. Try: the same file twice (duplicate), a renamed/whitespace-only copy (near-duplicate), a corrupt file (quarantine), a heavily shortened version (rejected by the quality gate), a file with a card number (masked). Approved updates wait for the maintenance window; set the clock inside it and *Run pipeline cycle* to activate. Turn on **Settings → Simulate outage**: uploads retry after 15, 30, 60 min (advance the clock and run the cycle), then fail and escalate. Activate a version, enable the outage within 5 min and run the cycle: automatic rollback. Drop files into `backend/data/documents/inbox/` for the scheduled scan (only new/modified files are processed).

**4. RAG.** Ask policy questions in the chat: answers cite the document/section; unknown topics are refused; *"back on 2026-06-01 what was the return window"* uses the policy valid then. Documents with "ignore previous instructions…" text are neutralised and reported.

**5. OCR.** In the chat, send a message first (it creates the conversation), then use the paperclip to upload an invoice/screenshot. Order ID, date, amount, product, error code are extracted; a mismatch with what you wrote asks for clarification; a blurry file asks for a clearer one; a file with hidden instructions is rejected. Slow jobs (> 30 s, configurable) show as background and the chat is notified when done. Files are deleted after the retention period.

**6. Multilingual & sessions.** Chat in English, then Spanish/French/Hinglish in the same conversation. Gibberish gets a clarifying question. Advance the clock 31 min and write again: summary restored. Advance 25 h: fresh conversation.

## 4. Where things are
- `backend/app/core/runtime_config.py`: every configurable threshold (stored in DB, edited in Settings).
- `backend/app/api/v1/chat.py`: the pipeline above. `services/`: `sentiment`, `escalation`, `ticket` (+`chat_tickets`), `rag`, `kb`, `kb_pipeline`, `kb_quality`, `ocr`, `multilingual`, `session`, `ai_provider`, `chat_bot`, `monitoring`.
- `backend/app/core/deps.py` (RBAC), `security.py` (bcrypt, JWT), `migrations.py` (safe schema updates), `scheduler.py` (background tick).
- `backend/tests/`: automated tests.

## 5. Known limitations (be upfront about these)
See `EVALUATION_NOTES.md`.
