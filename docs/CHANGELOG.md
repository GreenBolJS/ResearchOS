# Changelog

Significant implementation and documentation changes. Newest first. This file is
append-only: do not rewrite or delete past entries. Dates are commit dates; entries
without a commit hash are not yet part of a dated release section.

Format loosely follows Keep a Changelog. The project has no tagged releases yet.

## Unreleased

### Added
- Evaluation run records and relevance judging. `--output PATH` writes a JSON record
  with timestamp, package version, model, options, summary, and per-question queries,
  papers, metrics, and judgements. `--judge` asks the LLM to grade every retrieved
  paper as relevant or not, adding precision and precision@k over the graded pool;
  `--show-papers` prints every retrieved title and URL for diagnosis. Nine tests cover
  parsing, prompting, error handling, aggregation, and the CLI record (264 total).
- Claim-level citation detail in the web UI: `turn_payload` now includes the answer's
  cited lines in checker order, and the frontend renders a collapsible panel with each
  claim's verdict and reason, its verified and rejected quotes, and claims the checker
  skipped. Unchecked claims are no longer invisible in the browser.
- Handler-level web tests (TD-33): in-process `do_GET`/`do_POST`/`do_DELETE` calls cover
  API routing, JSON error shapes, static MIME types, path traversal, malformed and
  oversized bodies, invalid `Content-Length`, and the create/get/follow-up/delete
  lifecycle. `tests/test_web.py` grows from 19 to 33 tests (244 total).
- Local web UI and JSON conversation API (`researchos/web.py`, `researchos/webui/`,
  ADR-0008): stdlib `ThreadingHTTPServer`, localhost binding, static HTML/CSS/JS,
  health/session/message/delete routes, numbered citation links, per-turn source lists,
  evidence lines, and a session source rail. The first question calls
  `research_session()`; follow-ups call `answer_question()` and reuse loaded papers.
- Bounded in-memory `SessionStore` (25 conversations, oldest evicted) with a
  per-conversation lock; invalid, evicted, and expired sessions return 404 and the
  frontend clears its stale `sessionStorage` ID.
- `researchos-web` console script and packaged `webui/` assets; `python -m
  researchos.web --host/--port/--open` is supported.
- `tests/test_web.py` (19 tests): payload serialization, credentials/health, create,
  follow-up, delete, eviction, error mapping, and static asset packaging.
- `pyproject.toml` with project metadata, runtime dependencies, a `dev` extra for
  `pytest`, pytest configuration (`testpaths = ["tests"]`), and `researchos` /
  `researchos-eval` console scripts. `requirements.txt` is now a one-line editable
  install alias (`-e .[dev]`), and the package version comes from
  `researchos.__version__`.
- Generated-query evaluation is now the default and the headline score (ADR-0007).
  `eval/questions.json` no longer stores human-tuned queries, and the planner prompt no
  longer uses evaluation topics as examples. `--fixed-queries` remains only for an
  explicit offline diagnostic on a custom file; `--generated-queries` is a deprecated
  no-op.
- Budgeted ranking metrics: pooled recall plus recall@k, MRR@k, and nDCG@k over the
  first `--top-k` retrieved papers (default 10). Precision is deliberately not reported
  because the expected-ID lists are incomplete qrels.
- `eval/heldout.json`: 8 disjoint questions (LoRA, chain-of-thought, CLIP, batch
  normalization, dropout, Whisper, BERT, GPT-3) for a separately reported
  generalization check.
- `build_query(..., match="any_words")` ORs content words with hyphen aliases and keeps
  field constraints ANDed, for query recovery.
- Code-based recovery in `gather_papers()`: an empty query, or a `ti:` query whose best
  result title covers less than the match threshold, is retried with `any_words`; the
  relaxed candidates are ranked by title/abstract coverage of the original query and
  replace the weak set. No paper titles are hardcoded.
- `ArxivBlockedError`: HTTP 403 is reported as an IP-level robot block and is not
  retried as a rate limit.
- A `User-Agent` header and `any_words` match mode in the arXiv client.
- Structure-aware chunking (`processing/chunking.py`): extracted text is split at
  recognized section headings, tagged `abstract`/`method`/`experiments`/`conclusion`/
  `other`, and cut into ~1,000-character chunks with a 150-character word-aligned
  overlap. References are stripped first; abstract chunks are excluded from selection.
- Hybrid passage retrieval (`processing/hybrid.py`, ADR-0006): every chunk of the top
  **5** retrieved papers is scored together with `0.5·BM25_norm + 0.5·dense cosine`,
  multiplied by a section weight (method 1.30, experiments 1.25, conclusion 1.05). BM25
  comes from `rank-bm25`; dense vectors from `sentence-transformers`
  `all-MiniLM-L6-v2`. If the model is unavailable the pipeline warns and falls back to
  BM25 + section weights.
- `--log` writes `passage_scores`: one row per scored chunk with `bm25`, `dense`,
  `section_multiplier`, final `score`, section, heading, and a 120-character preview.
- Dependencies `rank-bm25>=0.2` and `sentence-transformers>=3.0`.
- Follow-up sessions (step 19): `--ask ... --follow-up` keeps the initial papers and
  excerpts loaded, answers further questions from the same sources, carries the last
  two turns as context, prints sources per turn, and logs each turn when `--log` is
  set. (`researchos/main.py`, `researchos/agents/research_agent.py`,
  `researchos/agents/citations.py`; 14 tests cover the feature and its error paths)
- Graceful exits from follow-up mode on empty input, `exit`/`quit`, EOF, and Ctrl-C
  at the prompt or during an answer.
- Checker coverage reporting: when the checker judges fewer claims than were cited,
  the CLI names the unchecked claim numbers and the run log records
  `unchecked_claims` with each number and claim text.
- Run logs record `model` (from `GROQ_MODEL`) and `package_version`, so runs under
  different models are comparable.
- `researchos.__version__ = "0.1.0"`, used for run-log provenance.
- Fixed-query retrieval evaluation runs without Groq credentials; credential checks
  now apply only to `--answers`, `--generated-queries`, or questions lacking fixed
  queries.
- `--answers` evaluation counts claims the checker skipped (`unchecked_claims`) in the
  support-rate denominator and reports them in per-question and summary output, so a
  partial checker reply cannot inflate the rate.
- Answer coverage in `--answers` evaluation: expected arXiv papers the answer actually
  cited, uncited expected papers named per question, and aggregate coverage plus
  coverage hits in the summary.
- Section-aware full-text passage selection: method and results sections get a bonus,
  numbered heading hierarchies identify descriptively titled method sections, and the
  abstract is skipped because it is already in the source text.
- Groq empty replies are retried up to twice before raising `LLMError`; one live
  checker call returned empty and left all 5 claims of a question unchecked.
- Field-aware arXiv search: `build_query` supports `au:` (author), `ti:` (title), and
  `abs:` (abstract) with quoted multi-word values and hyphen variants; the query
  planner may emit `au:`/`ti:` hints for named or well-known papers.
- Rejected checker quotes are stored on each result, printed as `rejected [n]` with
  `--show-evidence`, and written to run logs under `results[*].rejected`.
- Persistent documentation infrastructure: `../AGENTS.md`, `IMPLEMENTATION_PLAN.md`,
  `CURRENT_STATUS.md`, `HANDOFF.md`, `CHANGELOG.md`, `TODO.md`, and `docs/` with
  architecture, data flow, schema, API, testing, evaluation, known issues, security,
  deployment, and five ADRs. `context.md` rewritten as a stable overview.

### Changed
- Rewrote `README.md` as a complete user guide: what the system does, how the pipeline
  works, install and configuration, CLI and web API reference, data layout, recorded
  evaluation results and caveats, testing, project layout, limitations, and
  troubleshooting.
- Planner queries normalize Unicode dashes (U+2010–U+2015 and U+2212) to an ASCII
  hyphen and collapse whitespace. The 2026-12-06 dev run planned
  `deep graph neural networks over‑smoothing` with a non-breaking hyphen, which arXiv
  does not fold, so the phrase became one unmatchable token. Unit-tested; not yet
  exercised by a live generated-query run.
- `gather_papers()` now places papers returned by an exact-title query at the front of
  the pool when their title actually matches, instead of keeping pure discovery order.
  Previously early broad queries filled the top-10 budget before a later `ti:` query
  ran, so correctly retrieved landmark papers (LoRA, CLIP, batch normalization, GPT-3)
  were found only outside the budget. If a broad query found the paper first, a later
  exact-title query now promotes it instead of skipping it as a duplicate.
- Title queries now fetch a deeper result page (10 instead of 4) and sort exact-title
  matches first before truncating. arXiv sometimes ranks a newer paper whose title
  merely contains the phrase above the exact paper, so a 4-result page could omit the
  exact match entirely.
- The architecture now has two interfaces over one pipeline: the CLI and a localhost
  web UI. `ARCHITECTURE.md`, `DATA_FLOW.md`, `API_SPEC.md`, `SECURITY.md`, and
  `DEPLOYMENT.md` no longer say there is no server. The web surface is explicitly
  single-user, memory-only, and unauthenticated.
- `pyproject.toml` now includes package data for `webui/index.html` and
  `webui/static/*`, and registers `researchos-web`; the wheel was checked to contain
  those assets.
- Documentation layout: all project docs except `../AGENTS.md` and `../README.md` now live
  in `docs/` (`CHANGELOG.md`, `CURRENT_STATUS.md`, `HANDOFF.md`,
  `IMPLEMENTATION_PLAN.md`, `TODO.md`, `context.md`). Root `../AGENTS.md` stays at the
  repository root so agent tooling auto-loads it, and the root README links the docs
  index.
- Evaluation credentials: generated queries are the default because they are the
  `--ask` path, so normal retrieval evaluation and `--answers` require
  `GROQ_API_KEY`/`GROQ_MODEL`. Only `--fixed-queries` on a custom file runs without
  them.
- Query planning now allows up to 5 queries (up to 3 complete-title `ti:` queries) and
  deduplicates singular/plural or field-equivalent repeats. Recovery searches are paced
  by the same `--delay` as normal searches.
- `--top-k` is now a documented evaluation flag; the report prints pooled and budgeted
  metrics per question and in the summary.
- `--full-text` now reads up to 5 papers instead of 2 and selects passages with the
  hybrid ranker instead of raw keyword overlap; `load_excerpts()` returns
  `(excerpts, score rows)` and `ResearchSession`/`ResearchRun` carry `passage_scores`.
  `best_passages()` remains for backward compatibility but is no longer used by the
  `--ask` pipeline.
- BM25 saturates to zero on one- or two-chunk corpora, so `lexical_scores()` falls back
  to normalized keyword overlap there instead of returning an all-zero ranking.
- The query-planning prompt now demands specific technical phrasing (3–6 words, one
  broad phrase, one naming a task/mechanism, no question words or generic filler) and,
  for a landmark paper the model knows, a `ti:` query with the **complete title** plus a
  distinctive term. A partial title was the recorded failure: `ti:"retrieval-augmented
  generation"` matched newer papers and never reached `2005.11401`, while the complete
  title returned the original first. Generated-query retrieval on the cross-domain
  subset went from 1/4 hits to 4/4. Two tests lock the query-cleaning and exact-phrase
  behavior of a complete title, and one locks the prompt's requirement.
- `research()` now delegates to `research_session()` and returns the final answer plus
  cited papers, preserving its public signature.
- `--show-evidence` now prints rejected checker quotes as well as verified evidence;
  rejected quotes are also stored in run logs.
- The query-planning prompt now allows `au:`/`ti:` field hints when the question names
  a paper or author; plain queries build the same strings as before.
- `context.md` no longer contains the step-by-step progress table; that history was
  moved here.
- Follow-up run-log semantics are documented as intentional: session-wide
  `queries`/`papers`, turn-specific `cited` and verdicts (ADR-0005). A test locks it.

### Fixed
- A transient arXiv timeout on one query no longer aborts a multi-query run.
  `gather_papers()` logs a warning, continues with the remaining queries, and returns
  the papers already found; it re-raises only when every query failed. A relaxed
  recovery search that times out now keeps the original title results instead of
  discarding them. Three tests lock the behavior.
- The query planner no longer sends chat replies to arXiv. `generate_queries()` now
  rejects conversational openers, question/exclamation lines, phrases with no content
  words, and plain phrases longer than 10 words; complete-title `ti:`/`au:` field
  queries keep a 25-word allowance and may contain `?`. A live web run had searched the
  planner's "Hello! How can I help you today?…" reply; it now falls back to the user's
  question. Four tests lock the filter.
- The web handler closes the connection when `Content-Length` is invalid or oversized,
  so unread body bytes cannot be parsed as a subsequent request.

### Verified
- Evaluation harness and ranking fixes (2026-12-06, `openai/gpt-oss-120b`,
  `--delay 15`, LLM-generated queries). Dev with `--judge`: pre-fix 16/18 hits, mean
  recall 0.80, recall@10 0.56, MRR@10 0.14, nDCG@10 0.24; title priority + deeper fetch
  13/17 completed (one Groq daily-token-limit failure), mean recall 0.71, recall@10 0.69,
  MRR@10 0.50, nDCG@10 0.50; judged precision 0.44, precision@10 0.47. A controlled
  fixed-query diagnostic on six affected questions is recorded in `EVALUATION.md`:
  ranking-only raised recall@10 0.17 → 0.46 and MRR 0.02 → 0.67; adding duplicate
  promotion raised them to 0.79 and 1.00 and moved RAG and diffusion to rank 1.
  Unicode-dash normalization remains unit-tested. Held-out was not re-run (quota).
  Test suite: **268 passed in 0.15 s**, exit 0.
- Scored generated-query evaluation (2026-12-05, `openai/gpt-oss-120b`, `--delay 15`,
  LLM-written queries only). Dev set: main run 18 questions with one transient Groq
  planning failure, 12/17 hits, mean recall 0.65, recall@10 0.50, MRR@10 0.14, nDCG@10
  0.21; retrying the failed question gives 13/18 hits, mean recall 0.67, recall@10 0.53,
  MRR@10 0.19, nDCG@10 0.25. Held-out set: main run 8 questions with one Groq failure,
  6/7 hits, mean recall 0.86, recall@10 0.71, MRR@10 0.26, nDCG@10 0.36; complete 7/8
  hits, mean recall 0.88, recall@10 0.63, MRR@10 0.23, nDCG@10 0.32. Dev pooled recall
  is unchanged from 2026-12-01. A `--delay 5` attempt hit HTTP 429 and was stopped at
  8/18; per-question queries and results are in `EVALUATION.md`.
- Test suite after query hygiene and per-query failure tolerance: **250 passed in
  0.15 s**, exit 0, on Python 3.14.5 (2026-12-04). `tests/test_web.py` alone: 33 passed.
- Live re-run of "How does DropEdge reduce over-smoothing in graph neural networks?"
  after the tolerance change: 5 searches, 14 sources, 201 in ~98 s, 4 cited claims
  (2 supported, 1 partial, 1 unverified), no error. A prior attempt had failed with a
  10 s arXiv read timeout on the second query and returned 502.
- Live web question and follow-up (2026-12-04, `openai/gpt-oss-120b`, Chromium against
  `127.0.0.1:8765`): first question returned 201 in ~88 s with 17 sources and 8 cited;
  the citation check reported 4 supported, 0 partial, 1 unverified, 0 unsupported, and
  0 unchecked. The follow-up completed in ~32 s, cited 3 claims (2 supported, 1 partial),
  and made no new arXiv search. Citation links, evidence lines, per-turn source lists,
  the claim panel, the source rail, and the search plan rendered with no JavaScript
  errors. An earlier attempt hit a 10 s arXiv read timeout and surfaced the mapped 502;
  resubmitting the question succeeded.
- arXiv API access on 2026-12-04: `export.arxiv.org/api/query` returned HTTP 200 with
  valid Atom XML, and `arxiv.org/abs/1706.03762` returned 200. The 2026-12-02 block had
  cleared without a code change.
- Test suite after the local web UI: **230 passed in 0.17 s**, exit 0, on Python
  3.14.5 (2026-12-02). `tests/test_web.py` alone: 19 passed.
- Local web server smoke check on 2026-12-02: `GET /api/health` 200 with
  `groq_configured: true` and model `openai/gpt-oss-120b`; `/`, `/static/app.css`, and
  `/static/app.js` 200 with correct MIME types; traversal 404; empty question 400;
  unknown conversation 404; malformed JSON 400.
- Frontend checked in Chromium: the empty state and a synthetic multi-turn conversation
  rendered citations, per-turn sources, evidence-capable answers, the source rail, and
  the search plan with no console errors. The synthetic conversation patched `fetch`;
  no live arXiv/Groq answer was completed.
- Editable reinstall after adding the web script: `pip install -e ".[dev]"` exit 0,
  `researchos-web --help` exit 0, `pip check` clean. A built wheel includes
  `researchos/web.py`, `webui/index.html`, and `webui/static/*`.
- Test suite after generated-query evaluation, recovery, and budgeted metrics: **211
  passed in 0.14 s**, exit 0, on Python 3.14.5 (2026-12-02).
- Live planner check with Groq on all 18 dev questions (2026-12-02, no arXiv calls):
  exit 0, 4–5 queries per question, 16 questions with at least one `ti:` query, and five
  questions with two `ti:` clauses.
- arXiv API block on 2026-12-02: every `export.arxiv.org/api/query` request returned
  HTTP 403 (also with a browser User-Agent, over IPv6, and over HTTP with redirects),
  while PDFs and abstract pages returned 200. No retrieval score was produced; this is
  recorded as an environment failure, not a zero score.
- Live two-turn `--follow-up` run on 2026-12-01 local: exit 0, 12 sources retrieved
  once and reused, no re-search on the follow-up, both run logs written. The run
  exposed partial checker parsing (3 of 6 claims unchecked), tracked as TD-09.
- Second live two-turn run (2026-12-01): exit 0, 11 sources reused, no re-search;
  logs contain `model`, `package_version`, and an empty `unchecked_claims` (the
  checker judged every claim, so the warning did not fire).
- Credential-free evaluation (`GROQ_API_KEY= GROQ_MODEL= ... --limit 1`): exit 0,
  one question, recall 0.50, no LLM call.
- First live `--answers` baseline (2026-12-01, `openai/gpt-oss-120b`, 3 GNN questions):
  exit 0, 13 claims, 6 supported (0.46), 0 unchecked; 3 Groq 429s retried after 25 s.
  This run predates the answer-coverage metric.
- Live `--answers` coverage baseline (2026-12-01, `openai/gpt-oss-120b`, 3 GNN
  questions): exit 0, answer coverage 2/8 (0.25), 12 claims, 8 supported (0.67),
  0 unchecked; 2 Groq 429s retried.
- Live field queries (2026-12-01): `ti:"attention is all you need"` returned
  1706.03762 first; `au:goodfellow ti:"generative adversarial networks"` returned
  1406.2661 first.
- Cross-domain `--answers` baseline (2026-12-01, `openai/gpt-oss-120b`, 4 questions):
  exit 0, retrieval hits 1/4, answer coverage 1/4 (0.25), 20 claims, 12 supported
  (0.60), 5 unchecked from one empty checker reply.
- Cross-domain fixed-query retrieval at `--per-query 4` and `8`: both 4/4 hits and mean
  recall 1.00; depth 8 nearly doubled papers with no recall gain, so the default stays 4.
- Generated-query retrieval on the 4-question cross-domain subset (2026-12-01, 17:19–17:22
  local, `openai/gpt-oss-120b`): exit 0, **4/4 retrieval hits, mean recall 1.00**, up
  from 1/4 (0.25) before the planner rewrite. Every question's third query was an
  exact-title `ti:` clause for its landmark paper.
- Full-set generated-query retrieval (2026-12-01, finished 17:33 local,
  `openai/gpt-oss-120b`, 18 questions): exit 0, **13/18 retrieval hits, mean recall
  0.65**, against 18/18 and
  0.88 for fixed queries on the same questions. The 4/4 cross-domain result does not
  generalize: multi-paper questions get one field query, and two landmark titles were
  misremembered well enough to return zero papers.
- Real-PDF passage sample (`2202.12508`): selected excerpts came from the method,
  empirical evaluation, and conclusion after numbered-section inference.
- Test suite: 141 passed.
- Test suite after the evaluation-denominator fix: 143 passed.
- Test suite after rejected-quote reporting: 144 passed.
- Test suite after answer-coverage reporting: 147 passed.
- Test suite after field-aware search: 157 passed.
- Test suite after section-aware passages and empty-reply retries: 169 passed.
- Test suite after the query-planner rewrite for TD-13: 172 passed.
- Test suite after hybrid passage retrieval (ADR-0006): 195 passed.
- Live hybrid selection sample (2026-12-01, real `all-MiniLM-L6-v2` weights) on two
  extracted texts: 80 chunks scored, `1911.08941` produced 51 section-tagged chunks
  (abstract 1, method 9, experiments 5, conclusion 1, other 35) and selected its method
  and results chunks; top score `0.9285` (`bm25=1.000`, `dense=0.486`, ×`1.25`).
  The survey `2506.22084` exposed bold list items being read as headings (KI-07).

## 2026-11-30 — `24d8946` Expand golden set across research domains

### Added
- Golden set expanded to 18 questions spanning GNNs, transformers/LLMs, retrieval,
  reinforcement learning, and computer vision.
- Data regression test asserting unique IDs, fixed queries, and expected papers.

### Changed
- Retrieval baseline improved to 18/18 hits, mean recall 0.88 (retrieval only, fixed
  queries). Remaining misses are GNN questions at top-4 depth.

## 2026-11-30 — `3c00a87` Make retrieval evaluation reproducible and retry arXiv limits

### Added
- Optional fixed `queries` per golden question, with `--generated-queries` to force
  the LLM path.
- arXiv retries for 429/5xx with 5/10/20-second backoff or `Retry-After`.
- Hyphen alias handling (`oversmoothing` ↔ `over-smoothing`) in all-words queries.

### Changed
- Evaluation spaces searches 5 seconds apart to avoid rate limits.
- Baseline (10 questions, fixed queries): 10/10 hits, mean recall 0.78.

## 2026-11-30 — `fa9a500` Add golden-set evaluation for retrieval and citations

### Added
- `researchos/evaluation.py`: recall per question, missing IDs, summary; `--answers`
  adds claim/verdict metrics from run logs; `--limit`, `--per-query`, `--delay`.

### Changed
- Evaluation harness requires Groq credentials (documented quirk in
  `KNOWN_ISSUES.md`).

## 2026-11-30 — `9a24f13` Add per-run JSON logging to `--ask`

### Added
- `ResearchRun` record and `data/runs/` JSON logs via `--log`, including search
  phrases, papers, excerpts, raw answer, checker reply, judgements, and results.
- Logs are written even when the citation check fails.

## 2026-11-30 — `de7e87c` Add full-text excerpts to `--ask` and update docs

### Added
- `--full-text`: rank papers by keyword overlap, download the top two, extract text,
  strip references, and select three ~800-character passages per paper.
- Quotes can be verified against full-text excerpts as well as abstracts.

## 2026-11-30 — `e0a8fe7` Add project context and README limitation note

### Added
- Initial `context.md` with project context, progress table, and verification commands.

## 2026-11-30 — `acf13ba` Drop scope field, tolerant checker parsing, retry on rate limit

### Changed
- Removed the model-judged `SCOPE`/`NARROW` flag; it was noisy and inconsistent.
  Scope is now stated inside the answer line.
- Checker parsing accepts claim prefixes, bullets, bold, `|` or `:` separators.
- Groq client waits 25 s and retries twice on HTTP 429.

## 2026-11-30 — `58dce86` Verify citations per source and add `--show-evidence`

### Added
- One required quote per cited source; `--show-evidence` prints verified quotes.
- `UNVERIFIED` verdict when no quote can be verified; two-citation cap per item.

## 2026-11-30 — `d582753` Add quote-verified citation checking with scope question

### Added
- LLM checker returns a verdict plus an exact quote; code verifies the quote appears
  in the source (case/dash/quote normalization, minimum 4 words, `...` fragments).

## 2026-11-29 — `9102a01` Renumber citations, structure answers, add LLM claim check

### Added
- `agents/citations.py`: citation parsing, renumbering by first appearance, stripping.
- Structured answer prompt (intro + 3–6 one-line numbered items).
- Second LLM call to judge each cited claim.

## 2026-11-29 — `bc7acd1` Add all-words matching for agent searches

### Changed
- Agent queries use `match="all_words"` (each word must appear, any order) instead of
  exact phrases, improving recall for generated queries.

## 2026-11-29 — `816319b` Improve retrieval and citation handling, rewrite README

### Changed
- `ti:`/`abs:` search fields, cited-only sources, plain-text answers, README rewrite.

## 2026-11-29 — `81ccb01` Add research agent with `--ask`

### Added
- Query planning, multi-query gathering with deduplication, answer synthesis with
  numbered citations.

## 2026-11-29 — `bb70ae9` Add Groq-powered paper summaries

### Added
- `llm/groq_client.py` and `--summarize` with per-paper cache; 12,000-character source
  truncation.

## 2026-11-29 — `4ba633e` Add PDF download and text extraction

### Added
- `download_pdf` with cache, safe IDs, `.part` + replace, polite delay.
- `pdf_text.py` with scanned/empty detection.

## 2026-11-29 — `9a3001b` Improve arXiv search (phrase, sorting) and add JSON storage

### Added
- Phrase queries against title/abstract, `--sort relevance|newest`, `--save`/`--load`.

## 2026-11-29 — `b49eb68` Add command-line interface for arXiv search

### Added
- `argparse` CLI, result formatting, `--max-results`, exit codes.

## 2026-11-29 — `9da4255` Add arXiv search client with tests

### Added
- Atom XML parsing, query building, `requests`-based fetch, XML fixture.

## 2026-11-29 — `9869128` Add Paper data model

### Added
- Frozen `Paper` dataclass (title, authors, abstract, url).

## 2026-11-28 — `2d657fa` Initial project structure

### Added
- Package layout, `requirements.txt`, `.gitignore`, README, virtual environment setup.
