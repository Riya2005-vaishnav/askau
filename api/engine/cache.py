"""Instant answers for repeated questions, stored in Postgres (table answer_cache).

On a laptop CPU the AI model needs 10-20 s per answer, and many customers ask the same things
("documents to open a savings account?"). A question that is not a follow-up and whose wording,
after normalising, matches a stored answer gets that answer at once. Stored in the database, so it
survives restarts and is shared by the terminal tools and Person B's API server.
Follow-ups are never cached: their meaning depends on the conversation.
pipeline/refresh.py empties the table after every content refresh, so an answer never outlives the
pages it came from. Fill it in advance with:  python -m scripts.prefill_cache
"""
import json
import re

from . import config
from .db import connect


def _key(normalised: str, lang: str) -> str:
    return lang + ":" + " ".join(re.findall(r"[^\W_]+", normalised.lower()))


def get(normalised: str, lang: str) -> dict | None:
    if config.ANSWER_CACHE_SECONDS <= 0:
        return None
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE answer_cache SET hits = hits + 1
                           WHERE cache_key = %s AND created_at > now() - make_interval(secs => %s)
                           RETURNING response""", (_key(normalised, lang), config.ANSWER_CACHE_SECONDS))
            row = cur.fetchone()
        return row[0] if row else None
    except Exception:
        return None          # the cache is an extra: never let it break an answer


def put(normalised: str, lang: str, resp: dict) -> None:
    if config.ANSWER_CACHE_SECONDS <= 0 or resp.get("status") != "answered":
        return
    stored = {k: v for k, v in resp.items() if k not in ("session_id", "warning", "latency_ms")}
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO answer_cache (cache_key, response) VALUES (%s, %s)
                           ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response,
                           created_at = now(), hits = 0""",
                        (_key(normalised, lang), json.dumps(stored, ensure_ascii=False, default=str)))
    except Exception:
        pass


def clear() -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM answer_cache")
