# AskAU: answers from AU Bank's website that customers can verify

AskAU is a chat assistant that answers questions in English, Hindi and Hinglish using only AU Bank's public
website pages, and shows the source link with every answer. If it cannot find a reliable answer it says so.
It is a hackathon prototype (AUreka 2026, Theme 1: AI-Powered Conversational Search Assistant).

## What it does
- Crawls a set of approved AU Bank pages, splits them into passages and indexes them (PostgreSQL + pgvector).
- Finds the best passages for a question, writes a short grounded answer, then checks the answer before showing it.
- Fees and FD interest rates are copied from the saved pages by code (not written by the AI), so the numbers are exact.
- Sends balance/statement requests to secure channels, and lost-card or fraud cases to human help.
- Masks PINs, OTPs and card numbers, and blocks prompt-injection attempts.
- Voice input (browser speech recognition), suggested questions and guided help buttons.
- Admin page: sign in with a token, see crawl status and failures, and refresh content on demand.

## How it works
```
Customer -> Widget (widget.js) -> POST /api/v1/chat -> Engine
Engine: 1 Protect (mask secrets, block attacks)
        2 Understand (language, spelling, intent)
        3 Retrieve (vector search over crawled passages)
        4 Answer (fee/FD tables by code, otherwise AI model)
        5 Verify (numbers must appear in the cited source)
Crawler + indexer (pipeline/) keep the pages fresh; /admin shows status.
```

## Set up on Windows (Command Prompt)
1. Install Python 3.13, Docker Desktop and Ollama (`ollama pull qwen2.5:3b`).
2. In the project folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env
   docker compose up -d
   ```
3. Edit `.env`: set `ADMIN_TOKEN` to a long random value (`python -c "import secrets; print(secrets.token_urlsafe(24))"`).
   Never commit `.env`.
4. Build the content:
   ```
   python -m pipeline.init_db
   python -m pipeline.crawl
   python -m pipeline.index
   python -m pipeline.load_fees --replace
   ```
5. Start the server and open http://localhost:8000
   ```
   python -m uvicorn server.main:app --port 8000
   ```
   Admin page: http://localhost:8000/admin.html (sign in with `ADMIN_TOKEN`). Interactive API docs: http://localhost:8000/docs

## Add the widget to any website
One line, before `</body>`:
```html
<script src="https://YOUR-SERVER/widget.js"
        data-api="https://YOUR-SERVER/api/v1/chat"
        data-color="#1e3a5f" data-position="right" data-title="AskAU"></script>
```
Settings: `data-api` (chat endpoint), `data-color` (brand colour), `data-position` (`left` or `right`),
`data-title`. The widget is one file (about 16 KB), lives in a Shadow DOM so it cannot break the host page's styles,
and puts all server text on the page as plain text (never as HTML). Set `ALLOWED_ORIGINS` in `.env` to the site that embeds it.

## API (version 1)
| Method and path | Purpose |
|---|---|
| `POST /api/v1/chat` | Body `{"session_id": "8-64 chars", "message": "1-500 chars"}`. Returns answer, status, sources, badge, language, suggested follow-ups. |
| `GET /health` | Server is up. |
| `GET /api/v1/admin/status` | Crawl status, failures, stale pages. Header `X-Admin-Token`. |
| `POST /api/v1/admin/crawl` | Start a content refresh now. Header `X-Admin-Token`. |

Response `status` is one of `answered`, `not_found`, `secure_channel`, `human_handoff`, `blocked`, `error`.
Full details: `docs/CONTRACT.md`. Limits: about 20 messages per minute per visitor (HTTP 429 after that).

## Keeping content fresh
- On demand: the "Refresh content now" button on the admin page.
- Every 24 hours (Windows Task Scheduler, runs 03:00 while the computer is on):
  ```
  schtasks /create /tn "AskAU refresh" /sc daily /st 03:00 /tr "cmd /c cd /d C:\project\askau && .venv\Scripts\python.exe -m pipeline.refresh" /f
  ```
- The crawler waits 1 second between pages, obeys robots.txt and only fetches approved pages.

## Versions and rollback
- API paths are versioned (`/api/v1`). A breaking change would be released as `/api/v2` while v1 keeps working.
- Releases are git tags (for example `v1.0`). To roll back: `git checkout v1.0`, restart the server.
- The widget is one file; keep the previous copy as `widget.v1.js` so a site can pin an older version.

## Measuring quality (run these yourself)
```
python -m scripts.search_eval        # right page in the top 5 (15 questions, 3 languages)
python -m scripts.fee_eval           # fee answers from the verified table
python -m scripts.safety_eval        # attacks, out-of-scope, secure-channel and human-help routing
python scripts\scenario_check.py     # the suggested scenarios; saves every answer for review
python scripts\security_check.py     # API protection checks; saves docs\security_check_results.md
python scripts\load_test.py          # light concurrent-user test on your own server
```
Results are saved in `docs/`. Known limits are in the `LIMITATIONS.md`.

## Configuration
Settings come from `.env` (see `.env.example`): database URL, AI provider (`ollama`, `openai` or `bedrock`),
model names and keys, `ADMIN_TOKEN`, `ALLOWED_ORIGINS`. Switching AI provider needs no code change.
