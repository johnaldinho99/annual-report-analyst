# Plan

## Goal

Answer questions about Swedish large-cap annual reports with citations to the exact PDF page,
and say "not in the reports" when the answer isn't there. Then measure how often that holds.

Example questions:

- How does Volvo justify its provisions for expected credit losses in 2025?
- Compare Atlas Copco's and Sandvik's operating margin in 2025 and what management says about the outlook.
- Hur stor var SEB:s kreditförlustnivå 2025? (Swedish question, English report)
- What was H&M's gross margin in 2025? (H&M is not indexed: the system must decline)

## Principles

- **Precision before coverage.** Citations resolve to a PDF page and are checked. Numbers in an
  answer must appear in the cited text. Declining is the correct answer when the reports don't say.
- **Measure, then decide.** Chunking, retrieval and model choices are settled by eval runs
  (stages 2 and 3), not by defaults.
- **Own the core.** Fusion, reranking, prompts and verification are plain Python. No RAG framework.
- **Local first.** Runs on a laptop after `pip install`. The Claude API is the only paid
  dependency. Snowflake is optional.
- **Public data only.**

## Stages

| Stage | Scope | Done when |
|---|---|---|
| 1. RAG | Download, parse (tables via Claude vision), chunk, hybrid search, rerank, cited answers, verification | `analyst ask` answers the 20-question dev set; recall, verification rate and cost noted in the PR |
| 2. Evals | 80 questions with gold pages; retrieval, correctness, faithfulness, citation, refusal, cost and latency metrics | `analyst eval` writes the results table; LLM judge calibrated against ~40 hand labels |
| 3. Experiments | One factor at a time on the same test set: chunking, retrieval, reranking, models; Snowflake Cortex Search as managed baseline | Results table and decisions in README |
| 4. Agent | Tool loop that chooses between document search and SQL over a KPI table (DuckDB, optionally Snowflake) | Tool-choice accuracy measured on the eval set |
| 5. Demo and ops | Streamlit app on Hugging Face Spaces, eval smoke test in CI, tracing of cost and latency | Public demo link in README |

## Decisions

| Area | Choice | Why |
|---|---|---|
| Documents | English editions of the FY2024 and FY2025 annual reports (PDF) | Every OMXS30 company publishes one and anyone can check the answers. Swedish questions then test cross-lingual retrieval |
| Companies | Volvo, Atlas Copco, Sandvik, SKF, Ericsson, SEB, Handelsbanken, Swedbank (16 reports) | Two clusters, industrials and banks, so comparison questions make sense. The banks bring credit-risk disclosures |
| Text extraction | PyMuPDF | Fast and exact text layer, page labels, table detection. Licensed AGPL-3.0: fine for this open repo, noted for anyone reusing the code |
| Tables | Claude reads each table page (text layer and image) and writes Markdown tables | Financial tables have merged headers and multi-period columns that rule-based extractors break |
| Chunking | Structure-aware, inside one page, about 400 tokens (max 512), with a context header | Page-exact citations. The header restores company, year and section that chunking cuts off |
| Embeddings | Snowflake Arctic Embed L v2.0, run locally | Open (Apache-2.0), multilingual including Swedish, and one of the models Cortex Search uses |
| Store | LanceDB, embedded on disk | Vector and full-text (BM25) indexes in one table, no server |
| Fusion | Reciprocal rank fusion (k = 60) in own code | No score calibration between BM25 and cosine similarity; easy to explain and test |
| Reranking | Local cross-encoder `BAAI/bge-reranker-v2-m3` | Multilingual. CPU latency and quality gain are measured in stage 3 |
| Generation | Claude Opus 5.5 through the Anthropic Python SDK; chunks sent as `search_result` blocks with citations on | Native citations return result and block indices, which map back to chunk and page |
| Verification | Deterministic checks after every answer | Catches unsupported numbers and uncited answers without a second LLM call |
| Eval labels | Gold answers point to pages (`doc_id` and page), never to chunk ids | Chunking experiments don't invalidate the labels |
| Tooling | Python 3.12+ (developed on 3.14), pyproject, src layout, Typer, pydantic, pytest, ruff, GitHub Actions | Standard and light. Torch-based packages go in an optional extra so CI stays fast |

## Stage 1 data flow

```text
data/reports.yaml
   │ analyst download
   ▼
data/raw/<doc_id>.pdf ── analyst parse ──▶ data/parsed/<doc_id>.pages.jsonl
   │                                              │
   │ analyst tables (Claude, batch API)           │
   ▼                                              ▼
data/parsed/tables/ ────────────────────▶ chunks (one page each, context header)
                                                  │ analyst index
                                                  ▼
                                    data/index/ (LanceDB: vectors + BM25)
                                                  │
question ─▶ company/year filters ─▶ BM25 top 50 + dense top 50 ─▶ RRF ─▶ rerank ─▶ top 8
                                                  │
                                                  ▼
                                Claude (search_result blocks, citations on)
                                                  │
                                                  ▼
                    verify pages and numbers ─▶ answer with cited pages, cost, latency
```

## Stage 1 steps

Each step is one or a few small commits with tests. Develop on two reports (Volvo 2025 and
SEB 2025) and add the other 14 once step 7 works.

### 1. Manifest and download ✅

- `data/reports.yaml` with `company_id`, `company`, `fiscal_year`, `language`, `url`, `sha256`,
  validated by `ReportRef`.
- `analyst download`: fetch to `data/raw/<doc_id>.pdf`, skip files already present, pin the
  sha256 on first download and verify it after that.
- Tests: manifest validation; a checksum mismatch fails loudly.
- Result: 16 reports, 4,076 pages. Every URL was checked by opening the PDF (company, year,
  language, complete report). Company sites are used where they serve the PDF to a script;
  otherwise the company's own Cision attachment (Ericsson's and Swedbank's sites answer 403 to
  scripts, Handelsbanken's site builds its links in JavaScript, SEB 2025 came from the press
  release).

### 2. Page extraction

- PyMuPDF per page: text in reading order (two-column layouts), printed page label,
  `find_tables()` to flag pages with tables.
- Output `data/parsed/<doc_id>.pages.jsonl`, one `Page` per line.
- Read 10 random pages per report next to the PDF and note the failure cases (columns, charts,
  footnotes).

### 3. Table transcription with Claude

- Each flagged page goes to Claude as a one-page PDF `document` block, so the model sees both the
  text layer and the page image. Output: Markdown tables with title, units, currency and period
  columns.
- Cache on disk keyed by PDF sha256, page number, prompt version and model. No page is paid for
  twice.
- Run through the Message Batches API (half price; latency doesn't matter here).
- Numeric fidelity check: every number in a transcribed table must exist in the page's text
  layer. Report the share and list the pages below 100 %.
- Estimate the cost with token counting on 20 pages before the full run.

### 4. Chunking

- Split on headings and paragraphs. Tables become their own chunks, with the header row repeated
  when a table is split.
- Context header on every chunk, e.g. `Volvo | Annual Report 2025 | Credit risk | p. 112`.
- Tests: no chunk spans two pages, size limits hold, ids are deterministic.

### 5. Index

- Embed with Arctic Embed L v2.0 through sentence-transformers (queries with
  `prompt_name="query"`). Cache embeddings by text hash.
- LanceDB table with the chunk fields and the vector, plus a full-text index on the chunk text.
- `analyst index` rebuilds everything from the parsed pages.

### 6. Retrieval

- Company and year filters from the question: alias table ("Handelsbanken", "SHB",
  "Svenska Handelsbanken") and a year pattern.
- BM25 top 50 and dense top 50, fused with RRF, reranked by the cross-encoder, top 8 kept.
- `analyst search "<question>"` prints the ranking with each retriever's rank, for debugging.
- Tests: RRF on hand-made rankings; filter parsing.

### 7. Answer with citations

- One `search_result` block per chunk: `source` is the chunk id, `title` is
  `Volvo Annual Report 2025, p. 112`, content split into sentences (rows for tables). Claude cites
  whole blocks, so sentence blocks give sentence-level citations.
- System prompt: answer only from the results; state numbers with unit, currency and period; when
  the results don't contain the answer, reply with one fixed sentence that marks a refusal.
- Map each citation (`search_result_index` and block range) back to chunk and page, with a link
  to `url#page=N`.
- Log input and output tokens, cost and latency per question.
- `analyst ask "<question>"`.

### 8. Verification

- Extract the numbers in the answer, normalise formats (`1 234,5`, `1,234.5`, `SEK 12.3 bn`,
  `−4%`, `(1,234)`) and require each to appear in a cited passage.
- An answer without citations that isn't a refusal fails.
- Shown with the answer: verified, or the list of unsupported numbers.
- Numbers the model computes itself (differences, ratios) will be flagged. Stage 2 measures how
  often; stage 4 moves calculations to SQL so they become verifiable.

### 9. Dev set

- `evals/dev.yaml`: 20 questions, each with a short reference answer and gold pages, checked by
  hand against the reports. Mix: facts, numbers from tables, comparisons, explanations,
  3 unanswerable, 4 in Swedish.
- Stage 1 is done when the dev set runs end to end and recall@8 (a gold page among the 8 chunks
  sent to Claude), verification pass rate and cost per question are noted in the PR. The dev set
  seeds stage 2.

## Cost control

- Table transcription is the only large one-off cost: estimate it on a sample, then run it
  through the batch API.
- Set a monthly spend limit in the Claude Console.
- Cache every LLM call that doesn't depend on the user's question.
- Tests and CI never call paid APIs.

## Snowflake (optional)

The repo runs end to end without Snowflake. It appears where it adds a comparison worth measuring:

| Stage | Use | What it shows |
|---|---|---|
| 1 | Arctic Embed L v2.0, Snowflake's open embedding model, runs locally | Cortex Search can use the same model, so stage 3 compares retrieval pipelines rather than embeddings |
| 3 | Cortex Search service over the same chunks (hybrid search with semantic reranking) | Own hybrid retrieval vs a managed service on the same test set |
| 3 | `AI_PARSE_DOCUMENT` in LAYOUT mode on the table pages | Claude's table transcription vs Snowflake's parser, scored on the numeric questions |
| 4 | KPI tables loaded into Snowflake; the agent's SQL tool runs on DuckDB or Snowflake through one interface | The same agent on a local file and on a warehouse |

Practical notes:

- The trial lasts 30 days. AI features (Cortex) stay disabled until a card is added to the
  account; adding one doesn't end the trial.
- Pick AWS Europe Central 1 (Frankfurt) at sign-up. Cortex Search and all its embedding models
  run there, and the region can't be changed later.
- A Cortex Search service bills serving compute while it exists, even without queries: create
  it, run the eval, drop it.
- Do the Snowflake parts of stages 3 and 4 inside one trial window.
- Credentials in environment variables or `~/.snowflake/connections.toml`, never in the repo.

## Stages 2–5 (outline)

### Stage 2: Evals

- 80 questions, split into dev (30) and test (50). README reports the test set only, so tuning
  doesn't leak into the headline numbers. Types: fact, table number, comparison, multi-hop,
  explanation, unanswerable (~15 %), Swedish (~20 %).
- Questions are written from the reports, or drafted by Claude and edited by hand, without
  copying the report's wording (copied wording inflates BM25 recall).
- Metrics: recall@k and MRR of gold pages; answer correctness by an LLM judge with a rubric,
  calibrated against ~40 hand labels (agreement and Cohen's kappa reported); faithfulness (claims
  supported by the cited text) plus the deterministic number check; citation precision; refusal
  precision and recall; cost per question; latency p50 and p95.
- `analyst eval --set test` writes `evals/results/<run_id>.jsonl` and a Markdown summary.

### Stage 3: Experiments

Same test set, one factor at a time, with cost and latency next to quality:

- Chunking: fixed size, structure-aware, with context header, with LLM-written chunk context
  (contextual retrieval).
- Retrieval: BM25, dense, hybrid, hybrid with reranking. Swedish questions with and without
  query translation.
- Embeddings: Arctic Embed M v2.0 vs L v2.0.
- Reranker: none, cross-encoder, Claude.
- Tables: text layer only, Claude transcription, `AI_PARSE_DOCUMENT`.
- Generation: Opus 5.5, Sonnet 5.5 and Haiku 5.5 at different effort levels.
- Managed baseline: Snowflake Cortex Search.

### Stage 4: Agent

- KPI table (revenue, operating margin, EPS, dividend, CET1, credit loss ratio and more)
  extracted with Claude structured outputs. Every value keeps its source page; a sample is
  checked by hand.
- Tools: `search_reports(query, company, year)` and `query_kpis(sql)` (read-only; DuckDB by
  default, Snowflake as alternative backend).
- Agent loop on the Messages API in own code, with strict tool schemas. Anthropic's Managed
  Agents could host the loop instead, but this stage is about designing and evaluating it.
- Evals: tool-choice accuracy per question type, answer correctness, tool calls per question, cost.

### Stage 5: Demo and ops

- Streamlit chat on Hugging Face Spaces: cached answers for the example questions; free-text
  questions with the visitor's own API key, or a shared key behind a rate limit and spend cap.
- GitHub Actions: tests on every PR (in place from day one); an eval smoke test (10 questions)
  on PRs that touch retrieval or prompts; the full eval on manual dispatch.
- Tracing of tokens, cost and latency per call (Langfuse through OpenTelemetry).

## Open questions

- Final company list (eight proposed above).
- Share of Swedish questions in the eval set.
- Whether `bge-reranker-v2-m3` is fast enough on CPU; a smaller multilingual cross-encoder is
  the fallback.
