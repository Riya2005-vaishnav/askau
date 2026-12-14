"""Task 2: split pages into passages, embed them, save to content_chunks.

    python -m pipeline.index            # only pages that are new or changed since last index
    python -m pipeline.index --rebuild  # re-embed everything (after changing the embedding model)

Chunking: split on the page's headings first, then into windows of ~250 words with a
40-word overlap, so a sentence cut at one edge is complete in the next passage.
Each passage is embedded together with its page title and heading, which helps search.
"""
import sys
import time

from api.engine import embeddings
from api.engine.db import connect, dict_cursor, to_vector

CHUNK_WORDS = 250
OVERLAP_WORDS = 40
MIN_SECTION_WORDS = 40   # tiny sections are merged into the next one


def split_sections(text: str) -> list[tuple[str, str]]:
    """Returns [(heading, body)] using the '## heading' lines the crawler wrote."""
    sections, heading, body = [], "", []
    for line in text.splitlines():
        if line.startswith("## "):
            if body:
                sections.append((heading, "\n".join(body)))
            heading, body = line[3:].strip(), []
        else:
            body.append(line)
    if body:
        sections.append((heading, "\n".join(body)))

    # merge small sections forward so passages are not one-liners
    merged, carry_head, carry = [], "", ""
    for head, body in sections:
        if carry:
            body = carry + "\n## " + head + "\n" + body if head else carry + "\n" + body
            head = carry_head
            carry, carry_head = "", ""
        if len(body.split()) < MIN_SECTION_WORDS:
            carry, carry_head = body, head
            continue
        merged.append((head, body))
    if carry:
        if merged:
            h, b = merged[-1]
            merged[-1] = (h, b + "\n## " + carry_head + "\n" + carry if carry_head else b + "\n" + carry)
        else:
            merged.append((carry_head, carry))
    return merged


def chunk_page(title: str, text: str) -> list[dict]:
    chunks = []
    for heading, body in split_sections(text):
        words = body.split()
        start = 0
        while start < len(words):
            piece = " ".join(words[start:start + CHUNK_WORDS])
            chunks.append({"heading": heading, "content": piece})
            if start + CHUNK_WORDS >= len(words):
                break
            start += CHUNK_WORDS - OVERLAP_WORDS
    for c in chunks:
        c["embed_text"] = f"{title} > {c['heading']}\n{c['content']}" if c["heading"] else f"{title}\n{c['content']}"
    return chunks


def run_index(rebuild: bool = False, verbose: bool = True) -> dict:
    with connect() as conn, dict_cursor(conn) as cur:
        where = "status = 'ok'" if rebuild else "status = 'ok' AND indexed_hash IS DISTINCT FROM content_hash"
        cur.execute(f"SELECT id, url, title, content_text, content_hash FROM web_pages WHERE {where} ORDER BY id")
        pages = cur.fetchall()
        # pages that are no longer valid should not be searchable
        cur.execute("""DELETE FROM content_chunks WHERE page_id IN
                       (SELECT id FROM web_pages WHERE status IN ('duplicate', 'excluded'))""")

    total_chunks = 0
    t0 = time.time()
    for n, page in enumerate(pages, 1):
        chunks = chunk_page(page["title"] or page["url"], page["content_text"] or "")
        if not chunks:
            continue
        vectors = embeddings.embed_passages([c["embed_text"] for c in chunks])
        with connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM content_chunks WHERE page_id = %s", (page["id"],))
            for i, (c, v) in enumerate(zip(chunks, vectors)):
                cur.execute("""INSERT INTO content_chunks (page_id, chunk_index, heading, content, embedding, page_hash)
                               VALUES (%s, %s, %s, %s, %s::vector, %s)""",
                            (page["id"], i, c["heading"], c["content"], to_vector(v), page["content_hash"]))
            cur.execute("UPDATE web_pages SET indexed_hash = content_hash WHERE id = %s", (page["id"],))
        total_chunks += len(chunks)
        if verbose:
            print(f"[{n}/{len(pages)}] {len(chunks):>3} chunks  {page['url']}")

    with connect() as conn, conn.cursor() as cur:
        # record the result on the latest crawl run for the admin page
        cur.execute("""UPDATE crawl_runs SET chunks_added = %s
                       WHERE id = (SELECT max(id) FROM crawl_runs)""", (total_chunks,))
    stats = {"pages_indexed": len(pages), "chunks_added": total_chunks, "seconds": round(time.time() - t0, 1)}
    return stats


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    stats = run_index(rebuild="--rebuild" in sys.argv)
    print("\nSummary:", stats)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*), count(DISTINCT page_id) FROM content_chunks")
        chunks, pages = cur.fetchone()
    print(f"content_chunks now holds {chunks} passages from {pages} pages.")


if __name__ == "__main__":
    main()
