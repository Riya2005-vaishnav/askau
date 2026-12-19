"""AskAU API server (Part B). Run from the askau folder:
    uvicorn server.main:app --port 8000
"""
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.engine import answer_question, config, warmup  # importing config loads .env
from pipeline.refresh import get_status, run_refresh

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")          # set in .env, never in code
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8000").split(",")


@asynccontextmanager
async def lifespan(app):
    warmup()                     # loads the search and AI models once, before the first customer
    yield

RATE_LIMIT = int(os.environ.get("RATE_LIMIT", "20"))     # messages per minute per visitor
app = FastAPI(title="AskAU API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["*"])
_hits: dict[str, deque] = defaultdict(deque)


class ChatIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    message: str = Field(min_length=1, max_length=500)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/v1/chat")
def chat(body: ChatIn, request: Request):   # plain def: FastAPI runs it in a thread pool
    ip = request.client.host if request.client else "?"
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(429, "Too many messages. Please wait a minute.")
    q.append(now)
    result = answer_question(body.session_id, body.message)
    result.pop("debug", None)    # debug is for admins only, never for customers
    return result


def _check_admin(token: str | None):
    if not ADMIN_TOKEN or token != ADMIN_TOKEN:
        raise HTTPException(401, "Admin token required")


@app.get("/api/v1/admin/status")
def admin_status(x_admin_token: str | None = Header(default=None)):
    _check_admin(x_admin_token)
    return get_status()


@app.post("/api/v1/admin/crawl")
def admin_crawl(tasks: BackgroundTasks, x_admin_token: str | None = Header(default=None)):
    _check_admin(x_admin_token)
    tasks.add_task(run_refresh, "admin")
    return {"started": True}


# The widget's files (server/static/index.html, widget.js) at http://localhost:8000/
app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True),
          name="static")
