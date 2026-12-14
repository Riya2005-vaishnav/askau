"""Create the tables.   python -m pipeline.init_db          (safe to run again)
                        python -m pipeline.init_db --reset  (drops everything first)"""
import sys

from api.engine import config
from api.engine.db import connect

TABLES = ["query_logs", "fee_records", "crawl_runs", "content_chunks", "web_pages"]


def main():
    sql = (config.ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    sql = sql.replace("{DIM}", str(config.EMBED_DIM))
    with connect() as conn, conn.cursor() as cur:
        if "--reset" in sys.argv:
            for t in TABLES:
                cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
            print("Dropped old tables.")
        cur.execute(sql)
    print(f"Schema ready (embedding size {config.EMBED_DIM}).")


if __name__ == "__main__":
    main()
