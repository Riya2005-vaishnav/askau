"""Intent routing (rules, so it is predictable and testable).

  secure_channel - needs the customer's own account (balance, statement, my transactions ...)
  human          - urgent or personal: fraud, lost/stolen card, complaint, "talk to a person"
  fee            - asks for a fee/charge amount -> fee_records table first
  greeting       - hi / hello / namaste
  info           - everything else: answer from website content
"""
import re

_FRAUD = r"(fraud|scam|hacked|unauthori[sz]ed|stolen|lost my (debit |credit )?card|card (lost|stolen|kho gaya|chori)|" \
         r"money (deducted|debited) without|someone (used|took)|paise kat gaye|dhokha|धोखाधड़ी|चोरी)"
_HUMAN = r"(talk|speak|connect|chat) (to|with) (a |an )?(human|person|agent|executive|someone|customer care)|" \
         r"(complaint|grievance|shikayat|शिकायत)|customer care se baat|call me back"
_SECURE = (
    r"\b(my|mera|meri|mere|mujhe)\b.{0,30}\b(balance|statement|transactions?|passbook|account number|"
    r"loan status|emi due|credit limit|card status|refund status|kyc status|application status|cibil|cheque status)\b|"
    r"\b(balance|statement|transactions?)\b.{0,20}\b(of|in|for)? ?(my|mera|meri|mere)\b|"
    r"\b(check|show|tell|batao|dikhao)\b.{0,15}\b(my|mera|meri)\b.{0,20}\b(balance|account|statement)|"
    r"\b(transfer|send|pay|withdraw)\b.{0,10}(₹|rs\.? ?\d|\d{2,})|"
    r"mera balance|mere account me(in)? kitna|kitna paisa (hai|bacha)|बैलेंस|मेरा खाता"
)
# Requests to change something on the customer's own account. Asked as "how do I ...", they are
# questions about steps (AU publishes how-to pages), so they are answered from content instead.
_SECURE_ACTION = (
    r"\b(block|unblock|activate|deactivate|close|freeze)\b.{0,10}\b(my|mera|meri)\b.{0,15}\b(card|account)|"
    r"\b(change|reset|update)\b.{0,10}\b(my|mera|meri)\b.{0,15}\b(pin|password|mobile number|address|email)"
)
_HOW_TO = r"^\s*(how (do|can|to|should|shall|would)|what (is the process|are the steps)|steps to|process to)\b|\b(kaise|kaise kare|kaise karu)\b"
_FEE = r"\b(fee|fees|charge|charges|charged|cost|costs|penalty|annual fee|joining fee|shulk|शुल्क|kitna lagta|kitna lagega|" \
       r"how much (does it|will it|is the) (cost|charge)|non[- ]maintenance|minimum (average )?(monthly )?balance|" \
       r"min balance|amb|kitna (balance|paisa) rakhna)\b"
_MIN_BALANCE = r"\b(minimum (average )?(monthly )?balance|min\.? balance|amb|non[- ]maintenance)\b"
_GREETING =r"^\s*(hi|hello|hey|namaste|namaskar|good (morning|afternoon|evening)|hii+)\s*[!.]*\s*$"


def classify(text: str) -> str:
    t = text.lower()
    if re.search(_GREETING, t):
        return "greeting"
    if re.search(_FRAUD, t):
        return "human"
    if re.search(_MIN_BALANCE, t):
        return "fee"   # "minimum balance for my account" is a product question, not a balance check
    if re.search(_SECURE, t):
        return "secure_channel"
    if re.search(_SECURE_ACTION, t) and not re.search(_HOW_TO, t):
        return "secure_channel"
    if re.search(_HUMAN, t):
        return "human"
    if re.search(_FEE, t):
        return "fee"
    return "info"


def is_urgent(text: str) -> bool:
    return bool(re.search(_FRAUD, text.lower()))
