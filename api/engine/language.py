"""Task 6: language detection and Hinglish / spelling normalisation (rule based, no AI).

The AI model (when enabled) also rewrites the question; these rules make search work even
without it, and they are fast and testable. Add words to the dictionaries as you find them.
"""
import difflib
import re

DEVANAGARI = re.compile(r"[ऀ-ॿ]")

HINGLISH_MARKERS = {
    "hai", "hain", "kya", "kaise", "kaisa", "kaun", "kab", "kahan", "kitna", "kitni", "kitne",
    "mera", "meri", "mere", "mujhe", "hum", "humko", "aap", "aapka", "ke", "ki", "ka", "liye", "lie",
    "karna", "karne", "karu", "karun", "kare", "chahiye", "chaiye", "nahi", "nahin", "batao", "bataye",
    "bataiye", "khata", "kholna", "kholne", "khulega", "paisa", "paise", "wala", "wali", "aur", "bhi",
    "agar", "toh", "to", "se", "par", "pe", "milega", "milta", "lagta", "lagega", "kaunsa", "konsa",
    # Hindi filler words in Devanagari (dropped from the search text)
    "के", "लिए", "की", "का", "है", "हैं", "में", "को", "से",
}

# Hinglish/Hindi word -> English search word(s)
HINGLISH_TO_EN = {
    "khata": "account", "khaata": "account", "khate": "account", "kholna": "open", "kholne": "open",
    "kholu": "open", "khulwana": "open", "khulega": "open", "chahiye": "required", "chaiye": "required",
    "kagaz": "documents", "kaagaz": "documents", "kagzat": "documents", "dastavez": "documents",
    "dastavej": "documents", "kitna": "how much", "kitni": "how much", "kitne": "how many",
    "byaj": "interest", "byaaj": "interest", "shulk": "fee", "charge": "charges", "band": "close",
    "naya": "new", "nayi": "new", "bachat": "savings", "jama": "deposit", "mahila": "women",
    "buzurg": "senior citizen", "varishth": "senior citizen", "vidyarthi": "student", "bacche": "kids",
    "bachche": "kids", "bachon": "kids", "kaise": "how", "kya": "what", "kab": "when", "kahan": "where",
    "kaunsa": "which", "konsa": "which", "paisa": "money", "paise": "money", "milega": "get",
    "batao": "tell", "loan": "loan", "karz": "loan", "rin": "loan", "ghar": "home", "salary": "salary",
    "tankhwah": "salary", "nyuntam": "minimum", "zaroori": "required", "jaruri": "required",
    "suvidha": "facility", "labh": "benefits", "fayde": "benefits", "patrata": "eligibility",
    # Devanagari
    "डॉक्यूमेंट": "documents", "डॉक्यूमेंट्स": "documents", "डाक्यूमेंट": "documents",
    "दस्तावेजों": "documents", "दस्तावेज़ों": "documents", "कागजात": "documents",
    "खाता": "account", "खाते": "account", "खोलना": "open", "खोलने": "open", "दस्तावेज": "documents",
    "दस्तावेज़": "documents", "कागज": "documents", "ब्याज": "interest", "शुल्क": "fee", "बचत": "savings",
    "जमा": "deposit", "बैलेंस": "balance", "कार्ड": "card", "ऋण": "loan", "लोन": "loan",
    "चाहिए": "required", "कितना": "how much", "क्या": "what", "कैसे": "how", "वरिष्ठ": "senior",
    "नागरिक": "citizen", "महिला": "women", "दर": "rate", "शिकायत": "complaint", "धोखाधड़ी": "fraud",
}

# Common misspellings -> correct word
SPELLING = {
    "acount": "account", "accont": "account", "accnt": "account", "acc": "account", "a/c": "account",
    "ac": "account", "savng": "savings", "saving": "savings", "sving": "savings", "documnets": "documents",
    "documets": "documents", "docs": "documents", "doc": "documents", "intrest": "interest",
    "intrst": "interest", "interst": "interest", "minimun": "minimum", "minimam": "minimum",
    "balence": "balance", "balanse": "balance", "chrges": "charges", "charjes": "charges",
    "fixd": "fixed", "deposite": "deposit", "blok": "block", "blck": "block", "lost": "lost", "credt": "credit", "debt": "debit", "crad": "card",
    "eligiblity": "eligibility", "eligibilty": "eligibility", "senoir": "senior", "citzen": "citizen",
    "fd": "fixed deposit", "rd": "recurring deposit", "kyc": "kyc", "nri": "nri",
    # product synonyms, so fee lookup and search find the right account
    "child": "kids", "children": "kids", "kid": "kids", "minor": "kids", "basic": "bsbda basic",
    "elderly": "senior citizen", "ladies": "women", "woman": "women",
}

VOCAB = sorted(set(SPELLING.values()) | {
    "account", "savings", "current", "documents", "interest", "minimum", "balance", "charges", "fixed",
    "deposit", "recurring", "credit", "debit", "card", "loan", "personal", "home", "eligibility",
    "senior", "citizen", "women", "kids", "salary", "open", "close", "rate", "rates", "fee", "fees",
    "statement", "transaction", "branch", "netbanking", "mobile", "banking", "video", "aadhaar", "pan",
    "address", "proof", "identity", "schedule", "annual", "tenure", "maturity", "premature", "nominee",
})


def detect_language(text: str) -> str:
    """Returns 'hi' (Devanagari), 'hinglish' (Hindi in Latin letters) or 'en'."""
    if DEVANAGARI.search(text):
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(1 for w in words if w in HINGLISH_MARKERS)
    if hits >= 2 or (hits == 1 and len(words) <= 4 and words and words[-1] in HINGLISH_MARKERS):
        return "hinglish"
    return "en"


def normalise(text: str) -> str:
    """Hinglish/Hindi -> English keywords, fix spelling. Output is for SEARCH, not for display."""
    tokens = re.findall(r"[ऀ-ॿ]+|[A-Za-z/]+|\d+|[^\s\w]", text)
    out = []
    for tok in tokens:
        low = tok.lower()
        if low in SPELLING:
            out.append(SPELLING[low])
        elif low in HINGLISH_TO_EN:
            out.append(HINGLISH_TO_EN[low])
        elif low in HINGLISH_MARKERS:
            continue  # filler words like "ke", "liye", "hai"
        elif len(low) >= 5 and low.isalpha() and low not in VOCAB:
            close = difflib.get_close_matches(low, VOCAB, n=1, cutoff=0.84)
            out.append(close[0] if close else tok)
        else:
            out.append(tok)
    # "account kholne ke liye kya chahiye?" really means "which documents are required"
    low_out = {w.lower() for w in out}
    if {"open", "required", "account"} <= low_out and "documents" not in low_out:
        out.append("documents")
    return re.sub(r"\s+", " ", " ".join(out)).strip()


BANKING_WORDS = set("""
account accounts savings saving current salary kyc ckyc aadhaar pan document documents loan loans emi card cards
debit credit atm pin upi neft rtgs imps cheque cheques deposit deposits fd fds rd interest rate rates fee fees charge
charges balance minimum branch branches netbanking banking app nominee nomination locker insurance mutual fund funds
statement passbook transaction transactions transfer payment payments fraud scam otp block hotlist complaint grievance
open opening close closure eligibility eligible senior kids women nri nre nro tax tds maturity tenure overdraft
forex remittance fastag cibil bsbda platinum royale digital video gold home personal vehicle business msme cashback
reward rewards lounge limit limits wallet sweep recurring fixed premature withdrawal withdraw cash zero amb
""".split())


def has_banking_word(text: str) -> bool:
    """True if the (normalised or English) question mentions anything banking-related."""
    return bool(set(re.findall(r"[a-z0-9]+", text.lower())) & BANKING_WORDS)


FOLLOWUP_STARTS = re.compile(
    r"^(and|also|what about|how about|same|uske|iske|aur|or|for (a|an|the)|what if|then|in that case|"
    r"is it|does it|can i|which one|that|this|those|it)\b", re.I)


# Words that point back to something said earlier ("documents for IT?", "uska fee?").
REFERS_BACK = re.compile(r"\b(it|its|this|that|these|those|them|same|uska|uske|iska|iske|isme|usme|wo|woh)\b"
                         r"|(और|इसके|उसके|इसका|उसका|इसमें|उसमें)", re.I)


def looks_like_followup(text: str) -> bool:
    """True when the message needs the earlier conversation to make sense."""
    words = text.split()
    return (bool(FOLLOWUP_STARTS.match(text.strip())) or len(words) <= 4
            or bool(REFERS_BACK.search(text)))