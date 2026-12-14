"""Chat with the engine in the terminal (keeps one session, so follow-ups work).

    python -m scripts.ask                       # interactive, type 'quit' to stop
    python -m scripts.ask "What is video KYC?"  # one question
    add --json to see the full JSON that Person B's API will return
"""
import json
import sys
import uuid

from api.engine import answer_question, warmup


def show(r: dict, as_json: bool):
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
        return
    print(f"\n[{r['status']}] {r['answer']}")
    if r["warning"]:
        print(f"  ! {r['warning']}")
    for s in r["sources"]:
        print(f"  Source: {s['title']} - {s['url']}")
    if r["badge"]:
        print(f"  Badge: {r['badge']}")
    if r["suggested_followups"]:
        print("  Try: " + " | ".join(r["suggested_followups"]))
    d = r["debug"]
    cached = " (instant: asked before)" if d.get("cached") else ""
    print(f"  ({r['latency_ms']} ms{cached}, lang={r['language']}, intent={r['intent']}, "
          f"query='{d.get('search_query', '')}', sim={d.get('top_similarity', '-')}, {d.get('reason', '')})\n")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if a != "--json"]
    as_json = "--json" in sys.argv
    session = str(uuid.uuid4())
    print("Starting AskAU (loading the search and AI models)...", flush=True)
    warmup()
    print("Ready.\n", flush=True)
    if args:
        for q in args:  # several questions = one conversation
            print(f"> {q}")
            show(answer_question(session, q), as_json)
        return
    while True:
        try:
            q = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("quit", "exit"):
            break
        if q:
            show(answer_question(session, q), as_json)


if __name__ == "__main__":
    main()
