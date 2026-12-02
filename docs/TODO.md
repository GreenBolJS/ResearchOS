# ResearchOS — TODO and Technical Debt

Prioritized outstanding work. IDs are stable; reference them in commits.
Effort is rough (S < 1 h, M = half day, L = a day or more).

## P0 — Do next

When arXiv API access returns, record the live generated-query score (dev and held-out).
TD-27 and TD-28 are implemented and unit-tested, but their acceptance requires a real
run; on 2026-12-02 every `export.arxiv.org/api/query` request returned HTTP 403, so no
current score exists. Commands are in `HANDOFF.md` §9. Do not claim an improvement until
the run is recorded.

## P1 — Correctness and trust

| ID | Item | Effort | Files | Acceptance |
|---|---|---|---|---|
| TD-25 | Live-verify `--summarize` and `--ask --full-text` | S | `EVALUATION.md`, `HANDOFF.md` | Both exit 0; results recorded |

## P2 — Retrieval quality

| ID | Item | Effort | Files | Acceptance |
|---|---|---|---|---|
| TD-27 | Recover when a query returns no papers (retry with OR semantics) | M | `agents/research_agent.py` | **Code + tests done 2026-12-02** (empty/weak query retries `any_words`, candidates reranked by coverage). Live acceptance: a recorded generated-query run where a near-miss title costs no retrieval slot. Blocked by arXiv 403. |
| TD-28 | Allow several field queries when a question expects several landmark papers | M | `agents/research_agent.py` | **Code + tests done 2026-12-02** (up to 5 queries, up to 3 `ti:`). Live acceptance: the four multi-expected questions improve on a recorded run. Blocked by arXiv 403. |
| TD-29 | Cache chunk embeddings between runs (keyed by paper id + model) | M | `processing/hybrid.py` | A second `--full-text` run on the same paper skips encoding; measured speedup recorded |
| TD-31 | Re-run the full evaluation and the held-out set with the new budgeted metrics | S | `EVALUATION.md` | Pooled recall, recall@k, MRR@k, nDCG@k recorded with model/date; held-out reported separately |

## P3 — Engineering hygiene

| ID | Item | Effort | Files | Acceptance |
|---|---|---|---|---|
| TD-15 | Choose a license | S | `LICENSE`, `../README.md` | License file exists; README updated |
| TD-17 | Add CI running `pytest` | S | `.github/workflows/` | Green on PR |
| TD-18 | Add lint/format tooling if desired | S | config files | One documented command, green |
| TD-19 | Type hints/checking for core modules | L | package | `mypy` (or equivalent) clean, if adopted |
| TD-30 | Remove the legacy `best_passages()` keyword selector once nothing imports it | S | `processing/passages.py`, `tests/test_passages.py`, `API_SPEC.md` | No call sites; its tests removed or repointed |
| TD-32 | Persist web conversations across server restarts | M | `web.py`, `webui/`, storage module | Sessions survive restart; format and cleanup defined in an ADR |

## Documentation debt

| ID | Item | Notes |
|---|---|---|
| TD-20 | Keep `CURRENT_STATUS.md` and `HANDOFF.md` current | Stale status is worse than none |
| TD-21 | Record ADR for any move to server/UI or database | Required before implementation |
| TD-22 | Document evaluation model/date whenever baselines are quoted | Prevents silent comparability errors |

## Known quirks that are not bugs (do not "fix" blindly)

- `--show-evidence`, `--full-text`, `--log` are ignored without `--ask`.
- `--save` is ignored with `--load`.
- Follow-ups intentionally do not search arXiv again.
- Follow-up logs intentionally store session-wide `queries`/`papers`; `cited` is
  turn-specific (ADR-0005, locked by a test).
- Summaries use only the first 12,000 characters.
- The checker is an LLM; code verifies quotes, not claim entailment.

## Closed

- 2026-12-02: **TD-33 — HTTP handler tests; claim-level web detail.** `test_web.py`
  now calls `do_GET`/`do_POST`/`do_DELETE` with in-memory streams to cover routing,
  static MIME types, traversal rejection, malformed/non-object/oversized bodies,
  invalid `Content-Length`, and the full session lifecycle (33 web tests, 244 total).
  Invalid or oversized lengths close the connection to prevent request desync. The turn
  payload now includes cited claim lines, and the browser renders a claim-level panel
  with verdicts, verified/rejected quotes, and unchecked claims.

- 2026-12-02: **Local web UI + ADR-0008 (TD-21).** Added `researchos/web.py`
  (`ThreadingHTTPServer`, JSON session API, static serving) and `researchos/webui/`
  (vanilla HTML/CSS/JS), reusing `research_session()` and `answer_question()`.
  Conversations are in-memory, bounded to 25, and per-session locked. Added the
  `researchos-web` console script, packaged the static assets, and added 19 web tests
  (230 total). Verified the server with curl and Chromium; live answers are still
  blocked by arXiv 403. New follow-ups: TD-32 (persistence) and TD-33 (handler tests).

- 2026-12-02: **TD-16 — `pyproject.toml`.** Added project metadata, runtime
  dependencies, a `dev` extra for pytest, pytest configuration, and `researchos` /
  `researchos-eval` console scripts. `requirements.txt` is now `-e .[dev]`. Verified
  with an editable install and both script help commands; module invocation unchanged.
- 2026-12-02: **ADR-0007 — generated-query evaluation.** The shipped golden set no
  longer stores tuned queries, and the planner prompt no longer names evaluation papers,
  so the default score measures the path `--ask` runs. Added 8-question held-out set,
  `--top-k` recall@k/MRR/nDCG, `any_words` OR query building, code-based recovery for
  empty/weak title queries, up to 5 planned queries with up to 3 landmark titles, and
  explicit `ArxivBlockedError` for HTTP 403. 16 tests added (211 total). A live score is
  pending the arXiv API block; TD-27/TD-28 and TD-31 remain open for that reason.
- 2026-12-01: Hybrid passage retrieval (ADR-0006) replaced keyword-overlap selection
  with section-tagged chunking plus BM25 + dense scoring over the top 5 papers, and
  `--log` records per-chunk scores. 23 tests added (195 total); live-sampled on two
  real extracted texts.
- 2026-12-01: **TD-26** — generated-query retrieval measured on all 18 golden questions:
  **13/18 hits, mean recall 0.65**, exit 0, versus 18/18 hits and 0.88 for fixed
  queries. The 4/4 cross-domain result does not generalize; the misses are single-title
  field queries on multi-paper questions and three near-miss landmark targets. Details
  in `EVALUATION.md`; follow-up is TD-27 and TD-28.
- 2026-12-01: **TD-13** — the query-planning prompt now demands specific technical
  phrasing and a complete-title `ti:` query for a landmark paper the model knows.
  Generated-query retrieval on the 4-question cross-domain subset went from 1/4 hits
  (mean recall 0.25) to **4/4 (1.00)**, exit 0. A partial title was the recorded miss:
  `ti:"retrieval-augmented generation"` never reached `2005.11401`, the complete title
  returned it first. Three tests lock the contract. Residual work is TD-26.
- 2026-12-01: Groq empty replies are retried up to twice before raising `LLMError`;
  this came from a live checker call that returned empty and left 5 claims unchecked.
  Two tests added.
- 2026-12-01: **TD-24** — cross-domain `--answers` baseline recorded on 4 non-GNN
  questions: retrieval hits 1/4, answer coverage 1/4 (0.25), 20 claims, 12 supported
  (0.60), 5 unchecked from one empty checker reply. Details in `EVALUATION.md`.
- 2026-12-01: **TD-12** — fixed-query retrieval on the cross-domain subset scored
  4/4 hits and mean recall 1.00 at both `--per-query 4` and `8`; depth 8 nearly
  doubled papers with no recall gain, so the default stays 4.
- 2026-12-01: **TD-14** — passage selection now weights method/results sections,
  uses numbered heading hierarchies to find descriptively titled method sections,
  and skips the abstract. A real-PDF sample moved from related-work/conclusion to
  method/evaluation/conclusion excerpts; tests added.
- 2026-12-01: **TD-11** — `build_query` supports `au:`, `ti:`, and `abs:` fields with
  quoted multi-word values and hyphen variants; the query planner may emit them.
  Nine field-query tests plus a quote-preservation test; live checks returned the
  original Transformer and GAN papers first.
- 2026-12-01: **TD-07** — `--answers` evaluation reports answer coverage (expected
  arXiv IDs the answer actually cited), names uncited papers per question, and adds
  aggregate coverage plus coverage hits to the summary; tests added.
- 2026-12-01: **TD-06** — first `--answers` baseline recorded: 3 questions, 13 claims,
  6 supported (0.46), 0 unchecked, model `openai/gpt-oss-120b`; details in
  `EVALUATION.md`.
- 2026-12-01: **TD-08** — rejected checker quotes are retained on `Result`, printed
  as `rejected [n]` with `--show-evidence`, and serialized in run logs under
  `results[*].rejected`; tests added.
- 2026-12-01: **TD-23** — `--answers` evaluation counts `unchecked_claims` in the
  support-rate denominator and reports them per question and in the summary; test
  added. This keeps the TD-06 baseline honest when the checker skips claims.
- 2026-12-01: **TD-05** — fixed-query retrieval evaluation runs without Groq
  credentials; LLM modes still fail fast. Verified live with `--limit 1`.
- 2026-12-01: **TD-09** — partial checker replies now name unchecked claim numbers in
  a warning and record them in the run log as `unchecked_claims`; test added.
- 2026-12-01: **TD-10** — run logs include `model` and `package_version`.
- 2026-12-01: **TD-02** — live two-turn follow-up verified (exit 0, same 12 sources,
  no re-search); transcript summary in `HANDOFF.md`.
- 2026-12-01: **TD-04** — follow-up log semantics decided: session-wide fields are
  intentional; `cited`/verdicts per turn; locked by a test and documented in ADR-0005.
- 2026-11-30: **TD-01 / TD-03** — follow-up committed; error/exit paths covered.
- 2026-11-30: Documentation infrastructure created and committed (`ee1c1ca`).
