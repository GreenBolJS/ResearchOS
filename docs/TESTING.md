# Testing

## 1. Quick start

```bash
cd <repo root>
source venv/bin/activate
pip install -e ".[dev]"
python -m pytest
```

The suite is offline: no network, no API key, no `.env` required. Last verified:
**268 passed**, exit 0, on Python 3.14.5 (2026-12-06).

Useful variants:

```bash
python -m pytest -q
python -m pytest tests/test_citations.py
python -m pytest -k "follow_up"
python -m pytest --collect-only -q | tail -3     # count tests without running
```

## 2. Layout and inventory

| File | Tests | Focus |
|---|---:|---|
| `tests/test_main.py` | 32 | CLI wiring, output, flags, exit codes, follow-up loop and exits |
| `tests/test_citations.py` | 25 | Pure citation parsing, renumbering, quote verification, rejected quotes, verdicts |
| `tests/test_research_agent.py` | 44 | Pipeline, prompts, full text, logs, sessions, history cap, checker coverage, complete-title and multi-title queries, query recovery, query hygiene, per-query timeout tolerance, title-hit priority, promotion of re-found title hits, deeper title fetch, Unicode dash normalization, per-chunk score logging |
| `tests/test_web.py` | 33 | Web payload serialization (including claim lines), credential/error mapping, session create, follow-up, delete, bounded store, static asset packaging, and HTTP handler routing/static/body-limit behavior |
| `tests/test_arxiv_client.py` | 31 | Query building (including `au:`/`ti:`/`abs:` fields, complete titles, and `any_words`), XML parsing, retries, 403 reporting, sort/match validation |
| `tests/test_evaluation.py` | 37 | Golden-set/held-out loading, pooled and budgeted recall/MRR/nDCG, answer coverage, verdict counts, unchecked-claim denominator, relevance judging and precision, JSON run records, CLI modes, credential rules |
| `tests/test_passages.py` | 18 | Section detection/weights, numbered method inference, keyword scoring, reference stripping, chunking, selection |
| `tests/test_chunking.py` | 9 | Section tags, size limits, overlap, reference stripping, degenerate sizes |
| `tests/test_hybrid.py` | 12 | BM25 normalization and tiny-corpus fallback, dense blending, section multipliers, abstract skip, embedder failure, score serialization |
| `tests/test_groq_client.py` | 8 | Request shape, error mapping, 429 retry, empty-reply retry |
| `tests/test_pdf_downloader.py` | 5 | URL/ID conversion, caching, atomic write, failure |
| `tests/test_pdf_text.py` | 4 | Synthetic PDF extraction, invalid/blank PDFs |
| `tests/test_summarizer.py` | 3 | Abstract vs full text, truncation, cache |
| `tests/test_json_store.py` | 3 | Save/load round trip, folders, filenames |
| `tests/test_run_store.py` | 2 | Run path and nested serialization |
| `tests/test_models.py` | 2 | `Paper` fields and immutability |

`tests/fixtures/arxiv_sample.xml` is a two-entry Atom feed used by the arXiv tests.

## 3. Conventions

- **No real I/O.** Network calls are monkeypatched (`requests.get`/`post` or the
  module-level `search_arxiv`/`complete`); files use `tmp_path`.
- **Patch where it is used.** CLI tests patch `researchos.main.search_arxiv`, not
  the ingestion module, because `main` imports the name directly.
- **Match real signatures.** `main` calls `search_arxiv(query, max_results=..., sort=...)`;
  agent code calls `search_arxiv(query, max_results=..., match=...)`. Test fakes must
  accept the same arguments.
- **Silence delays.** Tests that touch retries patch `time.sleep`; the Groq tests use
  an autouse fixture to remove the 25-second wait.
- **Capture streams.** `capsys` asserts stdout for results and stderr for progress and
  warnings.
- **Build inputs in memory.** `test_pdf_text.py` constructs a minimal valid PDF; no
  binary fixture is committed.
- **Test pure logic exhaustively.** `citations.py` has the densest tests because its
  rules are subtle and cheap to test.

## 4. What is covered well

- Query construction for phrase and all-words modes, hyphen aliases, stopwords.
- Retry classification: timeouts, 429 with/without `Retry-After`, 5xx, non-retryable 4xx.
- Citation renumbering (first appearance, comma groups, invalid indices).
- Quote verification: normalization, minimum words, ellipsis fragments, wrong-source
  quotes, excerpts vs abstracts.
- Verdict precedence and annotation strings.
- Degradation: checker failure keeps the answer; no citations skips the check;
  unparseable checker replies warn; full-text failure falls back to abstracts.
- Follow-up happy path and exits: no re-search, history included on later turns and
  capped at two, sources printed per turn, one log per turn, `LLMError` continues,
  EOF/Ctrl-C/`exit` terminate, `--follow-up` without `--ask` exits 2, no-papers
  sessions skip the prompt.
- Web API: payload serialization (papers, turns, cited claim lines, verdict evidence,
  unchecked claims), health/credential checks, session creation, follow-up turn
  appending, delete and unknown-session 404s, arXiv/LLM/input error mapping,
  oldest-first session eviction, and packaged static assets. These tests call
  `WebApp` directly with fake `research_session`/`answer_question` callables; they do
  not open a socket.
- HTTP handler: a harness calls `do_GET`/`do_POST`/`do_DELETE` with in-memory
  `rfile`/`wfile`, so routing, JSON error bodies, static MIME types, traversal
  rejection, malformed/non-object/oversized bodies, invalid `Content-Length`, and the
  create/get/follow-up/delete lifecycle are covered in-process without a socket.
- Checker coverage: a partial reply names the unchecked claim numbers and persists
  them as `unchecked_claims`; run logs record `model` and `package_version`.
- Evaluation counts unchecked claims in the support-rate denominator and prints them;
  logs without the field default to zero for backward compatibility.
- Answer coverage compares expected arXiv IDs with papers the answer actually cited;
  uncited expected papers are named per question.
- Field-query tests lock `au:`, `ti:`, and `abs:` clause building and confirm plain
  queries keep their old query strings. A complete-title `ti:` value stays one exact
  phrase (its stopwords are not dropped), and `generate_queries` keeps it intact.
- Query recovery is tested without network: an empty title query or empty plain query
  retries with `any_words`, a near-miss title is replaced by ranked relaxed results,
  and a strong title match makes only one request. `any_words` OR construction and the
  `ArxivBlockedError` 403 path have their own tests.
- Evaluation tests lock generated queries as the default, `--fixed-queries` as the
  explicit offline path, the absence of tuned queries in the shipped dev set, the
  held-out set's disjointness, and recall@k/MRR/nDCG arithmetic at a budget.
- Passage tests lock numbered/known heading detection, verify method sections
  outrank introductions when keyword overlap is similar, and confirm related-work
  subsections are not boosted by the numbered hierarchy.
- Groq tests cover empty-reply retries and the eventual `LLMError`.
- Rejected checker quotes are retained on the result, shown with `--show-evidence`,
  and serialized in run logs.
- Hybrid retrieval is tested with a fake embedder injected through
  `hybrid.default_embedder`, so the suite never loads `sentence-transformers` weights
  or touches the network: chunking (size, overlap, tags), BM25 normalization and its
  tiny-corpus fallback, the dense blend, section multipliers, the abstract skip,
  embedder failure, and per-chunk score serialization all have assertions.

## 5. Known coverage gaps

1. `research_session` writing a partial run log when search raises.
2. Evaluation failure branches (per-question error recorded, summary counts failures).
3. `--save` silently skipped with `--load`; `--show-evidence`/`--full-text`/`--log`
   ignored without `--ask`.
4. Timestamp-based filename collisions (two saves in the same second).
5. Anything requiring live services: real arXiv payloads, Groq responses, real PDFs,
   rate-limit behavior under sustained load.
6. Summaries cached across model/prompt changes (no test asserts invalidation,
   because no invalidation exists).
7. Browser JavaScript is not unit-tested; the empty state and a synthetic conversation
   were visually checked in Chromium.

## 6. Adding tests

- Put pure-logic tests next to the module's existing test file; use plain functions.
- Prefer one behavior per test and assert exact strings where the string is a contract
  (annotation notes, error messages).
- For new CLI flags, test: default behavior, flag passed through, missing-credential
  error, and exit code.
- For new parsers, add malformed-input cases, not just the happy path.
- Run the full suite before handing off; report the real count and exit status.

## 7. What the suite does not prove

Passing tests do not prove live retrieval quality, LLM answer quality, PDF extraction
quality on real papers, or provider compatibility. Those require recorded runs; see
`EVALUATION.md` and `HANDOFF.md`.
