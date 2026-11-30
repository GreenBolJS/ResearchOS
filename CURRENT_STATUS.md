# ResearchOS — Current Status

Snapshot date: **2026-11-30**. Branch: `main`. HEAD: follow-up completion commit
(directly after documentation commit `ee1c1ca`). Working tree: **clean**.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **138 passed** (`python -m pytest -q`, 0.15 s, exit 0) on 2026-11-30.
- Follow-up mode (`--follow-up`) is committed and covered by 14 tests, including
  error and exit paths.
- Live network/LLM paths were **not** exercised; verification was code inspection
  plus the offline test suite.

## 2. Implemented and tested

| Capability | Module | Evidence |
|---|---|---|
| Immutable `Paper` record | `models.py` | `tests/test_models.py` |
| arXiv phrase search, `--sort`, result parsing | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| Agent all-words queries with hyphen aliases | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| arXiv timeout/429/5xx retries with backoff | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| PDF download, cache, safe filenames, atomic replace | `ingestion/pdf_downloader.py` | `tests/test_pdf_downloader.py` |
| PDF text extraction and empty/scanned detection | `processing/pdf_text.py` | `tests/test_pdf_text.py` |
| Keyword passage ranking and reference stripping | `processing/passages.py` | `tests/test_passages.py` |
| Per-paper LLM summary with cache, 12k-char truncation | `processing/summarizer.py` | `tests/test_summarizer.py` |
| Groq client with 429 retry and typed errors | `llm/groq_client.py` | `tests/test_groq_client.py` |
| `--ask` pipeline: plan → gather → answer → renumber → check → annotate | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Citation renumbering, quote parsing, quote verification, verdicts | `agents/citations.py` | `tests/test_citations.py` |
| Full-text excerpts for top 2 papers | `agents/research_agent.py`, `processing/passages.py` | `tests/test_research_agent.py` |
| Run logging to `data/runs/` | `storage/run_store.py` | `tests/test_run_store.py` |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Golden-set recall and verdict metrics | `evaluation.py` | `tests/test_evaluation.py` |
| Interactive follow-ups reusing loaded sources | `main.py`, `agents/research_agent.py` | `tests/test_main.py`, `tests/test_research_agent.py` |

## 3. Partially implemented / needs verification

| Item | State |
|---|---|
| Live follow-up run | Logic and error paths are tested with fakes; no real two-turn session recorded (TD-02) |
| Follow-up log semantics | Logs store session-wide papers/queries per turn; decision still open (TD-04, KI-14) |
| `--answers` evaluation baseline | Harness exists; no recorded baseline in docs (no run performed) |
| PDF extraction quality on real papers | Mechanism tested with synthetic PDFs; real-paper quality not measured |
| Citation checker accuracy | Works, but demonstrably both lenient and harsh; no quantitative calibration |
| Model selection | `GROQ_MODEL` is free text in `.env`; no pinned/tested model, no model metadata in run logs |

## 4. Not implemented

- Web/desktop UI, server, REST API.
- Database, ORM, migrations (JSON files only).
- User accounts, auth, multi-user support.
- Additional paper sources (Semantic Scholar, OpenAlex, PubMed).
- Author/title-aware arXiv search (`au:`) — identified improvement, not built.
- Answer-coverage metric.
- Packaging (`pyproject.toml`), CI, linters, type checking.
- License decision (`README.md` says "To be decided").
- Docker/deployment artifacts.

## 5. Verification performed for this snapshot

| Check | Command | Result |
|---|---|---|
| Full test suite | `python -m pytest -q` | 138 passed, exit 0 |
| Test inventory | `grep -c '^def test_' tests/*.py` | 138 test functions in 13 files |
| Environment | `python -V` | 3.14.5 |
| Repo history | `git log --oneline` | Documentation commit plus follow-up completion commit |
| Working tree | `git status --short` | clean after the follow-up commit |

Not run: live arXiv search, live Groq calls, `--ask`, `--follow-up`, evaluation
runs, download/extract against real PDFs. Do not treat those paths as verified.

## 6. Documentation state

Committed in `ee1c1ca`: `AGENTS.md`, rewritten `context.md`,
`IMPLEMENTATION_PLAN.md`, `CURRENT_STATUS.md`, `HANDOFF.md`, `CHANGELOG.md`,
`TODO.md`, and the `docs/` set including five ADRs. Status files were updated again
with the follow-up completion.

## 7. Current risks

1. **Untested live paths**: unit tests use fakes; provider/API drift could break usage.
2. **Evaluation blind spot**: retrieval is measured; answer coverage is not.
3. **Log semantics**: follow-up logs can be misread as per-turn retrieval.
4. **Credential coupling**: evaluation refuses to start without Groq keys even for
   fixed-query retrieval runs that make no LLM call.
5. **No packaging/CI**: regressions are caught only when someone runs pytest.

## 8. Recommended next milestone

Run a live two-turn `--follow-up` smoke test and record the transcript (TD-02), then
settle follow-up log semantics (TD-04). After that, begin Phase 2 with author/title-aware
arXiv search (TD-11).
