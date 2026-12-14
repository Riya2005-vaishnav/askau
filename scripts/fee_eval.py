"""Task 7 check: fee questions return the exact table value, never a guess.

    python -m scripts.fee_eval
"""
import os
import sys

# Tests measure the real engine, not stored answers.
os.environ["ANSWER_CACHE_SECONDS"] = "0"
import uuid

from api.engine import answer_question

# (question, text the answer must contain, or None = must NOT come from the fee table)
TESTS = [
    ("What is the annual fee for the debit card on the Digital Savings Account?", "INR 499"),
    ("What is the minimum balance for AU Value Savings Account?", "INR 10,000"),
    ("Value savings account mein minimum balance kitna rakhna hai?", "INR 10,000"),
    ("What is the minimum balance for a senior citizen savings account?", "INR 10,000"),
    ("Is there a minimum balance for my child's kids savings account?", "Nil"),
    ("Platinum savings account debit card annual fee?", "INR 499"),
    ("What is the yearly card fee for BSBDA savings account?", "Nil"),
    ("What is the penalty if I don't maintain balance in Value savings account?", "6% of shortfall"),
    # ambiguous or not in the table -> must not quote a fee-table value
    ("What is the minimum balance for a savings account?", None),
    ("What is the annual fee for the Zenith credit card?", None),
    ("What is the minimum balance for a student savings account?", "Nil"),
    ("Student savings account debit card ka annual fee kitna hai?", "INR 200"),
]

# Multi-turn: (earlier question, follow-up, text the follow-up answer must contain)
FOLLOWUPS = [
    ("What is the minimum balance for the Value savings account?", "And for a student?", "AU Student Savings Account"),
    ("What is the debit card annual fee for the Digital savings account?", "And for a student?", "INR 200"),
    ("What is the minimum balance for the Value savings account?", "And for senior citizens?", "AU Senior Citizen"),
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    passed = 0
    for q, must_contain in TESTS:
        r = answer_question(str(uuid.uuid4()), q)
        if must_contain:
            ok = r["badge"] == "fee_record" and must_contain in r["answer"]
        else:
            ok = r["badge"] != "fee_record"
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {r['status']:<10} {str(r['badge']):<20} {q[:62]}")
        if r["badge"] == "fee_record" or not ok:
            print(f"        -> {r['answer'][:160]}")
    for first, follow, must_contain in FOLLOWUPS:
        session = str(uuid.uuid4())
        answer_question(session, first)
        r = answer_question(session, follow)
        ok = r["badge"] == "fee_record" and must_contain in r["answer"]
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {r['status']:<10} {str(r['badge']):<20} {first[:35]}... -> {follow}")
        print(f"        -> {r['answer'][:160]}")
    total = len(TESTS) + len(FOLLOWUPS)
    print(f"\nPassed {passed}/{total}")


if __name__ == "__main__":
    main()
