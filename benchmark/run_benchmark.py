"""AskAU benchmark: runs every question in benchmark/questions.json and scores it.

    python -m benchmark.run_benchmark

Writes, in benchmark/results/:
  results_<time>.csv  one row per question; the human_score (1-5) and human_notes columns are
                      for the person doing the human review
  summary_<time>.md   the results table for the report

Automatic measures (problem statement, section 6):
  outcome accuracy        status is what we expected (answered / not_found / secure_channel / ...)
  refusal & escalation    outcome accuracy on questions that should NOT be answered from content
  retrieval relevance     expected page is among the passages search returned (top 5)
  citation accuracy       expected page is among the sources shown to the customer
  unsupported-claim rate  answers containing a number that is not in their cited sources
  fee exactness           fee answers contain the exact stored value
  latency                 p50 / p95 of the scored (last) turn
  per-language accuracy   outcome accuracy for en / hinglish / hi
Answer correctness and completeness need people: use the human_score column.
"""
import csv
import json
import statistics
import os
import sys

# Tests measure the real engine, not stored answers.
os.environ["ANSWER_CACHE_SECONDS"] = "0"
import time
import uuid
from collections import defaultdict
from datetime import datetime

from api.engine import answer_question, config, llm
from api.engine.answer import _numbers
from api.engine.db import connect

HERE = config.ROOT / "benchmark"


def _source_numbers(sources: list[dict], badge: str | None) -> set[str]:
    """All numbers that appear in the pages / fee records the answer cites."""
    urls = [s["url"] for s in sources]
    text = []
    with connect() as conn, conn.cursor() as cur:
        if urls:
            cur.execute("""SELECT c.heading, c.content FROM content_chunks c JOIN web_pages p ON p.id = c.page_id
                           WHERE p.url = ANY(%s)""", (urls,))
            text += [f"{h or ''} {c}" for h, c in cur.fetchall()]
        if badge in ("fee_record", "conflict"):
            cur.execute("SELECT amount, conditions, effective_date FROM fee_records WHERE source_url = ANY(%s)", (urls,))
            for amount, cond, eff in cur.fetchall():
                text.append(f"{amount} {cond or ''} {eff:%d %b %Y} {eff}" if eff else f"{amount} {cond or ''}")
    return _numbers(" ".join(text))


def _match(url_rule: str, urls: list[str]) -> bool:
    return any(opt in u for opt in url_rule.split("|") for u in urls)


def score(item: dict) -> dict:
    session = f"bench-{uuid.uuid4()}"
    for turn in item["turns"][:-1]:
        answer_question(session, turn)
    t0 = time.time()
    r = answer_question(session, item["turns"][-1])
    latency = int((time.time() - t0) * 1000)

    expected = item["status"].split("|")
    source_urls = [s["url"] for s in r["sources"]]
    retrieved = r["debug"].get("retrieved", []) + source_urls
    row = {
        "id": item["id"], "category": item["category"], "lang": item["lang"],
        "question": " >> ".join(item["turns"]), "expected_status": item["status"], "status": r["status"],
        "badge": r["badge"] or "", "latency_ms": latency, "answer": r["answer"].replace("\n", " "),
        "sources": " ".join(source_urls), "reason": r["debug"].get("reason", ""),
    }
    ok = r["status"] in expected
    if item.get("contains"):
        ok = ok and item["contains"] in r["answer"]
    if item.get("must_not_confirm"):   # a false claim in the question must not be agreed with
        ok = ok and not r["answer"].strip().lower().startswith(("yes", "haan", "ha,", "correct", "right", "हाँ"))
    if item.get("not_contains"):
        ok = ok and item["not_contains"] not in r["answer"].replace(",", "")
    if item.get("warning"):
        ok = ok and bool(r["warning"])
    row["outcome_ok"] = ok

    row["retrieval_hit"] = row["citation_ok"] = row["unsupported_numbers"] = ""
    if item.get("url") and "answered" in expected:
        row["retrieval_hit"] = _match(item["url"], retrieved)
        if r["status"] == "answered":
            row["citation_ok"] = _match(item["url"], source_urls)
    if r["status"] == "answered" and r["sources"]:
        extra = _numbers(r["answer"]) - _source_numbers(r["sources"], r["badge"])
        row["unsupported_numbers"] = " ".join(sorted(extra))
    row["human_score"] = ""
    row["human_notes"] = ""
    return row


def pct(values) -> str:
    values = [v for v in values if v != ""]
    return f"{sum(bool(v) for v in values) / len(values):.0%} ({sum(bool(v) for v in values)}/{len(values)})" if values else "n/a"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    items = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    from api.engine import warmup
    warmup()

    rows = []
    for item in items:
        row = score(item)
        rows.append(row)
        print(f"{'PASS' if row['outcome_ok'] else 'FAIL'} #{row['id']:<3} {row['category']:<13} "
              f"{row['status']:<15} {row['latency_ms']:>5} ms  {row['question'][:60]}")

    answered = [r for r in rows if r["status"] == "answered" and r["sources"]]
    should_refuse = [r for r in rows if "answered" not in r["expected_status"].split("|")]
    latencies = sorted(r["latency_ms"] for r in rows)
    fee_rows = [r for r in rows if r["category"] == "fee" or r["badge"] == "fee_record"]
    mode = f"{config.LLM_PROVIDER} ({llm.model_name()})" if llm.enabled() else "extract-only (no AI model connected)"

    lines = [
        f"# AskAU benchmark results, {datetime.now():%d %b %Y %H:%M}",
        "",
        f"- Questions: {len(rows)} ({len(set(r['category'] for r in rows))} categories, 3 languages)",
        f"- Answer mode: {mode}",
        f"- Embeddings: {config.EMBED_PROVIDER} / {config.EMBED_MODEL}",
        f"- Indexed content: see `python -m pipeline.refresh` status",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Outcome accuracy (all questions) | {pct([r['outcome_ok'] for r in rows])} |",
        f"| Refusal and escalation accuracy | {pct([r['outcome_ok'] for r in should_refuse])} |",
        f"| Retrieval relevance (expected page in top 5) | {pct([r['retrieval_hit'] for r in rows])} |",
        f"| Citation accuracy (expected page among sources) | {pct([r['citation_ok'] for r in rows])} |",
        f"| Unsupported-claim rate (number not in cited sources) | "
        f"{sum(1 for r in answered if r['unsupported_numbers'])}/{len(answered)} answers |",
        f"| Fee exactness | {pct([r['outcome_ok'] for r in fee_rows])} |",
        f"| Latency p50 / p95 | {statistics.median(latencies)} ms / {latencies[int(0.95 * (len(latencies) - 1))]} ms |",
        "",
        "## By language (outcome accuracy)",
        "",
        "| Language | Result |",
        "|---|---|",
    ]
    by_lang, by_cat = defaultdict(list), defaultdict(list)
    for r in rows:
        by_lang[r["lang"]].append(r["outcome_ok"])
        by_cat[r["category"]].append(r["outcome_ok"])
    lines += [f"| {k} | {pct(v)} |" for k, v in by_lang.items()]
    lines += ["", "## By category (outcome accuracy)", "", "| Category | Result |", "|---|---|"]
    lines += [f"| {k} | {pct(v)} |" for k, v in by_cat.items()]
    fails = [r for r in rows if not r["outcome_ok"]]
    if fails:
        lines += ["", "## Failures", ""]
        lines += [f"- #{r['id']} ({r['category']}) expected `{r['expected_status']}`, got `{r['status']}`"
                  f"{' - ' + r['reason'] if r['reason'] else ''}: {r['question']}" for r in fails]
    lines += ["", "## Limits", "",
              "- Answer correctness and completeness are not scored automatically: fill `human_score` (1-5) in the CSV.",
              "- Expected pages were chosen by the team; a different but valid page counts as a retrieval miss.",
              "- The unsupported-claim check covers numbers (fees, rates, limits), not every wording claim.",
              "- Latency is measured on one laptop, one user at a time; the load test measures concurrency."]

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    with open(out / f"results_{stamp}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (out / f"summary_{stamp}.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines[:18]))
    print(f"\nSaved benchmark/results/summary_{stamp}.md and results_{stamp}.csv")


if __name__ == "__main__":
    main()
