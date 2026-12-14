# AskAU engine contract (Person A → Person B)

## The function

```python
from api.engine import answer_question, warmup

warmup()                                   # once, at server start (loads the embedding model)
result = answer_question(session_id, message)
```

- `session_id`: any string that stays the same for one chat (the widget makes a UUID). It is used for follow-up memory.
- `message`: the customer's text, up to 500 characters (longer input is cut).
- The function is **synchronous**. In FastAPI, declare the endpoint with plain `def` (not `async def`) and FastAPI runs it in a thread pool, so several users are served at once.
- It never raises an exception. On an internal error it returns `status: "error"`.

## The JSON it returns

```json
{
  "session_id": "4f1c…",
  "status": "answered",
  "answer": "You need your PAN and Aadhaar …",
  "sources": [{"title": "AU Savings Account", "url": "https://www.au.bank.in/personal-banking/savings-account"}],
  "badge": "verified_from_source",
  "language": "en",
  "intent": "info",
  "suggested_followups": ["What is video KYC?"],
  "warning": null,
  "latency_ms": 840,
  "debug": {"search_query": "…", "top_similarity": 0.91}
}
```

| `status` | What the widget shows |
|---|---|
| `answered` | The answer, the source links, and the badge |
| `not_found` | "Couldn't find it" message plus the official link(s) in `sources` |
| `secure_channel` | Secure-banking message plus links (balance guide, contact us). Nothing is collected. |
| `human_handoff` | Support or urgent-fraud message plus links. `intent: "urgent"` means fraud, lost card etc. Show it prominently. |
| `blocked` | Refused prompt trick. Show the polite refusal. |
| `error` | Generic error plus support link |

| `badge` | Label to show |
|---|---|
| `verified_from_source` | "Verified from source" |
| `fee_record` | "Looked up from fee record" |
| `extract_only` | "Quoted from page" (no AI model configured) |
| `conflict` | "Sources disagree" |
| `null` | no badge |

`warning`: when it isn't null, show it above the answer (the customer typed an OTP, PIN, card number and so on, and it was hidden).
`language`: `en`, `hinglish` or `hi`. The answer is already in that language.
`debug`: for the admin page and logs only. Don't show it to customers.

## Admin helpers

```python
from pipeline.refresh import run_refresh, get_status
# POST /api/v1/admin/crawl  -> BackgroundTasks.add_task(run_refresh, "admin")
# GET  /api/v1/admin/status -> get_status()   (last run, last success, page counts, failures, stale pages, top unanswered)
```

## AI model setting (for Person B)
- Development: `LLM_PROVIDER=ollama` (free local model qwen2.5:3b, about 8-30 s per new answer on a laptop CPU).
  Repeated questions come from the `answer_cache` table instantly (`debug.cached` is true).
  Call `warmup()` once when the server starts; run `python -m scripts.prefill_cache` before a demo.
  Fee answers, refusals and greetings skip the model and return in under 1 s.
- Deployment: `LLM_PROVIDER=bedrock` with an SSO profile; nothing else changes.
- Set your HTTP client timeout to at least 120 s while on Ollama, and show a "thinking..." state in the widget.
