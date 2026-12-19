"""FD interest rates, read from the crawled rate page by plain code (no AI).

Why: the small AI model misreads tables (it quoted a wrong amount and the wrong product).
The rate page is saved by the crawler in web_pages.content_text; this module copies the
rows exactly, so the answer is exact, instant, and updates when the page is re-crawled.
"""
import re

from .db import connect

FD_URL = "https://www.au.bank.in/interest-rates/fixed-deposit-interest-rates"
FD_TITLE = "Fixed Deposit Interest Rate for amounts lesser than ₹3 Crores"

RATE_WORDS = {"interest", "rate", "rates", "byaj", "dar"}
SKIP_WORDS = {"recurring", "premature", "penalty", "tds", "tax", "loan", "overdraft", "minimum", "maximum",
              "calculator", "calculate", "crore", "against", "close", "closure", "withdraw", "withdrawal"}
FOLLOWUP_WORDS = {"senior", "citizen", "monthly", "payout", "regular", "resident", "nri", "nre", "nro"}
OTHER_PRODUCTS = {"savings", "account", "current", "card", "loan", "recurring", "salary", "kyc", "locker"}

HEAD = {
    "en": {
        "regular": "Fixed Deposit interest rates (resident / NRE / NRO, below ₹3 crore), applicable from {date}:",
        "senior": "Fixed Deposit interest rates for senior citizens (below ₹3 crore), applicable from {date}:",
        "monthly": "Monthly payout Fixed Deposit rates (below ₹3 crore), applicable from {date}:",
    },
    "hinglish": {
        "regular": "Fixed Deposit ke interest rates (resident / NRE / NRO, ₹3 crore se kam), {date} se lagu:",
        "senior": "Senior citizens ke Fixed Deposit interest rates (₹3 crore se kam), {date} se lagu:",
        "monthly": "Monthly payout Fixed Deposit ke rates (₹3 crore se kam), {date} se lagu:",
    },
    "hi": {
        "regular": "फिक्स्ड डिपॉजिट की ब्याज दरें (निवासी / NRE / NRO, ₹3 करोड़ से कम), {date} से लागू:",
        "senior": "वरिष्ठ नागरिकों के लिए फिक्स्ड डिपॉजिट की ब्याज दरें (₹3 करोड़ से कम), {date} से लागू:",
        "monthly": "मासिक भुगतान वाले फिक्स्ड डिपॉजिट की दरें (₹3 करोड़ से कम), {date} से लागू:",
    },
}
FOOT = {
    "en": "Rates can change, so please confirm on the official page before booking.",
    "hinglish": "Rates badal sakte hain, isliye booking se pehle official page par confirm kariye.",
    "hi": "दरें बदल सकती हैं, इसलिए बुकिंग से पहले आधिकारिक पेज पर पुष्टि करें।",
}
FOLLOWUPS = {
    "regular": {"en": ["FD interest rates for senior citizens", "Monthly payout FD rates"],
                "hinglish": ["Senior citizen FD ka rate kya hai?", "Monthly payout FD ke rate?"],
                "hi": ["वरिष्ठ नागरिकों के FD की ब्याज दर क्या है?", "मासिक भुगतान FD की दरें?"]},
    "senior": {"en": ["FD interest rates for regular customers", "Monthly payout FD rates"],
               "hinglish": ["Regular FD ka rate kya hai?", "Monthly payout FD ke rate?"],
               "hi": ["सामान्य FD की ब्याज दर क्या है?", "मासिक भुगतान FD की दरें?"]},
    "monthly": {"en": ["FD interest rates for regular customers", "FD interest rates for senior citizens"],
                "hinglish": ["Regular FD ka rate kya hai?", "Senior citizen FD ka rate kya hai?"],
                "hi": ["सामान्य FD की ब्याज दर क्या है?", "वरिष्ठ नागरिकों के FD की ब्याज दर क्या है?"]},
}


def _words(text: str) -> set:
    return set(re.findall(r"[a-z]+", text.lower()))


def is_fd_rate_question(normalised: str) -> bool:
    w = _words(normalised)
    has_fd = "fixed" in w and "deposit" in w
    return has_fd and bool(w & RATE_WORDS) and not (w & SKIP_WORDS)


def is_rate_followup(normalised: str) -> bool:
    """A short reply right after an FD-rates answer, like 'and for senior citizens?'."""
    w = _words(normalised)
    return bool(w & FOLLOWUP_WORDS) and not (w & SKIP_WORDS) and not (w & OTHER_PRODUCTS)


def _kind(normalised: str) -> str:
    w = _words(normalised)
    if "senior" in w:
        return "senior"
    if "monthly" in w or "payout" in w:
        return "monthly"
    return "regular"


def parse_tables(text: str) -> dict:
    """Returns {"regular": {...}, "senior": {...}, "monthly": {...}} with date and rows."""
    out = {}
    for block in re.split(r"^## ", text or "", flags=re.M):
        head = block.split("\n", 1)[0].strip()
        if head.startswith("1.a)"):
            kind = "regular"
        elif head.startswith("2."):
            kind = "senior"
        elif head.startswith("3."):
            kind = "monthly"
        else:
            continue
        m = re.search(r"w\.e\.f\.?\s*(\d+)\s*(?:st|nd|rd|th)?\s*([A-Za-z]+),?\s*(\d{4})", block)
        date = f"{m.group(1)} {m.group(2)} {m.group(3)}" if m else ""
        rows = []
        for line in block.split("\n"):
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 3 or parts[0].lower().startswith("tenure"):
                continue
            rates = parts[1:]
            if not any(re.search(r"\d", r) for r in rates):
                continue
            rows.append((parts[0], rates))
        if rows:
            out[kind] = {"date": date, "rows": rows}
    return out


def _load_text() -> str:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT content_text FROM web_pages WHERE url = %s AND status = 'ok'", (FD_URL,))
        row = cur.fetchone()
    return (row[0] if row else "") or ""


def format_answer(tables: dict, kind: str, lang: str) -> dict | None:
    table = tables.get(kind)
    if not table or not table["rows"]:
        return None
    lines = [HEAD[lang][kind].format(date=table["date"] or "-")]
    for tenure, rates in table["rows"]:
        if kind == "monthly":
            res, senior = (rates + ["-", "-"])[:2]
            if not re.search(r"\d", res):
                continue
            lines.append(f"- {tenure}: {res}" + (f" (senior citizens: {senior})" if re.search(r"\d", senior) else ""))
        else:
            if not re.search(r"\d", rates[0]):
                continue
            lines.append(f"- {tenure}: {rates[0]} p.a.")
    lines.append(FOOT[lang])
    return {"answer": "\n".join(lines), "followups": FOLLOWUPS[kind][lang],
            "source": {"title": FD_TITLE, "url": FD_URL}}


def fd_rate_answer(normalised: str, lang: str) -> dict | None:
    """Exact FD rates from the saved page, or None (then the normal AI path is used)."""
    try:
        tables = parse_tables(_load_text())
    except Exception:
        return None
    return format_answer(tables, _kind(normalised), lang)


# ---------------------------------------------------------------- "Where is the schedule of charges?"
LOCATE_WORDS = {"where", "find", "latest", "link", "page", "download", "see", "show", "official"}
CHARGES_TEXT = {
    "en": "The latest schedule of charges is on AU Bank's official charges page. Please open the link below. "
          "Charges can change, so check the effective date on the page.",
    "hinglish": "Latest schedule of charges AU Bank ke official charges page par hai. Neeche diya link kholiye. "
                "Charges badal sakte hain, isliye page par effective date dekhiye.",
    "hi": "शुल्क की नवीनतम सूची AU Bank के आधिकारिक शुल्क पेज पर है। कृपया नीचे दिया लिंक खोलें। "
          "शुल्क बदल सकते हैं, इसलिए पेज पर प्रभावी तारीख देखें।",
}


def is_charges_link_question(normalised: str) -> bool:
    w = _words(normalised)
    return "schedule" in w and bool(w & {"charges", "charge", "fees", "fee"}) and bool(w & LOCATE_WORDS)


def charges_link_answer(normalised: str, lang: str) -> dict | None:
    """Points to the retail schedule-of-charges page that the verified fee table was built from."""
    if not is_charges_link_question(normalised):
        return None
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT source_title, source_url, count(*) FROM fee_records WHERE source_url IS NOT NULL "
                        "GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 1")
            row = cur.fetchone()
    except Exception:
        return None
    if not row:
        return None
    return {"answer": CHARGES_TEXT[lang], "source": {"title": row[0] or "AU Bank - schedule of charges", "url": row[1]}}
