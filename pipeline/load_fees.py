"""Task 7: load hand-verified fees from pipeline/fees.csv into fee_records.

    python -m pipeline.load_fees            # insert or update every row
    python -m pipeline.load_fees --replace  # empty the table first
"""
import csv
import sys

from api.engine import config
from api.engine.db import connect

REQUIRED = ["product", "fee_name", "amount", "source_url"]


def main():
    path = config.ROOT / "pipeline" / "fees.csv"
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if line.strip() and not line.startswith("#")))
    bad = [i for i, r in enumerate(rows, 1) if any(not (r.get(k) or "").strip() for k in REQUIRED)]
    if bad:
        sys.exit(f"Rows {bad} are missing one of {REQUIRED}. Nothing loaded.")
    with connect() as conn, conn.cursor() as cur:
        if "--replace" in sys.argv:
            cur.execute("DELETE FROM fee_records")
        for r in rows:
            clean = {k: ((r.get(k) or "").strip() or None) for k in
                     ["product", "fee_name", "aliases", "amount", "conditions", "effective_date",
                      "source_url", "source_title", "verified_by", "verified_on"]}
            cur.execute("""INSERT INTO fee_records (product, fee_name, aliases, amount, conditions, effective_date,
                           source_url, source_title, verified_by, verified_on)
                           VALUES (%(product)s, %(fee_name)s, %(aliases)s, %(amount)s, %(conditions)s,
                                   %(effective_date)s, %(source_url)s, %(source_title)s, %(verified_by)s, %(verified_on)s)
                           ON CONFLICT (product, fee_name, effective_date) DO UPDATE SET
                           aliases=EXCLUDED.aliases, amount=EXCLUDED.amount, conditions=EXCLUDED.conditions,
                           source_url=EXCLUDED.source_url, source_title=EXCLUDED.source_title,
                           verified_by=EXCLUDED.verified_by, verified_on=EXCLUDED.verified_on""", clean)
        cur.execute("SELECT count(*) FROM fee_records")
        total = cur.fetchone()[0]
    print(f"Loaded {len(rows)} rows. fee_records now has {total} rows.")


if __name__ == "__main__":
    main()
