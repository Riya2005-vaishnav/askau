"""Answer the common questions in advance so they come back instantly (useful before a demo).

    python -m scripts.prefill_cache            # questions from pipeline/common_questions.txt
    python -m scripts.prefill_cache --clear    # empty the stored answers first

Takes about 15 s per question on a laptop. Answers stay valid for ANSWER_CACHE_SECONDS (default 24 h)
and are removed by every content refresh. Follow-up questions are never stored.
"""
import sys
import uuid

from api.engine import answer_question, cache, config, warmup


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--clear" in sys.argv:
        cache.clear()
        print("Stored answers cleared.")
    lines = (config.ROOT / "pipeline" / "common_questions.txt").read_text(encoding="utf-8").splitlines()
    questions = [q.strip() for q in lines if q.strip() and not q.startswith("#")]
    print(f"Answering {len(questions)} questions in advance...", flush=True)
    warmup()
    stored = 0
    for q in questions:
        r = answer_question(str(uuid.uuid4()), q)   # new session each time: never a follow-up
        tag = "instant (already stored)" if r["debug"].get("cached") else f"{r['latency_ms'] / 1000:.0f} s"
        stored += r["status"] == "answered"
        print(f"  [{r['status']:<14}] {tag:<24} {q}", flush=True)
    print(f"Done: {stored} answers ready. Fee, safety and greeting replies are always instant anyway.")


if __name__ == "__main__":
    main()
