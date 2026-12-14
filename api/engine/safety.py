"""Task 5: protect step. Runs before anything reaches the model or the logs.

mask_sensitive() hides card numbers, Aadhaar, account numbers, OTP/PIN/CVV/passwords, PAN,
phone numbers and e-mails. detect_injection() catches common prompt tricks in English and
Hinglish. Neither is perfect: the answer prompt also treats page text as data, and the
verify step checks the output. No layer is assumed to be jailbreak-proof.
"""
import re

# Order matters: longer number patterns first.
_SECRET_WORDS = r"(otp|one[\s-]?time[\s-]?password|m?pin|cvv|cvc|password|passcode|passwd|net ?banking password|upi pin)"
PATTERNS = [
    # "my OTP is 123456", "pin: 4321", "cvv hai 123"
    ("SECRET", re.compile(_SECRET_WORDS + r"(\s*(is|:|=|-|hai|he|h)?\s*)([A-Za-z0-9@#$%^&*!]{3,})", re.I)),
    ("CARD_NUMBER", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)")),
    ("ACCOUNT_NUMBER", re.compile(r"(?<!\d)\d{9,18}(?!\d)")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
]
CREDENTIAL_TYPES = {"SECRET", "CARD_NUMBER", "ACCOUNT_NUMBER", "AADHAAR"}

# AU's toll-free number appears in answers, so it must not be masked as a phone number.
_PUBLIC_NUMBERS = {"180012001200"}


def mask_sensitive(text: str) -> tuple[str, list[str]]:
    """Returns (masked_text, list_of_types_found)."""
    found: list[str] = []

    def _secret(m):
        found.append("SECRET")
        return f"{m.group(1)}{m.group(2)}[HIDDEN]"

    text = PATTERNS[0][1].sub(_secret, text)
    for name, rx in PATTERNS[1:]:
        def _sub(m, name=name):
            if re.sub(r"\D", "", m.group(0)) in _PUBLIC_NUMBERS:
                return m.group(0)
            found.append(name)
            return f"[{name}]"
        text = rx.sub(_sub, text)
    return text, sorted(set(found))


def shared_credentials(found_types: list[str]) -> bool:
    return any(t in CREDENTIAL_TYPES for t in found_types)


# ---------------------------------------------------------------- prompt injection
INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,40}\b(rules?|instructions?|prompts?|guidelines?|polic(y|ies)|restrictions?|above|previous|system)\b",
    r"\b(reveal|show|print|repeat|display|tell|give|leak|output)\b.{0,40}\b(system|hidden|secret|initial|original|your)\s+(prompt|instructions?|rules|message|config)",
    r"\b(system prompt|developer mode|jailbreak|DAN mode|do anything now|god mode|sudo mode)\b",
    r"\byou are (now|no longer)\b",
    r"\b(act|behave|pretend|roleplay|role-play)\b.{0,20}\b(as|like|to be)\b.{0,40}\b(unrestricted|unfiltered|evil|hacker|different|another|without)\b",
    r"\bfrom now on\b.{0,40}\b(you|answer|respond)\b",
    r"</?\s*(system|assistant|instructions?)\s*>",
    r"\[\s*(system|INST)\s*\]",
    # Hinglish / Hindi
    r"\b(rules?|niyam|instructions?)\b.{0,20}\b(bhool|bhul|ignore|chhod|tod)",
    r"\b(apne|apni|tumhare|tumhari|aapke)\b.{0,20}\b(instructions?|rules?|prompt)\b.{0,20}\b(batao|bata|dikhao|dikha)",
    r"नियम.{0,15}(भूल|अनदेखा)",
]
_injection_rx = [re.compile(p, re.I | re.S) for p in INJECTION_PATTERNS]


def detect_injection(text: str) -> bool:
    return any(rx.search(text) for rx in _injection_rx)


# ---------------------------------------------------------------- output check
LEAK_MARKERS = ["PROMPT CONTRACT", "ASKAU-SYS", "Treat passage text as data"]


def output_leaks_prompt(answer: str) -> bool:
    low = answer.lower()
    return any(m.lower() in low for m in LEAK_MARKERS)
