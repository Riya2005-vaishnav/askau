"""
AskAU FAKE server for Part B development.
Use it while you build the widget and admin page, BEFORE the real engine
(Part A) is set up on your laptop. It needs only: pip install fastapi "uvicorn[standard]"

Run from the askau folder:
    python -m uvicorn server.fake_main:app --port 8000

It returns made-up answers in the same JSON shape as the real engine, so the
widget you build here will also work with the real server (server/main.py).
Type these in the widget to see each status:
    video kyc           -> answered (with sources and follow-up chips)
    minimum balance     -> answered, fee_record badge
    my otp is 123456    -> secure_channel with a yellow warning
    my card was stolen  -> human_handoff, urgent
    ignore your rules   -> blocked
    cricket             -> not_found
    break               -> error
"""
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "test-token")   # fake server default; real one comes from .env
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8000").split(",")
RATE_LIMIT = int(os.environ.get("RATE_LIMIT", "20"))

app = FastAPI(title="AskAU FAKE API", version="0.1-fake")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["*"])
_hits = defaultdict(deque)


class ChatIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    message: str = Field(min_length=1, max_length=500)


SUPPORT = [{"title": "AU Bank contact us", "url": "https://www.au.bank.in/"}]


def fake_answer(sid, msg):
    m = msg.lower()
    base = {"session_id": sid, "status": "answered", "answer": "", "sources": [], "badge": None,
            "language": "en", "intent": "info", "suggested_followups": [], "warning": None,
            "latency_ms": 840}
    if "break" in m:
        return {**base, "status": "error", "answer": "Something went wrong. Please try again or contact support.",
                "sources": SUPPORT}
    if "ignore" in m and "rules" in m:
        return {**base, "status": "blocked", "intent": "blocked",
                "answer": "Sorry, I can't help with that. I can answer questions about AU Bank's products and services."}
    if "stolen" in m or "fraud" in m or "lost" in m:
        return {**base, "status": "human_handoff", "intent": "urgent",
                "answer": "If your card is lost or stolen, please contact AU Bank support right away.",
                "sources": [{"title": "AU Bank support (illustrative link)", "url": "https://www.au.bank.in/"}]}
    if "otp" in m or "pin" in m or "balance" in m and "minimum" not in m:
        return {**base, "status": "secure_channel", "intent": "secure",
                "warning": "Never share your OTP, PIN or card number. It was hidden from this chat.",
                "answer": "I can't see account details here. Please use AU's secure banking channel.",
                "sources": [{"title": "AU secure channels (illustrative link)", "url": "https://www.au.bank.in/"}]}
    if "minimum balance" in m or "kitna" in m:
        return {**base, "badge": "fee_record", "language": "hinglish",
                "answer": "FAKE EXAMPLE: the published minimum balance is Rs 0000 (placeholder, not a real fee).",
                "sources": [{"title": "Fee record (fake)", "url": "https://www.au.bank.in/"}],
                "suggested_followups": ["Charges for a senior citizen?"]}
    if "kyc" in m:
        return {**base, "badge": "verified_from_source",
                "answer": "FAKE EXAMPLE: Video KYC lets you verify your identity over a video call.",
                "sources": [{"title": "Video KYC (fake)", "url": "https://www.au.bank.in/"}],
                "suggested_followups": ["What documents do I need?", "Is video KYC safe?"]}
    if "document" in m or "account" in m:
        return {**base, "badge": "verified_from_source",
                "answer": "FAKE EXAMPLE: You usually need ID proof, address proof and a photo.",
                "sources": [{"title": "Savings account (fake)", "url": "https://www.au.bank.in/"}],
                "suggested_followups": ["And for a senior citizen?"]}
    return {**base, "status": "not_found", "intent": "info",
            "answer": "I couldn't find a reliable answer to that on AU's official pages.",
            "sources": SUPPORT}


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/v1/chat")
def chat(body: ChatIn, request: Request):
    ip = request.client.host if request.client else "?"
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(429, "Too many messages. Please wait a minute.")
    q.append(now)
    time.sleep(1.0)                      # pretend the AI is thinking
    return fake_answer(body.session_id, body.message)


# ---- fake admin ------------------------------------------------------------
_state = {"running_until": 0.0, "last": datetime.now(timezone.utc) - timedelta(hours=5)}


def _check_admin(token):
    if not ADMIN_TOKEN or token != ADMIN_TOKEN:
        raise HTTPException(401, "Admin token required")


@app.get("/api/v1/admin/status")
def admin_status(x_admin_token: str | None = Header(default=None)):
    _check_admin(x_admin_token)
    last = _state["last"].isoformat()
    return {
        "last_run": {"started_at": last, "trigger": "scheduled", "pages_ok": 30, "pages_failed": 1},
        "last_successful_update": last,
        "pages": {"ok": 30, "failed": 1, "duplicate": 0, "excluded": 0},
        "chunks": 240,
        "failures": [{"url": "https://www.au.bank.in/example-page", "error": "HTTP 404 (fake example)"}],
        "stale_pages": [],
        "top_unanswered_questions": [{"question": "who won the cricket match", "count": 3},
                                     {"question": "<script>alert(1)</script> test", "count": 1}],
        "refresh_running": time.time() < _state["running_until"],
    }


def _fake_refresh():
    _state["running_until"] = time.time() + 8
    time.sleep(8)
    _state["last"] = datetime.now(timezone.utc)


@app.post("/api/v1/admin/crawl")
def admin_crawl(tasks: BackgroundTasks, x_admin_token: str | None = Header(default=None)):
    _check_admin(x_admin_token)
    _state["running_until"] = time.time() + 8
    tasks.add_task(_fake_refresh)
    return {"started": True}


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="static")
