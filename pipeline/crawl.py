"""Task 1: collect AU pages into the web_pages table.

    python -m pipeline.crawl                         # crawl pipeline/seeds.txt
    python -m pipeline.crawl --sitemap --include savings-account --include interest-rates --limit 80
    python -m pipeline.crawl --url https://www.au.bank.in/support/contact-us

What it handles:
  * robots.txt and an allow-list of hosts / exclusion patterns (config.py)
  * redirects (stores final_url; a redirect to a page we already have is marked duplicate)
  * duplicates by content fingerprint (sha256 of the cleaned text)
  * HTML and PDF
  * change detection: last_changed only moves when the text really changed, so the
    indexer re-embeds only changed pages
"""
import argparse
import hashlib
import io
import re
import sys
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

from api.engine import config
from api.engine.db import connect, dict_cursor

USER_AGENT = "Mozilla/5.0 (compatible; AskAU-hackathon-crawler/0.1)"
SITEMAP_URL = "https://www.au.bank.in/sitemap.xml"
DELAY_SECONDS = 1.0           # be polite to the bank's website
TIMEOUT = 25
MIN_TEXT_CHARS = 200          # less than this = probably an empty shell page

session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"})
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


# ---------------------------------------------------------------- URL rules
def normalise_url(url: str) -> str:
    url, _ = urldefrag(url.strip())
    return url.rstrip("/") if urlparse(url).path not in ("", "/") else url


def is_allowed(url: str) -> tuple[bool, str]:
    host = urlparse(url).netloc.lower()
    if host not in config.ALLOWED_HOSTS:
        return False, f"host {host} not allowed"
    for pattern in config.EXCLUDE_PATTERNS:
        if re.search(pattern, url, re.IGNORECASE):
            return False, f"excluded by pattern {pattern}"
    rp = _robots.get(host)
    if rp is None:
        # Fetch robots.txt with our own session: Python's built-in reader uses a default
        # user agent that the bank's firewall refuses, and it then treats 403 as "block all".
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = session.get(f"https://{host}/robots.txt", timeout=TIMEOUT)
            if r.status_code == 200:
                rp.parse(r.text.splitlines())
            elif r.status_code >= 500:
                rp.disallow_all = True      # server trouble: be safe and skip
            else:
                rp.allow_all = True         # no robots.txt: everything allowed
        except Exception:
            rp.disallow_all = True
        _robots[host] = rp
    if not rp.can_fetch(USER_AGENT, url):
        return False, "blocked by robots.txt"
    return True, ""


# ---------------------------------------------------------------- text extraction
NOISE_TAGS = ["script", "style", "noscript", "svg", "iframe", "form", "header", "footer", "nav", "button"]
NOISE_CLASS = re.compile(r"cookie|breadcrumb|navbar|menu|footer|header|modal|popup|share|social", re.I)


def extract_html(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.get_text(" ", strip=True) if soup.title else "") or ""
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        title = h1.get_text(" ", strip=True)

    for tag in soup(NOISE_TAGS):
        tag.decompose()
    for tag in soup.find_all(class_=NOISE_CLASS):
        tag.decompose()

    root = soup.find("main") or soup.body or soup
    # Keep structure: headings become "## heading" lines, table rows become "a | b | c".
    for h in root.find_all(["h1", "h2", "h3", "h4"]):
        h.replace_with(f"\n## {h.get_text(' ', strip=True)}\n")
    for tr in root.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        tr.replace_with("\n" + " | ".join(c for c in cells if c) + "\n")
    for li in root.find_all("li"):
        li.insert(0, "\n- ")

    return title, clean_text(root.get_text("\n"))


def extract_pdf(data: bytes) -> tuple[str, str]:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    pages = [(p.extract_text() or "") for p in reader.pages]
    title = (reader.metadata.title if reader.metadata and reader.metadata.title else "") or ""
    return title, clean_text("\n".join(pages))


def clean_text(text: str) -> str:
    lines, seen_prev = [], None
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if not line or line in ("-", "|") or line == seen_prev:
            continue
        lines.append(line)
        seen_prev = line
    # join "- " bullets that lost their text onto one line
    out = "\n".join(lines)
    out = re.sub(r"\n- \n", "\n- ", out)
    return out.strip()


def fingerprint(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text.lower()).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- fetching
def fetch(url: str) -> dict:
    """Returns a dict describing the result; never raises."""
    last_error = ""
    for attempt in range(3):
        try:
            resp = session.get(url, timeout=TIMEOUT, allow_redirects=True)
            final = normalise_url(resp.url)
            ctype = resp.headers.get("Content-Type", "").lower()
            if resp.status_code != 200:
                last_error = f"HTTP {resp.status_code}"
                if resp.status_code in (403, 404, 410):
                    break
                time.sleep(2 * (attempt + 1))
                continue
            if "pdf" in ctype or final.lower().endswith(".pdf"):
                title, text = extract_pdf(resp.content)
                kind = "pdf"
            else:
                title, text = extract_html(resp.text)
                kind = "html"
            if "Just a moment" in title or "cf-challenge" in resp.text[:5000]:
                return {"ok": False, "http": resp.status_code, "error": "bot challenge page", "final_url": final}
            if len(text) < MIN_TEXT_CHARS:
                return {"ok": False, "http": resp.status_code, "final_url": final,
                        "error": f"too little text ({len(text)} chars)"}
            return {"ok": True, "http": resp.status_code, "final_url": final,
                    "title": title[:300], "text": text, "kind": kind}
        except Exception as exc:  # network errors, parse errors
            last_error = f"{type(exc).__name__}: {exc}"[:500]
            time.sleep(2 * (attempt + 1))
    return {"ok": False, "http": None, "error": last_error or "unknown error", "final_url": url}


# ---------------------------------------------------------------- saving
def save_result(cur, url: str, res: dict, stats: dict) -> str:
    now = datetime.now(timezone.utc)
    cur.execute("SELECT id, content_hash FROM web_pages WHERE url = %s", (url,))
    row = cur.fetchone()
    if row is None:
        cur.execute("INSERT INTO web_pages (url) VALUES (%s) RETURNING id, content_hash", (url,))
        row = cur.fetchone()
    page_id, old_hash = row["id"], row["content_hash"]

    if not res["ok"]:
        # Keep the last good text (and its chunks) so a temporary failure does not erase knowledge.
        cur.execute("""UPDATE web_pages SET status='failed', http_status=%s, error=%s, last_crawled=%s
                       WHERE id=%s""", (res.get("http"), res["error"], now, page_id))
        stats["failed"] += 1
        return "failed"

    new_hash = fingerprint(res["text"])
    final_url = res["final_url"]

    # Duplicate: same text already stored under another URL, or redirected to another stored URL.
    cur.execute("""SELECT id FROM web_pages
                   WHERE id <> %s AND status = 'ok' AND (content_hash = %s OR url = %s OR final_url = %s)
                   ORDER BY id LIMIT 1""", (page_id, new_hash, final_url, final_url))
    dup = cur.fetchone()
    if dup:
        cur.execute("""UPDATE web_pages SET status='duplicate', duplicate_of=%s, final_url=%s,
                       http_status=%s, error=NULL, last_crawled=%s, content_hash=%s WHERE id=%s""",
                    (dup["id"], final_url, res["http"], now, new_hash, page_id))
        cur.execute("DELETE FROM content_chunks WHERE page_id=%s", (page_id,))
        stats["duplicate"] += 1
        return "duplicate"

    changed = new_hash != old_hash
    cur.execute("""UPDATE web_pages SET status='ok', final_url=%s, title=%s, content_type=%s,
                   http_status=%s, error=NULL, content_text=%s, content_hash=%s, duplicate_of=NULL,
                   last_crawled=%s, last_ok=%s,
                   last_changed = CASE WHEN %s THEN %s ELSE last_changed END
                   WHERE id=%s""",
                (final_url, res["title"], res["kind"], res["http"], res["text"], new_hash,
                 now, now, changed, now, page_id))
    stats["ok"] += 1
    if changed:
        stats["changed"] += 1
    return "ok (changed)" if changed else "ok (unchanged)"


# ---------------------------------------------------------------- URL sources
def read_seeds(path) -> list[str]:
    urls = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(normalise_url(line))
    return urls


def read_sitemap(url: str = SITEMAP_URL) -> list[str]:
    resp = session.get(url, timeout=TIMEOUT)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    for sub in root.findall("sm:sitemap/sm:loc", ns):          # sitemap index
        urls.extend(read_sitemap(sub.text.strip()))
    for loc in root.findall("sm:url/sm:loc", ns):
        urls.append(normalise_url(loc.text))
    return urls


# ---------------------------------------------------------------- main
def run_crawl(urls: list[str], trigger: str = "manual", verbose: bool = True) -> dict:
    urls = list(dict.fromkeys(urls))  # de-duplicate, keep order
    stats = {"pages_total": len(urls), "ok": 0, "failed": 0, "duplicate": 0, "excluded": 0, "changed": 0}
    with connect() as conn, dict_cursor(conn) as cur:
        cur.execute("INSERT INTO crawl_runs (trigger) VALUES (%s) RETURNING id", (trigger,))
        run_id = cur.fetchone()["id"]
    try:
        for i, url in enumerate(urls, 1):
            allowed, why = is_allowed(url)
            if not allowed:
                with connect() as conn, dict_cursor(conn) as cur:
                    cur.execute("""INSERT INTO web_pages (url, status, error, last_crawled)
                                   VALUES (%s, 'excluded', %s, now())
                                   ON CONFLICT (url) DO UPDATE SET status='excluded', error=EXCLUDED.error,
                                   last_crawled=now()""", (url, why))
                stats["excluded"] += 1
                if verbose:
                    print(f"[{i}/{len(urls)}] excluded  {url}  ({why})")
                continue
            res = fetch(url)
            with connect() as conn, dict_cursor(conn) as cur:
                outcome = save_result(cur, url, res, stats)
            if verbose:
                extra = res.get("error") or f"{len(res.get('text', ''))} chars"
                print(f"[{i}/{len(urls)}] {outcome:<15} {url}  ({extra})")
            time.sleep(DELAY_SECONDS)
        status = "done"
    except Exception as exc:
        status = "failed"
        stats["notes"] = str(exc)[:500]
        raise
    finally:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE crawl_runs SET finished_at=now(), status=%s, pages_total=%s, ok=%s,
                           failed=%s, duplicate=%s, excluded=%s, changed=%s, notes=%s WHERE id=%s""",
                        (status, stats["pages_total"], stats["ok"], stats["failed"], stats["duplicate"],
                         stats["excluded"], stats["changed"], stats.get("notes"), run_id))
    stats["run_id"] = run_id
    return stats


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Crawl AU Bank pages into web_pages")
    ap.add_argument("--seeds", default=str(config.ROOT / "pipeline" / "seeds.txt"))
    ap.add_argument("--sitemap", action="store_true", help="also take URLs from the sitemap")
    ap.add_argument("--include", action="append", default=[], help="sitemap URL must contain this (repeatable)")
    ap.add_argument("--limit", type=int, default=0, help="max sitemap URLs to add")
    ap.add_argument("--url", action="append", default=[], help="crawl just this URL (repeatable)")
    args = ap.parse_args()

    if args.url:
        urls = [normalise_url(u) for u in args.url]
    else:
        urls = read_seeds(args.seeds)
        if args.sitemap:
            extra = read_sitemap()
            if args.include:
                extra = [u for u in extra if any(k in u for k in args.include)]
            if args.limit:
                extra = extra[:args.limit]
            urls += extra
    print(f"Crawling {len(urls)} URLs ...")
    stats = run_crawl(urls)
    print("\nSummary:", stats)


if __name__ == "__main__":
    main()
