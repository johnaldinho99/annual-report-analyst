# Annual Report Analyst

Ask questions about Swedish large-cap annual reports. Answers cite the exact PDF page, numbers
are checked against the cited text, and the system says so when the reports don't hold the
answer. Built eval-first: every retrieval and model choice is backed by a measurement.

| Stage | Content | Status |
|---|---|---|
| 1. RAG | PDF parsing with tables read by Claude, hybrid search, reranking, cited and verified answers | In progress |
| 2. Evals | 80 questions with gold pages: retrieval, correctness, faithfulness, refusals, cost, latency | Planned |
| 3. Experiments | Chunking, retrieval, reranking and model comparisons; Snowflake Cortex Search as managed baseline | Planned |
| 4. Agent | Chooses between document search and SQL over a KPI table (DuckDB or Snowflake) | Planned |
| 5. Demo | Streamlit on Hugging Face Spaces, evals in CI, tracing | Planned |

Design decisions and the stage 1 breakdown: [PLAN.md](PLAN.md).

## Architecture (stage 1 target)

```mermaid
flowchart LR
    pdf[Annual reports<br/>PDF] --> parse[Pages<br/>PyMuPDF]
    parse --> tables[Tables<br/>Claude vision]
    parse --> chunks[Chunks<br/>one page each]
    tables --> chunks
    chunks --> index[(LanceDB<br/>BM25 + vectors)]
    q[Question] --> search[Hybrid search<br/>RRF fusion]
    index --> search
    search --> rerank[Rerank<br/>cross-encoder]
    rerank --> llm[Claude<br/>cited answer]
    llm --> verify[Verify<br/>pages + numbers]
```

## Getting started

Requires Python 3.12 or later.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
analyst download
```

On macOS or Linux, activate with `source .venv/bin/activate`. Run `analyst` from the repo root.

## Commands

| Command | Does |
|---|---|
| `analyst info` | Show the version and the active settings |
| `analyst download` | Download the 16 reports to `data/raw/` (about 160 MB) and verify their sha256 |
| `analyst download --only seb --force` | Download one company (or one `doc_id`) again |
| `pytest` | Run the tests (no network, no API key) |
| `ruff check . ; ruff format --check .` | Lint and format check, same as CI |

## File structure

| Path | Purpose |
|---|---|
| `data/reports.yaml` | Manifest: company, fiscal year, language, URL and pinned sha256 per report |
| `data/raw/` | Downloaded PDFs, named `<doc_id>.pdf` (git-ignored) |
| `src/analyst/models.py` | Data contracts between pipeline stages: report, page, chunk, citation, answer |
| `src/analyst/ingest/manifest.py` | Load, validate and save the manifest |
| `src/analyst/ingest/download.py` | Streamed, verified downloads; never replaces a verified file |
| `src/analyst/config.py` | Settings from `ANALYST_*` environment variables or `.env` |
| `src/analyst/cli.py` | The `analyst` command |
| `tests/` | pytest suite |
| `.github/workflows/ci.yml` | Lint and tests on Python 3.12 and 3.14 for pull requests and `main` |
| `PLAN.md` | Roadmap, design decisions, stage 1 steps |
| `CLAUDE.md` | Working rules for Claude Code in this repo |

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ANALYST_DATA_DIR` | `data` | Downloaded PDFs, parsed pages and the index (git-ignored) |
| `ANALYST_MANIFEST_PATH` | `data/reports.yaml` | Report manifest |
| `ANALYST_GENERATION_MODEL` | `claude-opus-5-5` | Claude model for answers |
| `ANALYST_EMBEDDING_MODEL` | `Snowflake/snowflake-arctic-embed-l-v2.0` | Local embedding model |
| `ANALYST_RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Local cross-encoder reranker |

Copy `.env.example` to `.env` to override. Claude access, needed from stage 1 step 3:
`ant auth login` (Claude Console sign-in) or `ANTHROPIC_API_KEY`.

## Data

English editions of the FY2024 and FY2025 annual reports, 4,076 pages in total:

| Company | Sector | Pages 2024 | Pages 2025 |
|---|---|---|---|
| Volvo Group | Industrials | 220 | 232 |
| Atlas Copco | Industrials | 169 | 174 |
| Sandvik | Industrials | 160 | 180 |
| SKF | Industrials | 175 | 163 |
| Ericsson | Telecom equipment | 244 | 236 |
| SEB | Bank | 307 | 350 |
| Handelsbanken | Bank | 388 | 352 |
| Swedbank | Bank | 386 | 340 |

The reports are public PDFs from the companies' websites or their official press-release
attachments on Cision. They are downloaded at runtime and not redistributed in this repo. The
pinned sha256 makes sure page numbers in the eval labels refer to the same files for everyone.

## License

MIT
