# Requirement checklist (points noted from the project owner)

| # | Point | Status |
|---|---|---|
| 1 | Login with the user's own email and password, or a sign-up then login feature | Done: "Create an account" on the login screen, `POST /api/v1/auth/register` (customer role only, password rules, duplicate email check) |
| 2 | AI chatbot must work properly | Done on the code side: real LLM layer with Anthropic, OpenAI, Gemini (free tier), any OpenAI-compatible server (Groq, OpenRouter, Ollama). Needs one key or a local Ollama in `.env`. Chat screen shows an "AI offline" notice when none is configured |
| 3 | No comments that look AI-generated | Done: all code comments and docstrings removed from backend, tests and frontend (verified: code behaviour unchanged) |
| 4 | Create sample data "streaming" from some inputs and analyse it | Done as demo traffic generator (Settings, admin). If "streaming" meant something else (for example live token-by-token typing of replies), tell me |
| 5 | Visual overlaps caused by bigger fonts must be fixed; UI perfect | Done for all pages at 4 screen sizes and both themes, checked by automated overlap detection plus screenshots. Mobile now has a menu drawer |
| 5b | Customer account showed only the chat | Fixed: signup now offers Customer / Support agent / Administrator (staff types need the access code from `.env`), so your own email can open the full website |
| 5c | Chat error `timeout of 15000ms exceeded` | Fixed: 60 s timeout with a friendly message, retrieval engine warmed up at start, slow turns are logged with a step breakdown |
| 5e | Staff signup said "no access to this server" | Fixed: codes are generated automatically, printed in the backend terminal at startup and saved in `backend/data/staff_signup_codes.json` (no `.env` needed) |
| 5f | Chatbot still not answering | Chat now shows the exact failure reason to staff; if the model is offline but the knowledge base has the answer, the bot shows the sourced documentation extract (clearly labelled) instead of nothing. A real conversational answer still needs one AI key |
| 5d | AI key hard to set up | Added Settings > AI model connection (provider, key, model, Test button) |
| 6 | Everything else the owner will add later | Open |
