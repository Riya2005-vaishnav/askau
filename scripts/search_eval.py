"""Task 3 check: is the right page in the top 5 search results?

    python -m scripts.search_eval
"""
import sys

from api.engine import language, retrieve

# (question, part of the expected page URL)
TESTS = [
    ("What documents do I need to open a savings account?", "officially-valid-documents-for-kyc|digital-savings-account|savings-account"),
    ("What is video KYC?", "what-is-video-kyc"),
    ("What are the FD interest rates?", "fixed-deposit-interest-rates"),
    ("Savings account interest rate", "savings-account-interest-rates"),
    ("Is there a savings account for senior citizens?", "senior-citizen-savings-account"),
    ("Can I open an account for my child?", "kids-savings-account"),
    ("What is a zero balance account?", "bsbda-savings-account|digital-savings-account"),
    ("How do I block my debit card if it is lost?", "hotlist-block-my-debit-card"),
    ("How can I check my account balance?", "how-can-i-check-my-account-balance"),
    ("How to report fraud?", "fraud-and-scam"),
    ("Recurring deposit interest rates", "recurring-deposits-interest-rates|recurring-deposits"),
    ("Tax saving FD", "5-year-tax-saving-fixed-deposit"),
    ("Account kholne ke liye kya documents chahiye?", "officially-valid-documents-for-kyc|savings-account"),
    ("FD par kitna byaj milta hai?", "fixed-deposit-interest-rates|fixed-deposits"),
    ("बचत खाते पर ब्याज दर क्या है?", "savings-account-interest-rates|savings-account"),
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    hits = 0
    for q, expected in TESTS:
        query = language.normalise(q)
        res = retrieve.search(query)
        urls = [p["url"] for p in res["passages"]]
        options = expected.split("|")
        rank = next((i + 1 for i, u in enumerate(urls) if any(o in u for o in options)), None)
        hits += rank is not None
        mark = f"HIT @{rank}" if rank else "MISS  "
        print(f"{mark:<7} sim={res['top_similarity']:.3f}  {q}")
        if not rank:
            for u in urls:
                print(f"           got: {u}")
    print(f"\nRight page in top 5: {hits}/{len(TESTS)} = {hits / len(TESTS):.0%}")


if __name__ == "__main__":
    main()
