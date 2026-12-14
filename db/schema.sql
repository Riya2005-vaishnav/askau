-- AskAU database schema. {DIM} is replaced by EMBED_DIM when pipeline/init_db.py runs it.
CREATE EXTENSION IF NOT EXISTS vector;

-- One row per URL we know about.
CREATE TABLE IF NOT EXISTS web_pages (
    id            SERIAL PRIMARY KEY,
    url           TEXT UNIQUE NOT NULL,
    final_url     TEXT,                 -- after redirects
    title         TEXT,
    content_type  TEXT,                 -- html | pdf
    status        TEXT NOT NULL DEFAULT 'new',   -- ok | failed | duplicate | excluded
    http_status   INT,
    error         TEXT,
    content_text  TEXT,
    content_hash  TEXT,                 -- fingerprint of the text, finds duplicates and changes
    duplicate_of  INT REFERENCES web_pages(id) ON DELETE SET NULL,
    indexed_hash  TEXT,                 -- content_hash at the time we last indexed it
    first_seen    TIMESTAMPTZ DEFAULT now(),
    last_crawled  TIMESTAMPTZ,
    last_ok       TIMESTAMPTZ,          -- last successful fetch
    last_changed  TIMESTAMPTZ           -- last time the text actually changed
);

-- Passages (chunks) that search runs over.
CREATE TABLE IF NOT EXISTS content_chunks (
    id           SERIAL PRIMARY KEY,
    page_id      INT NOT NULL REFERENCES web_pages(id) ON DELETE CASCADE,
    chunk_index  INT NOT NULL,
    heading      TEXT,
    content      TEXT NOT NULL,
    embedding    vector({DIM}) NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS
                   (to_tsvector('english', coalesce(heading, '') || ' ' || content)) STORED,
    page_hash    TEXT,                  -- which version of the page this came from
    created_at   TIMESTAMPTZ DEFAULT now(),
    UNIQUE (page_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS content_chunks_embedding_idx
    ON content_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS content_chunks_tsv_idx ON content_chunks USING gin (tsv);

-- One row per crawl run (the admin page reads this).
CREATE TABLE IF NOT EXISTS crawl_runs (
    id           SERIAL PRIMARY KEY,
    started_at   TIMESTAMPTZ DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    status       TEXT NOT NULL DEFAULT 'running',  -- running | done | failed
    trigger      TEXT,                             -- manual | admin | schedule
    pages_total  INT DEFAULT 0,
    ok           INT DEFAULT 0,
    failed       INT DEFAULT 0,
    duplicate    INT DEFAULT 0,
    excluded     INT DEFAULT 0,
    changed      INT DEFAULT 0,
    chunks_added INT DEFAULT 0,
    notes        TEXT
);

-- Hand-verified fees. Answers about fees read numbers from here, never from the model.
CREATE TABLE IF NOT EXISTS fee_records (
    id             SERIAL PRIMARY KEY,
    product        TEXT NOT NULL,       -- e.g. "Digital Savings Account"
    fee_name       TEXT NOT NULL,       -- e.g. "Debit card annual fee"
    aliases        TEXT,                -- extra words people use, separated by ;
    amount         TEXT NOT NULL,       -- exactly as written in the source, e.g. "Rs. 199 + GST"
    conditions     TEXT,
    effective_date DATE,
    source_url     TEXT NOT NULL,
    source_title   TEXT,
    verified_by    TEXT,
    verified_on    DATE,
    UNIQUE (product, fee_name, effective_date)
);

-- Masked log of every question (for the quality report and Insight360).
CREATE TABLE IF NOT EXISTS query_logs (
    id               SERIAL PRIMARY KEY,
    ts               TIMESTAMPTZ DEFAULT now(),
    session_hash     TEXT,
    masked_question  TEXT,
    search_query     TEXT,
    language         TEXT,
    intent           TEXT,
    status           TEXT,
    top_similarity   REAL,
    latency_ms       INT,
    sources          JSONB,
    model            TEXT,
    input_tokens     INT,
    output_tokens    INT
);

-- Stored answers for repeated first-turn questions (instant replies on slow hardware).
-- Emptied after every content refresh, so an answer never outlives the pages it came from.
CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key   TEXT PRIMARY KEY,          -- language + normalised question
    response    JSONB NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT now(),
    hits        INT DEFAULT 0
);
