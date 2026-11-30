# ResearchOS — Current Status

Snapshot date: **2026-12-01 local (2026-11-30 UTC)**. Branch: `main`. HEAD: commit
adding checker coverage reporting and run metadata. Working tree: clean after that
commit.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **139 passed** (`python -m pytest -q`, 0.16 s, exit 0).
- Live two-turn follow-up verified on 2026-12-01 local: exit 0, same 12 sources
  reused, no re-search, both run logs written.
- Partial checker replies are now surfaced: unchecked claim numbers are named in a
  warning and recorded in the run log.
- Run logs now record `model` and `package_version` (`researchos.__version__`).
- Still unverified live: `--summarize`, real PDF download/extract, full evaluation.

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
| `--ask` pipeline: plan → gather → answer → renumber → check → annotate | `agents/research_agent.py` | tests + live run |
| Citation renumbering, quote parsing, quote verification, verdicts | `agents/citations.py` | tests + live run |
| Checker coverage reporting (`unchecked_claims`, warning) | `agents/research_agent.py`, `storage/run_store.py` | `tests/test_research_agent.py` |
| Full-text excerpts for top 2 papers | `agents/research_agent.py`, `processing/passages.py` | `tests/test_research_agent.py` |
| Run logging with model/version provenance | `storage/run_store.py` | `tests/test_run_store.py`, `tests/test_research_agent.py` |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Golden-set recall and verdict metrics | `evaluation.py` | `tests/test_evaluation.py` |
| Interactive follow-ups reusing loaded sources | `main.py`, `agents/research_agent.py` | tests + live two-turn run |

## 3. Live verification (2026-12-01 local)

Initial question: "What are the main approaches to reducing over-smoothing in graph
neural networks?" Follow-up: "How do residual connections help with over-smoothing?"

| Metric | Turn 1 | Follow-up |
|---|---|---|
| arXiv searches | 3 | 0 |
| Unique sources | 12 | 12 (reused) |
| Cited | 7 | 4 |
| Checker verdicts | 1 supported, 2 unverified, 3 unchecked | 2 supported, 2 partial, 1 unsupported |
| Run log | written | written |

Two Groq 429s were retried successfully (25 s each). Exit 0.

The 3 unchecked claims from turn 1 motivated the coverage fix. The new warning and
`unchecked_claims` log field are covered by unit tests; the live question has not been
re-run since the change.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| `--answers` evaluation baseline | Harness exists; no recorded baseline (no run performed) |
| PDF extraction quality on real papers | Mechanism tested with synthetic PDFs; real-paper quality not measured |
| Summaries on live papers | Unit-tested with fakes; no live `--summarize` run recorded |
| Citation checker accuracy | Works but errs both ways; no quantitative calibration |
| Checker coverage | Partial replies are now visible, but still unjudged by the model |
| Model selection | Model is recorded in new logs; no pinned model and old logs lack it |

## 5. Not implemented

- Web/desktop UI, server, REST API.
- Database, ORM, migrations (JSON files only).
- User accounts, auth, multi-user support.
- Additional paper sources (Semantic Scholar, OpenAlex, PubMed).
- Author/title-aware arXiv search (`au:`) — identified improvement, not built.
- Answer-coverage metric.
- Packaging (`pyproject.toml`), CI, linters, type checking.
- License decision (`README.md` says "To be decided").
- Docker/deployment artifacts.

## 6. Verification performed

| Check | Command | Result |
|---|---|---|
| Full test suite | `python -m pytest -q` | 139 passed, exit 0 |
| Live follow-up | two-turn `--ask ... --follow-up --show-evidence --log` | exit 0, logs valid |
| Test inventory | `grep -c '^def test_' tests/*.py` | 139 functions in 13 files |
| Environment | `python -V` | 3.14.5 |
| Working tree | `git status --short` | clean after the current commit |

Not run: `--summarize`, real PDF download/extract, evaluation, `--full-text` live,
and no live re-run after the coverage change.

## 7. Current risks

1. **Unjudged claims**: now visible, but the checker can still skip claims entirely.
2. **Evaluation blind spots**: retrieval measured; answer coverage not; no baseline.
3. **Unverified live paths**: summarizer, PDF extraction, evaluation.
4. **Credential coupling**: evaluation refuses fixed-query retrieval without Groq keys.
5. **No packaging/CI**: regressions are caught only when someone runs pytest.

## 8. Recommended next milestone

Remove the evaluation credential requirement for fixed-query retrieval (TD-05), then
record an `--answers` baseline with the model name and date (TD-06). After that, start
author/title-aware arXiv search (TD-11) and re-run the live question to confirm the
new unchecked-claim warning in real output.
