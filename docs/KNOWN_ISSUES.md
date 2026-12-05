# Known Issues

Status as of 2026-12-02. Severity reflects impact on trust or usability, not ease of
fixing. IDs match `TODO.md` where work is planned.

## A. Correctness and trust

### KI-01 — Evaluation credential requirement (updated 2026-12-02)
Generated queries are now the default because they are the `--ask` path, so
`GROQ_API_KEY`/`GROQ_MODEL` are required for normal retrieval evaluation and for
`--answers`. The explicit `--fixed-queries` diagnostic on a custom file runs without
them. The old fixed-query default was removed in ADR-0007 because its scores measured
tuned strings, not the planner.

### KI-02 — Quote verification proves existence, not entailment (high, by design)
`quote_in_text()` proves the quoted string appears in the source. It cannot prove the
quote supports the claim. A verified quote may cover only part of an overbroad claim.
Use `--show-evidence` and read the abstract for important claims.

### KI-03 — The checker is an LLM and errs both ways (high, by design)
Observed in earlier runs: lenient on multi-citation lines, harsh on non-verbatim
quotes, and occasionally accepting paraphrases. Since 2026-12-01, quotes that fail
code verification are printed with `--show-evidence` as `rejected [n]` and stored in
the run log under `results[*].rejected`. TD-08 closed.

### KI-04 — Partial checker replies reduce coverage (low, now visible)
If the checker returns prose, or fewer `n|VERDICT|QUOTES` lines than there are claims,
`parse_judgements()` leaves some claims unjudged. Since 2026-12-01 the CLI prints
`Warning: checker judged X of Y claims; unchecked: 2, 4` and the run log records
`unchecked_claims` with each number and claim text. The claims are still unjudged;
this is a reporting fix, not a parsing guarantee. The evaluation harness now counts
these claims in the support-rate denominator instead of dropping them. TD-09 closed.

An empty Groq reply is now retried up to twice before giving up (observed once in the
2026-12-01 cross-domain run, which left all 5 claims of one question unchecked). If
every attempt is empty, the check is skipped, the answer is still returned, and all
claims remain unchecked and counted as such.

### KI-05 — Answers can overreach the source's setting (medium)
The prompt requires naming a setting when a result is domain-specific, but a
setting-specific result was previously presented as general (Grug, heterogeneous
GNNs). Prompt-only mitigation. Verify important claims manually.

### KI-06 — Abstract-only answers are shallow (medium, by design)
Without `--full-text`, `--ask` sees only titles and abstracts. With it, three
~1,000-character excerpts from each of the top five papers are added — still excerpts,
not whole papers, and the prompt can now grow to ~15,000 characters of excerpts.

### KI-07 — Passage selection is heuristic (low)
Selection is two-stage since ADR-0006: section-tagged chunks, then a BM25 + dense blend
with multiplicative section weights. The ranking cannot tell a method paper from an
analysis paper, and the dense side is a small general-purpose model that knows nothing
about a paper's conventions. Chunking still relies on line-based heading detection, so
a bold list item can be mistaken for a heading (observed on the survey `2506.22084`,
where several chunks were tagged `non-linear activation`). A live sample on
`1911.08941` selected method and results chunks as intended. TD-14 closed 2026-12-01;
hybrid retrieval is ADR-0006.

### KI-26 — Dense retrieval needs a model download (low, by design)
`--full-text` loads `sentence-transformers/all-MiniLM-L6-v2` on first use (~90 MB) and
imports `torch`. Without network access or those dependencies, `dense_scores()` warns
on stderr and returns zeros, so retrieval falls back to BM25 + section weights instead
of failing. A first run is therefore slower and needs disk for the model cache.

### KI-27 — Run logs now include per-chunk scores (low)
With `--full-text`, `passage_scores` adds one row per scored chunk — roughly 100–300
rows, each with a 120-character preview. Logs are noticeably larger than before; the
chunk text itself is not stored.

### KI-08 — Summaries truncate at 12,000 characters (low)
`build_source()` takes the first 12,000 characters, which may omit results and
conclusions. It can also cut mid-sentence or mid-word.

### KI-09 — PDF extraction is imperfect (low)
`pypdf` fails on some layouts; scanned PDFs raise "no extractable text". Extraction
quality on real papers has not been measured in this repository.

## B. Retrieval

### KI-10 — Exact-title hints depend on the model's memory (medium)
arXiv relevance search can bury canonical papers whose titles are reused by newer
papers ("Attention Is All You Need", "Generative Adversarial Networks"). `build_query`
supports `au:`, `ti:`, and `abs:` fields and the planner may add them. The planner now
allows up to five queries and up to three complete-title `ti:` queries for multi-paper
questions.

Residual risk: the planner must know the title. A partial title is one failure mode
(`ti:"retrieval-augmented generation"` did not reach `2005.11401`), and a near-miss is
worse because it returns nothing or unrelated "…Nets" papers. Since 2026-12-02,
`gather_papers()` retries an empty query, or a `ti:` query with weak title coverage,
using the content words with OR semantics, then re-ranks by title/abstract coverage.
This is a code correction, not a hardcoded title list. It cannot recover a title whose
distinctive words are all wrong. Since 2026-12-06, papers from a `ti:` query whose title
actually matches are placed at the front of the pool, because early broad queries used
to fill the ranking budget before a later exact-title query ran. The 2026-12-05
generated-query run (13/18 hits, mean recall 0.67 including a retry) still missed three
near-miss singles, so the recovery did not eliminate this risk. Fixed-query diagnostic:
18/18, 0.88, not comparable.

### KI-11 — arXiv rate limits and robot blocks are real (medium)
Sustained searches return HTTP 429. The client retries 4 attempts with 5/10/20 s
backoff or `Retry-After`; evaluation spaces searches `--delay` seconds apart (5 s
default; 15 s completed when 5 s hit 429 on 2026-12-05). A separate failure is
HTTP 403, an IP-level robot block: on 2026-12-02 every API request from this machine
returned 403 while the main site and PDF downloads still worked. `ArxivBlockedError`
reports the block without retrying, and evaluation records the question as failed
rather than scoring it zero. The block cleared by 2026-12-04 without a code change, so
treat 403 as transient and wait; do not raise the request rate or rotate agents.
Complex queries can also exceed the 10 s read timeout. Since 2026-12-04, a timeout or
connection error on one query is logged and skipped, and the run continues with the
papers other queries found; the error is re-raised only if every query failed.
On 2026-12-05 a `--delay 5` evaluation hit 429 at 8/18; `--delay 15` completed. If
arXiv sends a long `Retry-After`, the client sleeps that long and prints nothing, so a
run can look hung; the two single-question retries took about an hour of wall clock for
4–5 searches. Check the process and the `Searching arXiv for:` lines before restarting.

### KI-12 — Direct CLI search is exact-phrase only (low)
`python -m researchos.main "phrase"` requires the exact phrase in title/abstract.
The agent uses all-words matching; direct search does not. Unusual wording can miss
relevant papers.

### KI-13 — No pagination or additional sources (low)
`start` is always 0; only arXiv is supported. No Semantic Scholar, OpenAlex, or PubMed.

### KI-28 — Evaluation labels are incomplete and generated scores vary (medium)
The expected-ID lists are a sample of relevant papers, not an exhaustive qrel set, so
recall is a lower bound and precision is deliberately not reported. The planner runs at
temperature 0.2; the same question can emit different landmark titles between runs.
The dev set has 18 questions and the held-out set has 8, so treat changes as directional.
Report the model, date, query list, and all of pooled recall/recall@k/MRR/nDCG.

## C. CLI and logging quirks

### KI-14 — Follow-up logs are session-wide (low, by design)
`save_turn_log()` stores the session's `queries` and all session `papers` for each
follow-up turn, while `cited` and verdicts are turn-specific. Do not read a follow-up
log's `papers` as "papers retrieved for this turn" (no retrieval happens). A test
locks this behavior; the rationale is in ADR-0005. Resolved as intentional (TD-04).

### KI-15 — Flags are silently ignored without `--ask` (low)
`--show-evidence`, `--full-text`, and `--log` are accepted in any invocation but only
act with `--ask`. Only `--follow-up` produces a usage error.

### KI-16 — `--save` is ignored with `--load` (low)
No warning is printed; loaded results are not re-saved.

### KI-17 — Same-second filename collisions (low)
`default_save_path()` and `default_run_path()` use second-resolution timestamps. Two
runs with the same slug in one second overwrite each other.

### KI-18 — Partial run logs (low, intended)
`research_session()` writes the log in a `finally` block. If search or the LLM fails,
the log exists with empty or partial fields. This is deliberate for diagnosis.

### KI-19 — Strict paper-file loading (low)
`load_papers()` calls `Paper(**item)`, so extra keys in a saved JSON file raise
`TypeError` and the CLI reports a load error. Adding a `Paper` field is a breaking
format change unless loading is updated.

### KI-20 — Citation numbers change between turns (low, by design)
Each answer is renumbered by first appearance. The same paper can be `[1]` in one turn
and `[3]` in the next. Sources are printed after every answer.

### KI-21 — Cached summaries are not attributable (low)
`data/summaries/<id>.txt` stores only text. Changing `GROQ_MODEL` or the summarizer
prompt silently reuses old summaries. Delete the cache to regenerate.

## D. Documentation and maintenance

### KI-22 — Status drift (process)
`context.md` was previously a step diary and went stale while follow-up mode was
implemented. Status now lives in `CURRENT_STATUS.md` and `HANDOFF.md`; keep them
current or agents will trust outdated facts.

### KI-23 — No license (process)
`../README.md` says "To be decided". Until a license exists, reuse rights are unclear.

### KI-24 — No CI, lint, or type checks (process)
The package has `pyproject.toml` metadata, but there is no workflow, linter config, or
type checking. Regressions are caught only by `pytest`.

### KI-25 — Unpinned dependency minimums (low risk)
`requirements.txt` uses `>=` bounds with no lockfile. A future major release of
`requests`, `pypdf`, or `python-dotenv` could change behavior. No test pins versions.

## E. Web UI

### KI-29 — The web server is single-user, memory-only, and unauthenticated (medium, by design)
`researchos/web.py` binds to `127.0.0.1` by default and has no login, TLS, or CSRF
token. Conversations are held in memory (max 25, oldest evicted) and disappear on
restart; a conversation ID is bearer-like. Keep it on localhost. Hosted/multi-user use
requires a new ADR covering auth, isolation, persistence, and cost (TD-32). The HTTP
handler and browser JS are verified manually; `test_web.py` tests `WebApp` below the
handler (TD-33).

### KI-30 — Web answers wait for the whole pipeline (low)
There is no streaming or background job. A first question can spend time on query
planning, several arXiv searches, optional PDF downloads/extraction, the answer call,
and the checker before the browser receives anything. The UI shows elapsed seconds but
cannot cancel the request. A server restart or session eviction returns 404; the
frontend then clears the stale session and asks the user to start again.

## F. Unverified items

- Live retrieval scoring after query recovery and the five-query planner: **recorded
  2026-12-06** (dev 13/17, recall@10 0.69, MRR 0.50; held-out remains 2026-12-05, 7/8).
  The multi-paper questions still miss, so the recovery/planner gain is not
  demonstrated.
- Live `--ask --full-text` end to end with the ADR-0006 pipeline.
- Real-paper PDF extraction quality.
- Checker accuracy on the expanded cross-domain golden set.
- Behavior under a different Groq model than the one in the local `.env`.
