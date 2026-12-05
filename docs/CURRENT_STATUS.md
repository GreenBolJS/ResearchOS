# ResearchOS — Current Status

Snapshot date: **2026-12-06**. Branch: `main`. HEAD: latest `main` commit (see
`git log -1`). Packaging is defined in `pyproject.toml`.

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python application for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. It has a CLI and an optional localhost-only web UI. There is no
database, hosted service, or deployed HTTP API; web conversations are in memory.

- Test suite: **268 passed** (`python -m pytest -q`, exit 0), up from 250.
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
- Query hygiene is enforced in code: `generate_queries()` rejects chat replies,
  question/exclamation lines, phrases with no content words, and overlong plain phrases
  instead of sending them to arXiv. Complete-title `ti:` / `au:` field queries are exempt
  from the question and word-count filters. This came from a live web run where the
  planner echoed "Hello! How can I help you today?…" and the pipeline searched that
  sentence.
- A transient arXiv timeout on one query no longer fails the whole session:
  `gather_papers()` warns, continues with the remaining queries, and returns the papers
  already found; it raises only if every query failed. A timed-out recovery search keeps
  the original title results. This was prompted by a live 502 caused by a 10 s read
  timeout on the second of five queries.
- A **live web question and follow-up completed** on 2026-12-04: 17 sources retrieved,
  8 cited, claim-level checks rendered, and the follow-up answered from the loaded
  sources without re-searching. `export.arxiv.org/api/query` returned HTTP 200 again.
- Scored generated-query runs are recorded with `--delay 15` and
  `openai/gpt-oss-120b`. The latest dev run (2026-12-06, title priority + deeper title
  fetch) completed 17/18 questions; the last failed on Groq's daily token limit before
  planning. It scored **13/17 hits, mean recall 0.71, recall@10 0.69, MRR@10 0.50,
  nDCG@10 0.50**, and the LLM relevance judge measured **precision 0.44, precision@10
  0.47**. On the same day, before the ranking fixes, the dev run scored 16/18 hits, mean
  recall 0.80, recall@10 0.56, MRR@10 0.14, nDCG@10 0.24 (precision 0.44/0.44). Pooled
  recall moved with planner variance, while ranking metrics rose consistently. The
  latest held-out run remains 2026-12-05: 7/8 hits, mean recall 0.88, recall@10 0.63,
  MRR@10 0.23, nDCG@10 0.32; a post-fix held-out run is blocked by the Groq daily token
  limit. All LLM queries and per-question results are in `EVALUATION.md`.
- Evaluation now supports `--judge` (LLM relevance grading with precision and
  precision@k), `--show-papers` (retrieved titles/URLs), and `--output PATH` (durable
  JSON run record with metadata, options, summary, queries, papers, and metrics).
- Ranking fixes from the 2026-12-06 diagnosis: papers from an exact `ti:` query are
  placed at the front of the pool, a paper first found by a broad query is promoted when
  a later title query confirms it, and title queries fetch 10 results and sort
  exact-title matches first. The latest scored run moved Transformer, RAG, PPO,
  Graph-attention, and Anderson-localization to rank 1. In the controlled diagnostic,
  duplicate promotion moved RAG from 11 to 1 and diffusion from 14 to 1. Planner output
  now also normalizes Unicode dashes to `-`; the dash fix is unit-tested but not yet in
  a scored run.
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
| Query hygiene: reject chat replies, questions, and overlong plain phrases | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Per-query tolerance: one timeout does not abort the whole search | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Query recovery with OR search and coverage reranking | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Pacing across normal and recovery requests | `agents/research_agent.py` | `tests/test_research_agent.py` |
| Citation renumbering, quote parsing/verification, verdicts | `agents/citations.py` | tests + live runs |
| Checker coverage reporting (`unchecked_claims`, warning) | `agents/research_agent.py`, `storage/run_store.py` | test + live field |
| Full-text excerpts for top 5 papers via hybrid ranking | `agents/research_agent.py`, `processing/chunking.py`, `processing/hybrid.py` | `tests/test_research_agent.py` + live sample |
| Run logging with model/version/passage-score provenance | `storage/run_store.py` | tests + live run |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Local web UI: first question + follow-ups | `web.py`, `webui/` | `tests/test_web.py` + live browser run |
| JSON session API with error/credential mapping | `web.py` | `tests/test_web.py` |
| Claim-level citation detail and unchecked claims in the web UI | `web.py`, `webui/` | `tests/test_web.py` + live browser run |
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

## 3. Verification on 2026-12-06

### Test suite

```bash
venv/bin/python -m pytest -q
```

Result: **268 passed in 0.15 s**, exit 0. Inventory: 265 `test_` functions in 16 files
(three parametrized cases add three collected tests). The suite is offline; it never
calls arXiv or Groq and never downloads embedding weights.

### Live web UI check (2026-12-04)

`venv/bin/python -m researchos.web --port 8765` was started and driven in Chromium:

| Check | Result |
|---|---|
| `GET /api/health` | 200, `groq_configured: true`, model `openai/gpt-oss-120b` |
| First question, "What approaches reduce over-smoothing in graph neural networks?" | `POST /api/sessions` 201 in ~88 s; 17 sources retrieved, 8 cited |
| Citation check on that answer | 4 supported, 0 partial, 1 unverified, 0 unsupported, 0 unchecked |
| Rendered first turn | numbered citation links, evidence lines, per-turn source list, claim panel, source rail, and search plan; no JavaScript errors (one earlier attempt logged a 502 network error after an arXiv read timeout) |
| Follow-up, "Which of these approaches holds up best at very large depth…?" | second turn completed in ~32 s with 3 cited claims (2 supported, 1 partial) |
| Follow-up retrieval | no new arXiv searches; the turn reused the 17 loaded sources |
| Second live question after the tolerance change | "How does DropEdge reduce over-smoothing…?" 201 in ~98 s; 5 searches, 14 sources, 4 cited claims |
| arXiv API during the run | `export.arxiv.org/api/query` returned HTTP 200 |

An earlier attempt at the first question hit a 10 s arXiv read timeout and returned 502;
resubmitting succeeded. The second question was run after the per-query tolerance
change and completed without an error.

### Earlier web UI checks (2026-12-02)

| Check | Result |
|---|---|
| `GET /` | 200 `text/html` |
| `GET /static/app.css`, `/static/app.js` | 200 with correct MIME types |
| Path traversal request | 404, no file served |
| Empty question `POST /api/sessions` | 400 with a readable error |
| Unknown conversation follow-up | 404 |
| Malformed JSON body | 400 |
| Empty state in Chromium | rendered; no console errors |
| Synthetic conversation in Chromium | citations, per-turn sources, source rail, and search plan rendered; no console errors |
| Claim-level panel (synthetic state in Chromium) | 1 panel, 2 verdict badges, 3 quotes (1 rejected), and unchecked-claim fallback rendered; no JS errors |

### LLM planner check (Groq reachable)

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

### arXiv API availability

| Date | Check | Result |
|---|---|---|
| 2026-12-02 | `https://export.arxiv.org/api/query?...` (curl, requests, browser UA, IPv6, HTTP) | **403 Forbidden** |
| 2026-12-02 | `https://export.arxiv.org/pdf/1706.03762`, `https://arxiv.org/abs/1706.03762` | 200 |
| 2026-12-04 | `https://export.arxiv.org/api/query?...` | **200**, valid Atom XML |
| 2026-12-04 | `https://arxiv.org/api/query?...` and `https://arxiv.org/abs/1706.03762` | 200 |

The 2026-12-02 failure was an external IP/robot block on the API path, not a rate limit
and not a code regression; it cleared without a code change. The client still reports a
future block as `ArxivBlockedError`, and the evaluator reports it as a failed question
and exits 1 rather than scoring zeros.

### Recorded baselines (historical; details in `EVALUATION.md`)

| Date | Mode | Result |
|---|---|---|
| 2026-11-30 | Retrieval, stored fixed queries | 18/18 hits, mean recall 0.88 |
| 2026-12-01 | Retrieval, generated queries, pre-recovery | 13/18 hits, mean recall 0.65 |
| 2026-12-01 | Retrieval, generated queries, 4-question cross-domain | 4/4 hits, mean recall 1.00 |
| 2026-12-05 | Retrieval, generated queries, dev (complete) | 13/18 hits, mean recall 0.67; recall@10 0.53, MRR@10 0.19, nDCG@10 0.25 |
| 2026-12-05 | Retrieval, generated queries, held-out (complete) | 7/8 hits, mean recall 0.88; recall@10 0.63, MRR@10 0.23, nDCG@10 0.32 |
| 2026-12-06 | Retrieval, generated queries, dev, pre-ranking-fix, judged | 16/18 hits, mean recall 0.80; recall@10 0.56, MRR@10 0.14, nDCG@10 0.24; precision 0.44 |
| 2026-12-06 | Retrieval, generated queries, dev, title priority + deeper fetch, judged | 13/17 hits (1 Groq TPD failure), mean recall 0.71; recall@10 0.69, MRR@10 0.50, nDCG@10 0.50; precision 0.44 |
| 2026-12-06 | Retrieval, fixed pre-fix queries, 6-question ranking diagnostic | 6/6 hits, mean recall 0.83; recall@10 0.46, MRR@10 0.67, nDCG@10 0.50 (pre-fix code: 0.17/0.02/0.05) |
| 2026-12-06 | Retrieval, fixed pre-fix queries, 6-question duplicate-promotion diagnostic | 6/6 hits, mean recall 0.83; recall@10 0.79, MRR@10 1.00, nDCG@10 0.83 (RAG and diffusion to rank 1) |
| 2026-12-01 | `--answers`, 3 GNN questions | coverage 2/8 (0.25), 12 claims, 8 supported (0.67) |
| 2026-12-01 | `--answers`, 4 cross-domain questions | coverage 1/4 (0.25), 20 claims, 12 supported (0.60) |

The fixed-query 18/18 number is **not** comparable to current runs: those strings were
tuned against the expected papers. The 4/4 cross-domain sample is landmark-heavy and
did not generalize to 18 questions. The 2026-12-06 title-priority run is the latest
generated-query dev score; its pooled recall is not directly comparable to earlier runs
because generated queries vary, but recall@10/MRR/nDCG rose in both same-day
comparisons. The 6-question fixed-query row is a diagnostic, not a headline: it holds
the pre-fix queries constant and its pooled recall is identical (0.83) before and after,
so the metric change isolates ranking. The final run lost one question to Groq's daily
token limit (HTTP 429), not to retrieval. Held-out has not been re-run on the
title-priority ranking. Duplicate promotion is verified in the six-question fixed-query
diagnostic; neither it nor Unicode-dash normalization is yet in a scored generated-query
run.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| Live web question end to end | Verified 2026-12-04: first question and follow-up, citations, evidence, claim panel, and source rail rendered in Chromium. |
| Web conversation persistence | Not implemented; sessions are in-memory and bounded to 25. |
| Live generated-query score after recovery and multi-title planning | Recorded 2026-12-06 (title priority + deeper fetch): dev 13/17 hits (mean recall 0.71, recall@10 0.69, MRR 0.50); held-out remains 2026-12-05 (7/8, 0.88). TD-27/TD-28 remain open because the multi-paper questions did not improve. |
| Held-out score | Recorded 2026-12-05: 7/8 hits, mean recall 0.88, recall@10 0.63. Not re-run on the 2026-12-06 ranking code (Groq daily token limit). |
| Relevance-judged precision | Recorded 2026-12-06 on dev: precision 0.44, precision@10 0.47. |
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
| Full test suite | `venv/bin/python -m pytest -q` | 268 passed, exit 0 (2026-12-06) |
| Web tests | `venv/bin/python -m pytest tests/test_web.py -q` | 33 passed, exit 0 (2026-12-04) |
| Frontend JS syntax | `node --check researchos/webui/static/app.js` | exit 0 (2026-12-02) |
| Web server smoke | `python -m researchos.web --port 8765` + curl | health/static 200, bad input 400/404 (2026-12-02) |
| Live web question + follow-up | Chromium against `127.0.0.1:8765` | 201 first turn, 17 sources, follow-up reused them (2026-12-04) |
| Live web retry after a timeout | Chromium, DropEdge question | 201, 5 searches, 14 sources, no error (2026-12-04) |
| Editable install | `venv/bin/python -m pip install -e ".[dev]" --no-build-isolation` | exit 0; version 0.1.0 (2026-12-02) |
| Requirements alias | `venv/bin/python -m pip install -r requirements.txt --no-build-isolation` | exit 0 (2026-12-02) |
| Console scripts | `researchos --help`, `researchos-eval --help`, `researchos-web --help` | all exit 0 (2026-12-02) |
| Wheel contents | `pip wheel .` then `unzip -l` | wheel includes `web.py`, `webui/index.html`, and `webui/static/*` (2026-12-02) |
| Test inventory | `grep -c '^def test_' tests/*.py` | 247 functions in 16 files; 250 collected |
| Live planner | `generate_queries` on 18 questions via Groq | exit 0, 4–5 queries each (2026-12-02) |
| arXiv API | `curl .../api/query` | 200 (2026-12-04); 403 on 2026-12-02 |
| Live follow-up | two-turn `--ask ... --follow-up --log` | exit 0, fields confirmed (2026-12-01) |
| `--answers` coverage | `python -m researchos.evaluation --answers --limit 3` | exit 0, coverage 0.25, support 0.67 (2026-12-01) |
| Retrieval depth | cross-domain subset, `--per-query 4` and `8` | both 4/4, recall 1.00 (2026-12-01) |
| Hybrid selection | two extracted texts, real MiniLM weights | 80 chunks scored (2026-12-01) |
| Field queries | `ti:"attention..."`, `au:goodfellow ...` | canonical papers first (2026-12-01) |
| Environment | `python -V` | 3.14.5 |

Not run: `--summarize`, end-to-end `--ask --full-text`, post-fix held-out evaluation.

## 7. Current risks

1. **Multi-paper recall did not improve.** The 2026-12-06 final dev run scored mean
   recall 0.71 (13/17), while the same-day pre-fix run scored 0.80 (16/18); generated
   queries vary, so pooled recall is not a controlled comparison. Ranking metrics did
   improve consistently (recall@10 0.56 → 0.69, MRR 0.14 → 0.50), and a fixed-query
   diagnostic on six questions held pooled recall at 0.83 while raising recall@10
   0.17 → 0.79 and MRR 0.02 → 1.00 after duplicate promotion. The multi-paper GNN
   questions still fail (0/6, 0/3, 2/4, 1/2).
2. **Unjudged claims**: visible and retried, but the checker can still skip claims.
3. **Evaluation labels are incomplete.** Expected IDs are a sample, so recall is a lower
   bound. `--judge` supplies pool-level relevance labels but only from title/abstract.
4. **Generated queries vary** at temperature 0.2; record model, date, queries, and all
   pooled/budgeted metrics with every run.
5. **Query recovery can add noise.** A bad relaxation is visible in the queries and
   missing IDs, but it is not filtered by an LLM judge.
6. **arXiv availability is external.** HTTP 403 is an IP-level block; HTTP 429 is a rate
   limit; complex queries can also exceed the 10 s read timeout. The client retries
   transient failures, and one failed query no longer discards results from the others
   (KI-11). If every query fails, the error still surfaces.
7. **Unverified live paths**: end-to-end `--full-text` and `--summarize` (TD-25).
8. **No CI**: regressions are caught only when someone runs pytest. Packaging exists,
   but nothing runs the suite automatically.
9. **Hybrid retrieval cost**: top 5 papers can add ~15,000 characters to the answer
   prompt; `--full-text` imports `torch` and downloads a ~90 MB model on first use.
10. **The web server has no auth** and must stay on localhost. Conversations are
    memory-only, capped at 25, and lost on restart. Handler routing, static serving, and
    body limits now have in-process tests, but browser JavaScript still has no unit
    tests and is verified by browser checks only.
11. **Live web answers are verified only for one question and follow-up** (2026-12-04);
    other topics, `--full-text` in the browser, and long sessions are untested.

## 8. Recommended next milestone

The web UI milestone is complete for the current scope: it reuses the CLI pipeline,
renders claim-level citation details, and has both API and HTTP-handler tests, with a
live question and follow-up now verified. TD-33 is closed. Do not add persistence or
hosting until the retrieval path improves.

The 2026-12-06 dev run is recorded in `EVALUATION.md` (13/17, recall@10 0.69, MRR 0.50);
held-out remains 2026-12-05 (7/8) until the Groq daily quota resets. The next retrieval
task is to explain why the multi-paper questions still miss (0/6, 0/3, 2/4, 1/2) despite
up to five queries and complete-title `ti:` clauses. Do not tune on `eval/heldout.json`.
TD-25 (live `--ask --full-text` and `--summarize`) is the remaining P1 gap.
