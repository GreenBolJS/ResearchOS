# ResearchOS — Current Status

Snapshot date: **2026-12-02**. Branch: `main`. HEAD: latest `main` commit (see
`git log -1`). Packaging is defined in `pyproject.toml`.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **211 passed** (`python -m pytest -q`, exit 0), up from 195.
- Packaging is defined in `pyproject.toml`. `pip install -e ".[dev]"` installs the
  package, its runtime dependencies, the pytest extra, and the `researchos` /
  `researchos-eval` console scripts; `python -m` invocation is unchanged.
- The evaluation now scores the path `--ask` actually runs: **LLM-generated queries are
  the default**. The shipped `eval/questions.json` no longer stores human-tuned queries,
  and the planner prompt no longer names evaluation papers (ADR-0007).
- The scorer reports pooled recall plus **recall@k, MRR@k, and nDCG@k** inside a
  retrieval budget (`--top-k`, default 10). Precision is intentionally not reported
  because the expected-ID lists are not exhaustive qrels.
- Query recovery is implemented: an empty query, or a `ti:` query with weak title
  coverage, is retried with OR semantics (`any_words`), and the relaxed candidates are
  ranked by title/abstract coverage. Multi-paper questions may plan up to five queries,
  including several `ti:` clauses. All requests, including recovery, share the arXiv
  pacing.
- `eval/heldout.json` adds 8 disjoint questions for a separate generalization check.
- A live re-score on 2026-12-02 is **blocked**: `export.arxiv.org` returns HTTP 403
  (IP-level robot block) for every API request, while the main site and PDF downloads
  still return 200. No current retrieval score exists; the last recorded generated-query
  baseline remains 13/18 hits and mean recall 0.65 (2026-12-01, pre-recovery).
- The planner itself was checked live on 2026-12-02 with Groq: all 18 questions produced
  4–5 queries, with multiple complete-title `ti:` queries for multi-paper questions.
- `--full-text` remains the two-stage hybrid pipeline from ADR-0006 (section-tagged
  chunks, BM25 + dense `all-MiniLM-L6-v2`, section weights, top 5 papers), live-sampled
  on two extracted texts.
- Still unverified live: end-to-end `--ask --full-text`, `--summarize`, and any
  `--answers` run under the new generated-query default.

## 2. Implemented and tested

| Capability | Module | Evidence |
|---|---|---|
| Immutable `Paper` record | `models.py` | `tests/test_models.py` |
| arXiv phrase search, `--sort`, result parsing | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| Field-aware search: `au:`, `ti:`, `abs:` with quoted values | `ingestion/arxiv_client.py` | tests + live field queries |
| All-words, quoted-phrase, and `any_words` OR query building | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| User-Agent header on every arXiv request | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| arXiv timeout/429/5xx retries with backoff | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| Explicit `ArxivBlockedError` for HTTP 403, no retry | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| PDF download, cache, safe filenames, atomic replace | `ingestion/pdf_downloader.py` | `tests/test_pdf_downloader.py` |
| PDF text extraction and empty/scanned detection | `processing/pdf_text.py` | `tests/test_pdf_text.py` |
| Keyword passage ranking and reference stripping (legacy selector) | `processing/passages.py` | `tests/test_passages.py` |
| Structure-aware chunking and section tags | `processing/chunking.py` | `tests/test_chunking.py` |
| Hybrid BM25 + dense ranking with section weights | `processing/hybrid.py` | `tests/test_hybrid.py` + live sample |
| Per-paper LLM summary with cache, 12k-char truncation | `processing/summarizer.py` | `tests/test_summarizer.py` |
| Groq client with 429 and empty-reply retry, typed errors | `llm/groq_client.py` | `tests/test_groq_client.py` |
| `--ask` pipeline: plan → gather → answer → renumber → check → annotate | `agents/research_agent.py` | tests + live runs |
| Query dedupe, 5-query cap, multiple landmark titles | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Query recovery with OR search and coverage reranking | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Pacing across normal and recovery requests | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Citation renumbering, quote parsing/verification, verdicts | `agents/citations.py` | tests + live runs |
| Checker coverage reporting (`unchecked_claims`, warning) | `agents/research_agent.py`, `storage/run_store.py` | test + live field |
| Full-text excerpts for top 5 papers via hybrid ranking | `agents/research_agent.py`, `processing/chunking.py`, `processing/hybrid.py` | `tests/test_research_agent.py` + live sample |
| Run logging with model/version/passage-score provenance | `storage/run_store.py` | tests + live run |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Generated-query evaluation as the default path | `evaluation.py` | `tests/test_evaluation.py` |
| Pooled recall plus recall@k/MRR@k/nDCG@k | `evaluation.py` | `tests/test_evaluation.py` |
| `--fixed-queries` offline diagnostic only | `evaluation.py` | `tests/test_evaluation.py` |
| `--answers` counts unchecked claims in the denominator | `evaluation.py` | `tests/test_evaluation.py` |
| Answer coverage: expected papers cited in the answer | `evaluation.py` | `tests/test_evaluation.py` |
| Disjoint 8-question held-out set, no tuned queries | `eval/heldout.json` | `tests/test_evaluation.py` |
| Interactive follow-ups reusing loaded sources | `main.py`, `agents/research_agent.py` | tests + live runs |

## 3. Verification on 2026-12-02

### Test suite

```bash
venv/bin/python -m pytest -q
```

Result: **211 passed in 0.14 s**, exit 0. Inventory: 211 `test_` functions in 15 files.
The suite is offline; it never calls arXiv or Groq and never downloads embedding weights.

### LLM planner check (Groq reachable, arXiv not)

`/tmp/planner_check.py` called `generate_queries()` on all 18 dev questions with the
local Groq credentials (`openai/gpt-oss-120b`), without touching arXiv. Exit 0.

| Observation | Result |
|---|---|
| Questions producing 4–5 queries | 18/18 |
| Questions with a `ti:` query | 16/18 |
| Multi-title questions | 5 questions planned 2 `ti:` clauses: `over-smoothing-approaches`, `residual-connections`, `gnn-architectures`, `deep-gnn-limits`, `deep-q-networks` |
| Near-miss titles still emitted | `ti:"Generative Adversarial Nets"`, `ti:"An Image is Worth 16x16 Pixels"` earlier sample |

The near-miss titles are exactly what recovery now handles in code. The full query list
is in the session log `/tmp/planner-dev.txt` and summarized in `HANDOFF.md`.

### arXiv API block

| Check | Result |
|---|---|
| `https://export.arxiv.org/api/query?...` (curl, requests) | **403 Forbidden** |
| Same with a browser User-Agent and Atom `Accept` header | 403 |
| Same over IPv6, and over plain HTTP following redirects | 403 |
| `https://export.arxiv.org/pdf/1706.03762` | 200 |
| `https://arxiv.org/abs/1706.03762` | 200 |
| `https://export.arxiv.org/oai2?verb=Identify` | 301 → `oaipmh.arxiv.org`, 200 |

This is an external IP/robot block on the API path, not a rate limit and not a code
regression. The evaluator reports it as a failed question and exits 1 rather than
scoring zeros.

### Recorded baselines (historical; details in `EVALUATION.md`)

| Date | Mode | Result |
|---|---|---|
| 2026-11-30 | Retrieval, stored fixed queries | 18/18 hits, mean recall 0.88 |
| 2026-12-01 | Retrieval, generated queries, pre-recovery | 13/18 hits, mean recall 0.65 |
| 2026-12-01 | Retrieval, generated queries, 4-question cross-domain | 4/4 hits, mean recall 1.00 |
| 2026-12-01 | `--answers`, 3 GNN questions | coverage 2/8 (0.25), 12 claims, 8 supported (0.67) |
| 2026-12-01 | `--answers`, 4 cross-domain questions | coverage 1/4 (0.25), 20 claims, 12 supported (0.60) |

The fixed-query 18/18 number is **not** comparable to current runs: those strings were
tuned against the expected papers. The 4/4 cross-domain sample is landmark-heavy and
did not generalize to 18 questions. No baseline uses the new recall@k/MRR/nDCG metrics
yet; the next live run will record them.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| Live generated-query score after recovery and multi-title planning | Implemented and unit-tested; **blocked by arXiv 403**. TD-27/TD-28 stay open until a live run is recorded. |
| Held-out score | 8 questions loaded and disjointness-tested; never run live. |
| `--answers` under generated-query default | Unit-tested; last live answer baselines used the older default. |
| `--ask --full-text` end to end | Selection stage sampled on real texts; no full download + LLM run recorded. |
| `--summarize` | Unit-tested; no live run recorded. |
| PDF extraction quality on real papers | One real paper sampled for passage selection; broad quality not measured. |
| Citation checker accuracy | Works but errs both ways; no quantitative calibration. |
| Model selection | Model recorded in new logs; no pinned model. |

## 5. Not implemented

- Web/desktop UI, server, REST API.
- Database, ORM, migrations (JSON files only).
- User accounts, auth, multi-user support.
- Additional paper sources (Semantic Scholar, OpenAlex, PubMed).
- CI, linters, type checking.
- License decision (`../README.md` says "To be decided").
- Docker/deployment artifacts.

## 6. Verification performed (cumulative)

| Check | Command | Result |
|---|---|---|
| Full test suite | `venv/bin/python -m pytest -q` | 211 passed, exit 0 (2026-12-02) |
| Editable install | `venv/bin/python -m pip install -e ".[dev]" --no-build-isolation` | exit 0; version 0.1.0 (2026-12-02) |
| Requirements alias | `venv/bin/python -m pip install -r requirements.txt --no-build-isolation` | exit 0 (2026-12-02) |
| Console scripts | `venv/bin/researchos --help`, `venv/bin/researchos-eval --help` | both exit 0 (2026-12-02) |
| Test inventory | `grep -c '^def test_' tests/*.py` | 211 functions in 15 files |
| Live planner | `generate_queries` on 18 questions via Groq | exit 0, 4–5 queries each |
| arXiv API | `curl .../api/query` | 403 (blocked, 2026-12-02) |
| Live follow-up | two-turn `--ask ... --follow-up --log` | exit 0, fields confirmed (2026-12-01) |
| `--answers` coverage | `python -m researchos.evaluation --answers --limit 3` | exit 0, coverage 0.25, support 0.67 (2026-12-01) |
| Retrieval depth | cross-domain subset, `--per-query 4` and `8` | both 4/4, recall 1.00 (2026-12-01) |
| Hybrid selection | two extracted texts, real MiniLM weights | 80 chunks scored (2026-12-01) |
| Field queries | `ti:"attention..."`, `au:goodfellow ...` | canonical papers first (2026-12-01) |
| Environment | `python -V` | 3.14.5 |

Not run: live generated-query retrieval on 2026-12-02, held-out evaluation,
`--summarize`, end-to-end `--ask --full-text`.

## 7. Current risks

1. **The live score is unknown.** Recovery and multi-title planning are tested only
   against fakes; arXiv 403 prevents measuring whether they improve the 13/18 baseline.
   Do not quote an improved score until a real run is recorded.
2. **Unjudged claims**: visible and retried, but the checker can still skip claims.
3. **Evaluation labels are incomplete.** Expected IDs are a sample, so recall is a lower
   bound and precision would be misleading (KI-28).
4. **Generated queries vary** at temperature 0.2; record model, date, queries, and all
   pooled/budgeted metrics with every run.
5. **Query recovery can add noise.** A bad relaxation is visible in the queries and
   missing IDs, but it is not filtered by an LLM judge.
6. **arXiv availability is external.** HTTP 403 is an IP-level block; HTTP 429 is a rate
   limit. The client now distinguishes them (KI-11).
7. **Unverified live paths**: end-to-end `--full-text` and `--summarize` (TD-25).
8. **No CI**: regressions are caught only when someone runs pytest. Packaging exists,
   but nothing runs the suite automatically.
9. **Hybrid retrieval cost**: top 5 papers can add ~15,000 characters to the answer
   prompt; `--full-text` imports `torch` and downloads a ~90 MB model on first use.

## 8. Recommended next milestone

When `export.arxiv.org` accepts requests again:

```bash
venv/bin/python -m researchos.evaluation --delay 5
venv/bin/python -m researchos.evaluation --file eval/heldout.json --delay 5
```

Record pooled recall, recall@k, MRR@k, nDCG@k, the per-question query lists, model, and
date in `EVALUATION.md`; then close TD-27/TD-28 only if the multi-paper and
near-miss questions improved. Do not tune on `eval/heldout.json`. After that, TD-25
(live `--ask --full-text` and `--summarize`) is the remaining P1 gap.
