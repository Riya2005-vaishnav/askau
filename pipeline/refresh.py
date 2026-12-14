"""Refresh = crawl + index. Used by the admin "Refresh now" button and the 24-hour job.

    python -m pipeline.refresh      # run once (put this in a daily cron / scheduled task)

For Person B's admin endpoints:
    from pipeline.refresh import run_refresh, get_status
    POST /api/v1/admin/crawl  -> run run_refresh("admin") in a background task
    GET  /api/v1/admin/status -> return get_status()
"""
import json
import sys
import threading

from api.engine.db import connect, dict_cursor
from pipeline.crawl import read_seeds, run_crawl
from pipeline.index import run_index
from api.engine import config

_running = threading.Lock()
STALE_HOURS = 48


def run_refresh(trigger: str = "manual") -> dict:
    """Crawls the seed list again and re-indexes only changed pages. One at a time."""
    if not _running.acquire(blocking=False):
        return {"started": False, "reason": "a refresh is already running"}
    try:
        urls = read_seeds(config.ROOT / "pipeline" / "seeds.txt")
        with connect() as conn, conn.cursor() as cur:   # also re-check every page we already know
            cur.execute("SELECT url FROM web_pages WHERE status <> 'excluded'")
            urls += [r[0] for r in cur.fetchall()]
        crawl = run_crawl(urls, trigger=trigger, verbose=False)
        index = run_index(verbose=False)
        from api.engine import cache
        cache.clear()   # never serve a stored answer from pages that just changed
        return {"started": True, "crawl": crawl, "index": index}
    finally:
        _running.release()


def get_status() -> dict:
    with connect() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 1")
        last_run = cur.fetchone()
        cur.execute("SELECT max(finished_at) AS t FROM crawl_runs WHERE status = 'done'")
        last_success = cur.fetchone()["t"]
        cur.execute("SELECT status, count(*) AS n FROM web_pages GROUP BY status")
        pages = {r["status"]: r["n"] for r in cur.fetchall()}
        cur.execute("SELECT count(*) AS n FROM content_chunks")
        chunks = cur.fetchone()["n"]
        cur.execute("SELECT url, error, last_crawled FROM web_pages WHERE status = 'failed' ORDER BY last_crawled DESC LIMIT 20")
        failures = cur.fetchall()
        cur.execute(f"""SELECT url, last_ok FROM web_pages
                        WHERE status IN ('ok','failed') AND (last_ok IS NULL OR last_ok < now() - interval '{STALE_HOURS} hours')""")
        stale = cur.fetchall()
        cur.execute("""SELECT masked_question, count(*) AS n FROM query_logs WHERE status = 'not_found'
                       AND ts > now() - interval '7 days' GROUP BY masked_question ORDER BY n DESC LIMIT 10""")
        unanswered = cur.fetchall()   # Insight360: what customers could not find
    return {"refresh_running": _running.locked(), "last_run": last_run, "last_successful_update": last_success,
            "pages": pages, "chunks": chunks, "failures": failures, "stale_pages": stale,
            "top_unanswered_questions": unanswered}


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(run_refresh("schedule"), indent=2, default=str))
    print(json.dumps(get_status(), indent=2, default=str)[:3000])
