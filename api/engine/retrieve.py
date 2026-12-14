"""Task 3: hybrid search = vector search (meaning) + keyword search (exact words), merged.

Merge method: Reciprocal Rank Fusion (RRF). Each list gives a chunk 1/(60 + rank) points;
chunks found by both lists rise to the top. Then at most 2 chunks per page are kept, so an
answer can draw on several pages (multi-page questions).
"""
import re

from . import config, embeddings
from .db import connect, dict_cursor, to_vector

CANDIDATES = 20
RRF_K = 60
MAX_PER_PAGE = 2

STOPWORDS = set("""a an the is are was were be been am do does did to of in on for and or with by at from
as it this that these those what which who whom how why when where can could should would will shall may
might i me my we our you your he she they them their there here about into over under than then so if
not no yes please tell want need know give get au bank""".split())


def keyword_query(text: str) -> str:
    """Builds an OR query for Postgres full-text search: 'savings | account | documents'."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    words = [w for w in words if len(w) > 2 and w not in STOPWORDS]
    return " | ".join(dict.fromkeys(words))


def search(query: str, k: int = config.TOP_K) -> dict:
    """Returns {"passages": [...], "top_similarity": float}. Each passage has id, url, title,
    heading, content, similarity, score."""
    qvec = to_vector(embeddings.embed_query(query))
    kw = keyword_query(query)
    with connect() as conn, dict_cursor(conn) as cur:
        cur.execute(f"""
            SELECT c.id, c.heading, c.content, p.url, p.title, p.last_ok,
                   1 - (c.embedding <=> %s::vector) AS similarity
            FROM content_chunks c JOIN web_pages p ON p.id = c.page_id
            WHERE p.status = 'ok'
            ORDER BY c.embedding <=> %s::vector
            LIMIT {CANDIDATES}""", (qvec, qvec))
        vector_hits = cur.fetchall()
        keyword_hits = []
        if kw:
            cur.execute(f"""
                SELECT c.id, c.heading, c.content, p.url, p.title, p.last_ok,
                       1 - (c.embedding <=> %s::vector) AS similarity,
                       ts_rank_cd(c.tsv, to_tsquery('english', %s)) AS kw_rank
                FROM content_chunks c JOIN web_pages p ON p.id = c.page_id
                WHERE p.status = 'ok' AND c.tsv @@ to_tsquery('english', %s)
                ORDER BY kw_rank DESC
                LIMIT {CANDIDATES}""", (qvec, kw, kw))
            keyword_hits = cur.fetchall()

    merged: dict[int, dict] = {}
    for hits in (vector_hits, keyword_hits):
        for rank, row in enumerate(hits):
            item = merged.setdefault(row["id"], {**row, "score": 0.0})
            item["score"] += 1.0 / (RRF_K + rank + 1)
    ranked = sorted(merged.values(), key=lambda r: r["score"], reverse=True)

    chosen, per_page = [], {}
    for row in ranked:
        if per_page.get(row["url"], 0) >= MAX_PER_PAGE:
            continue
        per_page[row["url"]] = per_page.get(row["url"], 0) + 1
        row["similarity"] = float(row["similarity"])
        row.pop("kw_rank", None)
        chosen.append(row)
        if len(chosen) >= k:
            break

    top_sim = max((float(r["similarity"]) for r in vector_hits), default=0.0)
    return {"passages": chosen, "top_similarity": top_sim, "keyword_hits": len(keyword_hits)}
