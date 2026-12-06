# CLAUDE.md

Rules for working in this repo. Setup and commands: README.md. Roadmap and decisions: PLAN.md.

- Stack: Python 3.12+ (developed on 3.14), src layout (`src/analyst`), Typer CLI `analyst`,
  pydantic, pytest, ruff. Install `pip install -e ".[dev]"`, test `pytest`, lint
  `ruff check . ; ruff format --check .`.
- Public repo: code, docs and commit messages in English. Public data only (company annual
  reports). No proprietary data, prompts or internal tool names from any employer.
- No RAG frameworks (LangChain, LlamaIndex, Haystack). Fusion, reranking, prompts and
  verification are plain Python. LanceDB is storage plus the two primitive searches (BM25, vector).
- Pipeline stages talk through the models in `src/analyst/models.py`. Change a contract on
  purpose, with tests, and update PLAN.md when a decision changes.
- Citations stay page-exact: chunks never span pages, and `page` is the 1-based PDF index, not
  the printed page label.
- Eval gold labels point to pages (`doc_id` and page), never to chunk ids.
- Claude calls: model from settings (default `claude-opus-5-5`), set `output_config.effort`
  explicitly, check `stop_reason == "refusal"` before reading content, and enable server-side
  fallbacks on interactive calls (the Batches API rejects them). Credentials come from the SDK's
  own resolution (`ant auth login` or `ANTHROPIC_API_KEY`), never from code.
- Cache every LLM call that doesn't depend on the user's question (table transcription, chunk
  context) on disk, keyed by input hash, prompt version and model.
- Tests and CI never call paid APIs or download models: inject fakes for the Claude client,
  embedder and reranker.
- Add a dependency in the commit whose code needs it. Torch-based packages
  (sentence-transformers) go in an optional extra, not in the core dependencies.
- Snowflake is optional (stages 3 and 4) and sits behind the same interface as the local
  backend. Nothing may require a Snowflake account to run.
- Generated data (`data/raw`, `data/parsed`, `data/index`) is git-ignored. Small curated files
  (`data/reports.yaml`, `evals/*.yaml`) are committed. Run `analyst` from the repo root.
- New report URLs: prefer the company site if it serves the PDF to a script, otherwise the
  company's Cision attachment (`mb.cision.com/Main/...`). Open the PDF and check company, year,
  language and that it is the full report before adding it. SEB's `dld/...?opendocument` links
  return an HTML page; use the `alldocsbyunid/.../$FILE/...pdf` link instead.
- A checksum mismatch means the published file changed. Check the eval page labels for that
  report before removing the old pin and downloading again.
- Update README.md, PLAN.md and this file in the same branch as the change they describe.
