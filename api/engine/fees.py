"""Task 7: fee answers come from the hand-verified fee_records table, never from the model.

lookup() scores each record by how many of its product / fee-name / alias words appear in the
question. If the best match is clear, the engine answers with the exact stored amount.
If two records for the same fee disagree, it reports a conflict instead of picking one.
"""
import re

from .db import connect, dict_cursor

GENERIC = {"account", "fee", "fees", "charge", "charges", "card", "the", "for", "and", "of", "au", "bank"}
# words in product names that don't tell one product from another
PRODUCT_GENERIC = GENERIC | {"savings", "debit", "salary"}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def lookup(question: str, focus: str = "") -> dict | None:
    """Returns {"records": [...], "conflict": bool} or None if no confident match.

    focus: the latest message on its own. In a follow-up like "And for a student?", `question`
    also holds the earlier question; if the latest message names a product, that product wins."""
    q = _words(question)
    with connect() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT * FROM fee_records")
        records = cur.fetchall()
    focus_words = _words(focus)
    specific = {w for r in records for w in _words(r["product"]) if w not in PRODUCT_GENERIC}
    product_q = focus_words if focus_words & specific else q
    scored = []
    for r in records:
        name_words = _words(r["fee_name"]) | _words((r["aliases"] or "").replace(";", " "))
        product_words = _words(r["product"])
        # specific words count more than generic ones like "fee" or "account"
        name_hits = sum(2 if w not in GENERIC else 1 for w in name_words & q)
        product_hits = sum(2 if w not in PRODUCT_GENERIC else 0.5 for w in product_words & product_q)
        if name_hits >= 2 and product_hits >= 2:
            scored.append((name_hits + product_hits, r))
    if not scored:
        return None
    scored.sort(key=lambda x: x[0], reverse=True)
    best_score = scored[0][0]
    best = [r for s, r in scored if s == best_score]
    if len({(r["product"], r["fee_name"]) for r in best}) > 1:
        return None  # ambiguous (e.g. no account named): let normal search answer instead of guessing
    same_fee = [r for r in best if (r["product"], r["fee_name"]) == (best[0]["product"], best[0]["fee_name"])]
    # Newest effective date wins (an older record is history, not a conflict).
    same_fee.sort(key=lambda r: str(r["effective_date"] or ""), reverse=True)
    newest = [r for r in same_fee if r["effective_date"] == same_fee[0]["effective_date"]]
    amounts = {r["amount"].strip().lower() for r in newest}
    return {"records": same_fee, "conflict": len(amounts) > 1}


_TEMPLATES = {
    "en": ("According to AU's published charges, the {fee} for {product} is {amount}.",
           " Conditions: {cond}.", " (Effective from {date}.)",
           " Charges can change, so please confirm on the official page before you decide."),
    "hinglish": ("AU ke published charges ke hisaab se, {product} ka {fee} hai: {amount}.",
                 " Shartein: {cond}.", " ({date} se laagu.)",
                 " Charges badal sakte hain, isliye faisla lene se pehle official page zaroor dekhiye."),
    "hi": ("AU के प्रकाशित शुल्कों के अनुसार, {product} का {fee} है: {amount}।",
           " शर्तें: {cond}।", " ({date} से लागू।)",
           " शुल्क बदल सकते हैं, इसलिए निर्णय से पहले आधिकारिक पेज ज़रूर देखें।"),
}


def format_answer(record: dict, lang: str = "en") -> str:
    """Builds the answer from the stored record. The amount is inserted exactly as stored."""
    main, cond, date, tail = _TEMPLATES.get(lang, _TEMPLATES["en"])
    text = main.format(fee=record["fee_name"], product=record["product"], amount=record["amount"])
    if record.get("conditions"):
        text += cond.format(cond=record["conditions"])
    if record.get("effective_date"):
        text += date.format(date=f"{record['effective_date']:%d %b %Y}")
    return text + tail
