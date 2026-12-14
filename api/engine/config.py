"""Settings, read from environment variables or the .env file in the project root."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


DATABASE_URL = env("DATABASE_URL", "postgresql://askau:askau@localhost:5433/askau")

EMBED_PROVIDER = env("EMBED_PROVIDER", "local")
EMBED_MODEL = env("EMBED_MODEL", "intfloat/multilingual-e5-small")
EMBED_DIM = int(env("EMBED_DIM", "384"))

LLM_PROVIDER = env("LLM_PROVIDER", "none")
BEDROCK_MODEL_ID = env("BEDROCK_MODEL_ID", "")
AWS_REGION = env("AWS_REGION", "ap-south-1")   # the sandbox's region (Mumbai)
OPENAI_MODEL = env("OPENAI_MODEL", "gpt-4o-mini")
OLLAMA_URL = env("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = env("OLLAMA_MODEL", "qwen2.5:3b")

MIN_SIMILARITY = float(env("MIN_SIMILARITY", "0.80"))
# Below this similarity, a question must also contain a banking word to be answered.
# Measured 14 Dec: off-topic questions scored <= 0.838, genuine ones >= 0.862.
DOMAIN_CHECK_BELOW = float(env("DOMAIN_CHECK_BELOW", "0.86"))
TOP_K = 5
# How many of the top passages go to the AI model. Fewer = faster on a laptop CPU.
LLM_PASSAGES = int(env("LLM_PASSAGES", "3"))
# Words of each passage the model reads, and the longest answer it may write (in tokens).
# On a laptop CPU the model reads ~140 and writes ~15 tokens per second, so both drive the wait.
PASSAGE_WORDS = int(env("PASSAGE_WORDS", "180"))
ANSWER_MAX_TOKENS = int(env("ANSWER_MAX_TOKENS", "220"))
# Stored answers for repeated questions stay valid this long (seconds, 0 = off). Also emptied on refresh.
ANSWER_CACHE_SECONDS = int(env("ANSWER_CACHE_SECONDS", "86400"))
MAX_QUESTION_CHARS = 500
MEMORY_TURNS = 4          # user+assistant pairs kept per session
SESSION_TTL_SECONDS = 30 * 60

# Crawl scope
ALLOWED_HOSTS = {"www.au.bank.in", "au.bank.in"}
EXCLUDE_PATTERNS = [
    r"/login", r"/apply", r"apply-now", r"/careers?", r"/blog", r"/press",
    r"/investors?/", r"\.(jpg|jpeg|png|gif|svg|zip|xlsx?|docx?)$",
]

# Official pages used for hand-offs. All taken from AU's sitemap (December 2026).
OFFICIAL_LINKS = {
    "contact": {
        "title": "AU Bank - Contact us",
        "url": "https://www.au.bank.in/support/contact-us",
    },
    "support": {
        "title": "AU Bank - Support",
        "url": "https://www.au.bank.in/support",
    },
    "balance": {
        "title": "How can I check my account balance?",
        "url": "https://www.au.bank.in/support/contact-us/retail/accounts/balance-and-transactions-and-statement/how-can-i-check-my-account-balance",
    },
    "transactions": {
        "title": "How can I check recent transactions in my account?",
        "url": "https://www.au.bank.in/support/contact-us/retail/accounts/balance-and-transactions-and-statement/how-can-i-check-the-recent-transactions-done-in-my-account",
    },
    "block_card": {
        "title": "Block (hotlist) a debit card after loss or theft",
        "url": "https://www.au.bank.in/support/contact-us/retail/accounts/debit-card-management/what-should-i-do-to-hotlist-block-my-debit-card-in-case-of-loss-or-theft",
    },
    "fraud": {
        "title": "AU Bank - Fraud and scams",
        "url": "https://www.au.bank.in/safe-banking/fraud-and-scam",
    },
    "charges": {
        "title": "AU Bank - Interest rates and charges",
        "url": "https://www.au.bank.in/interest-rates",
    },
}
