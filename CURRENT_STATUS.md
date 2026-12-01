# ResearchOS — Current Status

Snapshot date: **2026-12-01 local (2026-11-30 UTC)**. Branch: `main`. HEAD: latest
commit on `main`. Working tree: clean after the latest commit.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **157 passed** (`python -m pytest -q`, 0.11 s, exit 0).
- Live two-turn follow-up re-verified on 2026-12-01: exit 0, 11 sources reused,
  no re-search, logs contain `model`, `package_version`, and `unchecked_claims`.
- Live fixed-query evaluation verified with **no Groq credentials**: exit 0,
  1 question, recall 0.50 (the known weak over-smoothing question).
- Live `--answers` coverage baseline recorded on 2026-12-01 (14:26): 3 questions,
  answer coverage **2/8 (0.25)**, 12 claims, 8 supported (0.67), 0 unchecked, model
  `openai/gpt-oss-120b`. An earlier 14:18 run (13 claims, 0.46) predates coverage.
- Field-aware arXiv search (`au:`, `ti:`, `abs:`) is implemented and live-checked:
  canonical Transformer and GAN papers returned first.
- Still unverified live: `--summarize`, real PDF download/extract, `--full-text`.

## 2. Implemented and tested

| Capability | Module | Evidence |
|---|---|---|
| Immutable `Paper` record | `models.py` | `tests/test_models.py` |
| arXiv phrase search, `--sort`, result parsing | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| Field-aware search: `au:`, `ti:`, `abs:` with quoted values | `ingestion/arxiv_client.py` | tests + live field queries |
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
| Answer coverage: expected papers cited in the answer | `evaluation.py` | `tests/test_evaluation.py` |
| Rejected checker quotes shown with `--show-evidence` and logged | `agents/citations.py`, `storage/run_store.py` | `tests/test_citations.py`, `tests/test_run_store.py` |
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

### `--answers` coverage baseline (2026-12-01, 14:26 local)

```bash
python -m researchos.evaluation --answers --limit 3
```

Exit 0; 3 questions, 0 failed. Model `openai/gpt-oss-120b`. Two Groq 429s were
retried after 25 s each.

| Metric | Value |
|---|---|
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Answer coverage | 2/8 (0.25) |
| Coverage hits | 2/3 |
| Claims | 12 |
| Supported | 8 (0.67) |
| Verdicts | 8 supported, 2 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

An earlier 14:18 run (13 claims, 6 supported at 0.46) predates coverage; both runs are
recorded in `docs/EVALUATION.md` and are separate samples, not a trend. The first
question retrieved 10 papers but 0 of 6 expected papers, so its 0.80 support rate
measures answer/checker behavior, not retrieval quality.

### Field-query spot check (2026-12-01)

| Query | Top result |
|---|---|
| `ti:"attention is all you need"` | `1706.03762v7` Attention Is All You Need |
| `au:goodfellow ti:"generative adversarial networks"` | `1406.2661v1` Generative Adversarial Networks |

Both requests exited 0. These are spot checks, not a retrieval baseline.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| `--answers` evaluation baseline | Coverage recorded 2026-12-01 on 3 GNN questions: 2/8 (0.25), 12 claims, 8 supported (0.67), 0 unchecked. No cross-domain answer baseline yet. |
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
- Packaging (`pyproject.toml`), CI, linters, type checking.
- License decision (`README.md` says "To be decided").
- Docker/deployment artifacts.

## 6. Verification performed

| Check | Command | Result |
|---|---|---|
| Full test suite | `python -m pytest -q` | 157 passed, exit 0 |
| Live follow-up | two-turn `--ask ... --follow-up --log` | exit 0, fields confirmed |
| Live evaluation, no keys | `GROQ_API_KEY= GROQ_MODEL= ... --limit 1` | exit 0, recall 0.50 |
| Live `--answers` coverage | `python -m researchos.evaluation --answers --limit 3` | exit 0, coverage 0.25, support 0.67, 0 unchecked |
| Live field queries | `ti:"attention..."`, `au:goodfellow ti:"..."` | canonical papers first |
| Test inventory | `grep -c '^def test_' tests/*.py` | 157 functions in 13 files |
| Environment | `python -V` | 3.14.5 |
| Working tree | `git status --short` | clean after the current commit |

Not run: `--summarize`, real PDF download/extract, `--full-text` live.

## 7. Current risks

1. **Unjudged claims**: now visible, but the checker can still skip claims.
2. **Evaluation sample size**: coverage and support are measured, but only 3 GNN
   questions have a recorded answer baseline; no cross-domain answer run yet.
3. **Field hints are optional**: generated queries only use `au:`/`ti:` when the planner
   emits them, so canonical papers can still be buried.
4. **Unverified live paths**: summarizer, PDF extraction, `--full-text`.
5. **No packaging/CI**: regressions are caught only when someone runs pytest.

## 8. Recommended next milestone

Record a cross-domain `--answers` baseline (coverage plus support) so the metric is not
GNN-only. Then choose between the retrieval-depth experiment (TD-12) and section-aware
passage selection (TD-14) based on whether misses come from retrieval or from evidence
selection. TD-11 is closed; field syntax is available but the planner must use it.
