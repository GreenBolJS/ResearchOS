# ResearchOS — Current Status

Snapshot date: **2026-12-01 local (2026-11-30 UTC)**. Branch: `main`. HEAD: commit
making answer evaluation count unchecked claims. Working tree: clean after that commit.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **143 passed** (`python -m pytest -q`, 0.13 s, exit 0).
- Live two-turn follow-up re-verified on 2026-12-01: exit 0, 11 sources reused,
  no re-search, logs contain `model`, `package_version`, and `unchecked_claims`.
- Live fixed-query evaluation verified with **no Groq credentials**: exit 0,
  1 question, recall 0.50 (the known weak over-smoothing question).
- Still unverified live: `--summarize`, real PDF download/extract, `--answers`.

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
| `--ask` pipeline: plan → gather → answer → renumber → check → annotate | `agents/research_agent.py` | tests + live runs |
| Citation renumbering, quote parsing, quote verification, verdicts | `agents/citations.py` | tests + live runs |
| Checker coverage reporting (`unchecked_claims`, warning) | `agents/research_agent.py`, `storage/run_store.py` | test; live field confirmed |
| Full-text excerpts for top 2 papers | `agents/research_agent.py`, `processing/passages.py` | `tests/test_research_agent.py` |
| Run logging with model/version provenance | `storage/run_store.py` | tests + live run |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Golden-set recall and verdict metrics | `evaluation.py` | `tests/test_evaluation.py` |
| Credential-free fixed-query retrieval evaluation | `evaluation.py` | tests + live run |
| `--answers` evaluation counts unchecked claims in the denominator | `evaluation.py` | `tests/test_evaluation.py` |
| Interactive follow-ups reusing loaded sources | `main.py`, `agents/research_agent.py` | tests + live runs |

## 3. Live verification

### Two-turn follow-up (2026-12-01, 01:17–01:18 local)

Same questions as the earlier run; `--follow-up --log`, no `--show-evidence`.

| Metric | Turn 1 | Follow-up |
|---|---|---|
| arXiv searches | 3 | 0 |
| Unique sources | 11 | 11 (reused) |
| Cited | 7 | 3 |
| Checker verdicts | 4 supported, 2 partial, 0 unchecked | 2 supported, 2 partial, 0 unchecked |
| Run log | written | written |

Exit 0; two Groq 429s retried after 25 s each. Both logs contain
`"model": "openai/gpt-oss-120b"`, `"package_version": "0.1.0"`, and
`"unchecked_claims": []`. Because the checker judged every claim this time, the
unchecked warning did not fire; the warning path remains unit-tested only.

### Credential-free retrieval evaluation (2026-12-01)

```bash
GROQ_API_KEY= GROQ_MODEL= python -m researchos.evaluation --limit 1 --delay 0
```

Exit 0. One question, 12 papers retrieved, 3 of 6 expected found, recall 0.50,
no LLM call. `--answers`, `--generated-queries`, or a question without fixed queries
still requires credentials and says so.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| `--answers` evaluation baseline | Harness exists; no recorded baseline (no run performed). Unchecked claims now stay in the support-rate denominator. |
| PDF extraction quality on real papers | Mechanism tested with synthetic PDFs; real-paper quality not measured |
| Summaries on live papers | Unit-tested with fakes; no live `--summarize` run recorded |
| Citation checker accuracy | Works but errs both ways; no quantitative calibration |
| Checker coverage | Partial replies are visible; claims can still be unjudged by the model |
| Model selection | Model recorded in new logs; no pinned model and old logs lack it |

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
| Full test suite | `python -m pytest -q` | 143 passed, exit 0 |
| Live follow-up | two-turn `--ask ... --follow-up --log` | exit 0, fields confirmed |
| Live evaluation, no keys | `GROQ_API_KEY= GROQ_MODEL= ... --limit 1` | exit 0, recall 0.50 |
| Test inventory | `grep -c '^def test_' tests/*.py` | 143 functions in 13 files |
| Environment | `python -V` | 3.14.5 |
| Working tree | `git status --short` | clean after the current commit |

Not run: `--summarize`, real PDF download/extract, `--answers`, `--full-text` live.

## 7. Current risks

1. **Unjudged claims**: now visible, but the checker can still skip claims.
2. **Evaluation blind spots**: retrieval measured; answer coverage not; no baseline.
3. **Unverified live paths**: summarizer, PDF extraction, `--answers`.
4. **No packaging/CI**: regressions are caught only when someone runs pytest.

## 8. Recommended next milestone

Record an `--answers` baseline with the model name and date (TD-06). The support-rate
denominator now includes unchecked claims, so the baseline will not overstate coverage.
Then add the answer-coverage metric (TD-07) and surface rejected checker quotes (TD-08).
After that, start author/title-aware arXiv search (TD-11); it targets the same weak
questions seen in the 0.50 retrieval run.
