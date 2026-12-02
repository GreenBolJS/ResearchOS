# ResearchOS — Current Status

Snapshot date: **2026-12-02**. Branch: `main`. HEAD: latest `main` commit (see
`git log -1`). Packaging is defined in `pyproject.toml`.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python application for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. It has a CLI and an optional localhost-only web UI. There is no
database, hosted service, or deployed HTTP API; web conversations are in memory.

- Test suite: **244 passed** (`python -m pytest -q`, exit 0), up from 230.
- The optional web UI (ADR-0008) is `researchos/web.py` plus `researchos/webui/`:
  a stdlib `ThreadingHTTPServer`, a JSON session API, and a vanilla HTML/CSS/JS
  frontend. It reuses `research_session()` and `answer_question()`, so multi-turn
  behavior, citations, and evidence checks match `--ask` / `--follow-up`. Each answer
  has a collapsible claim-level citation panel with per-claim verdicts, verified and
  rejected quotes, and claims the checker skipped. `researchos-web` is the console
  script; `python -m researchos.web` also works.
- Packaging is defined in `pyproject.toml`. `pip install -e ".[dev]"` installs the
  package, its runtime dependencies, the pytest extra, and the `researchos` /
  `researchos-eval` / `researchos-web` console scripts; `python -m` invocation is
  unchanged.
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
| Local web UI: first question + follow-ups | `web.py`, `webui/` | `tests/test_web.py` + browser check |
| JSON session API with error/credential mapping | `web.py` | `tests/test_web.py` |
| Claim-level citation detail and unchecked claims in the web UI | `web.py`, `webui/` | `tests/test_web.py` + synthetic browser check |
| HTTP handler routing, static serving, body limits | `web.py` | `tests/test_web.py` (in-process harness) |
| Bounded in-memory sessions, per-conversation lock | `web.py` | `tests/test_web.py` |
| Packaged static assets and `researchos-web` script | `webui/`, `pyproject.toml` | `tests/test_web.py` + wheel/install check |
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

Result: **244 passed in 0.23 s**, exit 0. Inventory: 241 `test_` functions in 16 files
(three parametrized cases add three collected tests). The suite is offline; it never
calls arXiv or Groq and never downloads embedding weights.

### Web UI check (2026-12-02)

`venv/bin/python -m researchos.web --port 8765` was started and checked with curl and
Chromium:

| Check | Result |
|---|---|
| `GET /api/health` | 200, `groq_configured: true`, model `openai/gpt-oss-120b` |
| `GET /` | 200 `text/html` |
| `GET /static/app.css`, `/static/app.js` | 200 with correct MIME types |
| Path traversal request | 404, no file served |
| Empty question `POST /api/sessions` | 400 with a readable error |
| Unknown conversation follow-up | 404 |
| Malformed JSON body | 400 |
| Empty state in Chromium | rendered; no console errors |
| Synthetic conversation in Chromium | citations, per-turn sources, source rail, and search plan rendered; no console errors |
| Claim-level panel (synthetic state in Chromium) | 1 panel, 2 verdict badges, 3 quotes (1 rejected), and unchecked-claim fallback rendered; no JS errors |

The synthetic checks inject a conversation object into page state (or patch `fetch`) so
the frontend runs without live arXiv or Groq calls. No live web question was completed
because `export.arxiv.org` returns HTTP 403.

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
| Live web question end to end | UI/API verified with fakes and HTTP checks; no live answer because arXiv API is blocked. |
| Web conversation persistence | Not implemented; sessions are in-memory and bounded to 25. |
| Live generated-query score after recovery and multi-title planning | Implemented and unit-tested; **blocked by arXiv 403**. TD-27/TD-28 stay open until a live run is recorded. |
| Held-out score | 8 questions loaded and disjointness-tested; never run live. |
| `--answers` under generated-query default | Unit-tested; last live answer baselines used the older default. |
| `--ask --full-text` end to end | Selection stage sampled on real texts; no full download + LLM run recorded. |
| `--summarize` | Unit-tested; no live run recorded. |
| PDF extraction quality on real papers | One real paper sampled for passage selection; broad quality not measured. |
| Citation checker accuracy | Works but errs both ways; no quantitative calibration. |
| Model selection | Model recorded in new logs; no pinned model. |

## 5. Not implemented

- Hosted/deployed service, multi-user access, authentication, or authorization.
- Web conversation persistence across restarts; sessions are memory-only.
- Desktop app, background jobs, streaming responses, or cancellation.
- Database, ORM, migrations (JSON files plus in-memory sessions only).
- Additional paper sources (Semantic Scholar, OpenAlex, PubMed).
- CI, linters, type checking.
- License decision (`../README.md` says "To be decided").
- Docker/deployment artifacts.

## 6. Verification performed (cumulative)

| Check | Command | Result |
|---|---|---|
| Full test suite | `venv/bin/python -m pytest -q` | 244 passed, exit 0 (2026-12-02) |
| Web tests | `venv/bin/python -m pytest tests/test_web.py -q` | 33 passed, exit 0 (2026-12-02) |
| Frontend JS syntax | `node --check researchos/webui/static/app.js` | exit 0 (2026-12-02) |
| Web server smoke | `python -m researchos.web --port 8765` + curl | health/static 200, bad input 400/404 (2026-12-02) |
| Editable install | `venv/bin/python -m pip install -e ".[dev]" --no-build-isolation` | exit 0; version 0.1.0 (2026-12-02) |
| Requirements alias | `venv/bin/python -m pip install -r requirements.txt --no-build-isolation` | exit 0 (2026-12-02) |
| Console scripts | `researchos --help`, `researchos-eval --help`, `researchos-web --help` | all exit 0 (2026-12-02) |
| Wheel contents | `pip wheel .` then `unzip -l` | wheel includes `web.py`, `webui/index.html`, and `webui/static/*` (2026-12-02) |
| Test inventory | `grep -c '^def test_' tests/*.py` | 229 functions in 16 files; 230 collected |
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
10. **The web server has no auth** and must stay on localhost. Conversations are
    memory-only, capped at 25, and lost on restart. Handler routing, static serving, and
    body limits now have in-process tests, but browser JavaScript still has no unit
    tests and is verified by synthetic browser checks only.
11. **Live web answers are unverified** because the first question still needs arXiv,
    which returns 403 from this network.

## 8. Recommended next milestone

The web UI milestone is complete for the current scope: it reuses the CLI pipeline,
renders claim-level citation details, and has both API and HTTP-handler tests, with
synthetic browser checks. TD-33 is closed. Do not add persistence or hosting until
the live retrieval path can be measured again.

When `export.arxiv.org` accepts requests again:

```bash
venv/bin/python -m researchos.evaluation --delay 5
venv/bin/python -m researchos.evaluation --file eval/heldout.json --delay 5
```

Record pooled recall, recall@k, MRR@k, nDCG@k, the per-question query lists, model, and
date in `EVALUATION.md`; then close TD-27/TD-28 only if the multi-paper and
near-miss questions improved. Do not tune on `eval/heldout.json`. After that, TD-25
(live `--ask --full-text` and `--summarize`) is the remaining P1 gap. A live web
question should be included in that check.
