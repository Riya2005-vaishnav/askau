# AskAU: Part A (the "Brain")

Full guides: `docs/AskAU_PartA_Guide.pdf` (setup, testing) and `docs/AskAU_PartB_Guide.pdf` (server, widget, deployment).

Run every command from this `askau` folder.

## One-time setup
```
pip install -r requirements.txt
copy .env.example .env            # works as is for local development (Ollama)
docker compose up -d              # Postgres + pgvector on port 5433
python -m pipeline.init_db        # create tables
```

## Task by task

| Task | Command | Done when |
|---|---|---|
| 1 Crawl | `python -m pipeline.crawl` | web_pages mostly `ok` (31/31 on 14 Dec) |
| 2 Index | `python -m pipeline.index` | hundreds of rows in content_chunks (240 on 14 Dec) |
| 3 Search | `python -m scripts.search_eval` | right page in top 5 (15/15 on 14 Dec) |
| 4 Answer | `python -m scripts.ask "What is video KYC?"` | answer + source link |
| 5 Safety | `python -m scripts.safety_eval` | all pass (16/16 on 14 Dec) |
| 6 Language and memory | `python -m scripts.ask "What documents do I need to open a savings account?" "And for a senior citizen?" "Account kholne ke liye kya chahiye?"` | follow-up and Hinglish answered |
| 7 Fees | `python -m pipeline.load_fees --replace`, then `python -m scripts.fee_eval` | exact table value with `fee_record` badge (15/15 on 14 Dec, incl. follow-ups like "And for a student?"; 15 records from au.bank.in/service-fee, effective 5 Apr 2026) |
| AI model | Ollama running with `qwen2.5:3b`, then `python -m scripts.check_model` | test call and end-to-end answer succeed |
| Benchmark | `python -m benchmark.run_benchmark` | results table in `benchmark/results/summary_*.md`; fill `human_score` in the CSV |

The benchmark (`benchmark/questions.json`, 56 questions in 16 categories, English/Hinglish/Hindi) scores outcome,
refusal and escalation, retrieval relevance, citation accuracy, unsupported numbers, fee exactness and latency.
Re-run it after every change and after connecting the AI model; add questions as you find new cases.

Crawl more pages: `python -m pipeline.crawl --sitemap --include savings-account --include interest-rates --limit 80`, then `python -m pipeline.index`.
Refresh everything (for the daily job): `python -m pipeline.refresh`.

## AI model for development: Ollama (free, local, no AWS)
`.env` uses `LLM_PROVIDER=ollama` with `qwen2.5:3b` (1.9 GB, runs on the laptop CPU).
- Installed with `winget install -e --id Ollama.Ollama`; model downloaded with `ollama pull qwen2.5:3b`.
- The Ollama app must be running (it starts with Windows; otherwise run `ollama serve`).
- Check: `python -m scripts.check_model`.
- Speed on this laptop (CPU only): about 8-20 s for a new English question, 15-30 s for Hindi/Hinglish.
  Fee answers, refusals, greetings and **repeated questions** are instant (under 0.1 s).
- Before a demo run `python -m scripts.prefill_cache`: it answers `pipeline/common_questions.txt` in advance
  (about 15 s each), so those questions come back instantly. Stored answers are dropped on every refresh.
- Speed settings in `.env`: `LLM_PASSAGES` (3), `PASSAGE_WORDS` (180), `ANSWER_MAX_TOKENS` (220), `ANSWER_CACHE_SECONDS` (86400).
- Tried `qwen2.5:1.5b`: twice as fast but it confirmed a false fee claim, so it is not used.
- Known limits of this small model: weaker Hindi wording and it sometimes answers Hinglish questions in English.
  The facts, sources and safety checks are the same; Bedrock's models fix the wording at deployment.
- Without any model, `LLM_PROVIDER=none` quotes the best passage (badge `extract_only`).

## Connect the AI model for deployment: Amazon Bedrock (later)
The sandbox has **no access keys**: you sign in with SSO (participant guide, sections 3.1-3.2).

1. Install AWS CLI v2 once: `winget install -e --id Amazon.AWSCLI` (then open a new terminal).
2. `aws configure sso`: start URL from the guide, SSO region `ap-south-1`, your team account,
   role `TeamDeveloper`, client region `ap-south-1`, output `json`, profile name `team`.
3. `aws sso login --profile team` (repeat when the 8-hour session ends).
4. In `.env`: `LLM_PROVIDER=bedrock` (AWS_PROFILE=team and AWS_REGION=ap-south-1 are already set).
5. `python -m scripts.check_model` lists the models and `apac.` inference profiles you can use;
   copy one ID into `BEDROCK_MODEL_ID`, run it again, and it makes a test call.
6. Re-run `python -m scripts.safety_eval` and `python -m benchmark.run_benchmark`.

Cost: Bedrock on-demand bills per token only; every question's tokens are in `query_logs`.
Postgres and the search model run on your laptop, so they use none of the USD 100 budget.
Never put keys in code or Git (`.env` is in `.gitignore`); an OpenAI key belongs in AWS Parameter Store.

## How a question flows (api/engine/pipeline.py)
1. **Protect** (`safety.py`): mask card, Aadhaar, account numbers, OTP, PIN, CVV, PAN, phone and e-mail; block injection phrases (English and Hinglish).
2. **Understand** (`language.py`, `intent.py`, `memory.py`): detect en/hinglish/hi; normalise Hinglish and spelling; route secure-channel, fraud and human requests by rules; keep the last 4 turns; the model rewrites follow-ups into a standalone query.
3. **Retrieve** (`retrieve.py`): vector search (multilingual-e5-small) + Postgres keyword search, merged by RRF, at most 2 passages per page; weak best match → `not_found`.
4. **Answer** (`answer.py`): strict prompt contract, JSON output with passage citations. Fee questions read `fee_records` first (`fees.py`).
5. **Verify** (`answer.py`): citations must exist; every number in the answer must appear in the cited passages; no prompt leaks. Otherwise → `not_found` with the official link.

Every question is logged masked in `query_logs` (status, latency, sources, tokens) for the quality report and cost per question.

Handover to Person B: see [docs/CONTRACT.md](docs/CONTRACT.md).
