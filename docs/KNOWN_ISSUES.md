# Known Issues

Status as of 2026-12-01. Severity reflects impact on trust or usability, not ease of
fixing. IDs match `TODO.md` where work is planned.

## A. Correctness and trust

### KI-01 — Evaluation credential requirement (resolved 2026-12-01)
Fixed-query retrieval evaluation now checks `requires_llm()` after loading and
limiting questions. `GROQ_API_KEY`/`GROQ_MODEL` are required only for `--answers`,
`--generated-queries`, or a selected question without fixed queries. A no-key
`--limit 1` run was verified live (exit 0). TD-05 closed.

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

### KI-10 — Exact-title hints depend on the model's memory (low)
arXiv relevance search can bury canonical papers whose titles are reused by newer
papers ("Attention Is All You Need", "Generative Adversarial Networks"). `build_query`
supports `au:`, `ti:`, and `abs:` fields and the query planner may add them; since
2026-12-01 the prompt requires the **complete title** for a landmark paper it
recognizes. Generated-query retrieval on the 4-question cross-domain subset rose from
1/4 hits to 4/4 (mean recall 1.00), but the full 18-question set scores 13/18 (0.65)
against 18/18 (0.88) for fixed queries.

Residual risk, now measured: the planner must know the title exactly. A partial title
is one failure mode (`ti:"retrieval-augmented generation"` did not reach `2005.11401`),
and a near-miss is worse because it returns nothing: `ti:"An Image is Worth 16x16
Pixels"` yields 0 results where `…Words` finds `2010.11929`, and `ti:"Generative
Adversarial Nets"` drops `1406.2661` where `…Networks` returns it first. The prompt
tells the model to use a plain phrase when unsure; it still chose a title in both
cases. TD-27 tracks recovering a query slot when a field query returns no papers.
TD-11 and TD-13 closed 2026-12-01.

### KI-11 — arXiv rate limits are real (medium)
Sustained searches return HTTP 429. The client retries 4 attempts with 5/10/20 s
backoff or `Retry-After`; evaluation spaces searches 5 s apart. A blocked IP can
outlast the retries, failing the run.

### KI-12 — Direct CLI search is exact-phrase only (low)
`python -m researchos.main "phrase"` requires the exact phrase in title/abstract.
The agent uses all-words matching; direct search does not. Unusual wording can miss
relevant papers.

### KI-13 — No pagination or additional sources (low)
`start` is always 0; only arXiv is supported. No Semantic Scholar, OpenAlex, or PubMed.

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
`README.md` says "To be decided". Until a license exists, reuse rights are unclear.

### KI-24 — No packaging, CI, lint, or type checks (process)
There is no `pyproject.toml`, workflow, linter config, or type checking. Regressions
are caught only by `pytest`.

### KI-25 — Unpinned dependency minimums (low risk)
`requirements.txt` uses `>=` bounds with no lockfile. A future major release of
`requests`, `pypdf`, or `python-dotenv` could change behavior. No test pins versions.

## E. Unverified items

- Live `--ask`, `--follow-up`, and evaluation behavior after the latest changes.
- Real-paper PDF extraction quality.
- Checker accuracy on the expanded cross-domain golden set (no `--answers` run recorded).
- Behavior under a different Groq model than the one in the local `.env`.
