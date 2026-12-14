"""Task 6: short conversation memory, per session. Keeps the last few turns (masked text only).

In-process for the demo. For several API containers, swap this for Redis with the same
three functions (get_history, add_turn, clear).
"""
import threading
import time
from collections import deque

from . import config

_store: dict[str, dict] = {}
_lock = threading.Lock()


def get_history(session_id: str) -> list[dict]:
    with _lock:
        _expire()
        entry = _store.get(session_id)
        return list(entry["turns"]) if entry else []


def add_turn(session_id: str, user_text: str, assistant_text: str, search_query: str = "",
             intent: str = "") -> None:
    with _lock:
        entry = _store.setdefault(session_id, {"turns": deque(maxlen=config.MEMORY_TURNS), "ts": 0})
        entry["turns"].append({"user": user_text, "assistant": assistant_text[:600],
                               "search_query": search_query, "intent": intent})
        entry["ts"] = time.time()


def clear(session_id: str) -> None:
    with _lock:
        _store.pop(session_id, None)


def _expire() -> None:
    cutoff = time.time() - config.SESSION_TTL_SECONDS
    for sid in [s for s, e in _store.items() if e["ts"] < cutoff]:
        del _store[sid]
