# Known Issues

Status as of 2026-11-30. Severity reflects impact on trust or usability, not ease of
fixing. IDs match `TODO.md` where work is planned.

## A. Correctness and trust

### KI-01 — Evaluation requires credentials even without LLM calls (medium)
`researchos/evaluation.py::main` exits 1 when `GROQ_API_KEY` or `GROQ_MODEL` is
missing, before checking whether all questions have fixed queries. Retrieval-only
runs with fixed queries make no LLM call but still cannot start. Workaround: run
`gather_papers()`/`measure_recall()` directly from Python, or set placeholder values
in the environment for a fixed-query retrieval run only — the CLI checks that the
variables are non-empty, not that the key is valid. Fix tracked as TD-05.

### KI-02 — Quote verification proves existence, not entailment (high, by design)
`quote_in_text()` proves the quoted string appears in the source. It cannot prove the
quote supports the claim. A verified quote may cover only part of an overbroad claim.
Use `--show-evidence` and read the abstract for important claims.

### KI-03 — The checker is an LLM and errs both ways (high, by design)
Observed in earlier runs: lenient on multi-citation lines, harsh on non-verbatim
quotes, and occasionally accepting paraphrases. A rejected quote is not shown in the
terminal (it is in the run log when `--log` is used). Fix tracked as TD-08.

### KI-04 — Partial checker replies reduce coverage (low, now visible)
If the checker returns prose, or fewer `n|VERDICT|QUOTES` lines than there are claims,
`parse_judgements()` leaves some claims unjudged. Since 2026-12-01 the CLI prints
`Warning: checker judged X of Y claims; unchecked: 2, 4` and the run log records
`unchecked_claims` with each number and claim text. The claims are still unjudged;
this is a reporting fix, not a parsing guarantee. TD-09 closed.

### KI-05 — Answers can overreach the source's setting (medium)
The prompt requires naming a setting when a result is domain-specific, but a
setting-specific result was previously presented as general (Grug, heterogeneous
GNNs). Prompt-only mitigation. Verify important claims manually.

### KI-06 — Abstract-only answers are shallow (medium, by design)
Without `--full-text`, `--ask` sees only titles and abstracts. With it, only three
~800-character excerpts from the top two papers are added.

### KI-07 — Passage selection is keyword-based (medium)
`best_passages()` ranks by question-keyword overlap and can select introduction or
related-work text instead of methods/results. It cannot distinguish method papers
from analysis papers. Fix tracked as TD-14.

### KI-08 — Summaries truncate at 12,000 characters (low)
`build_source()` takes the first 12,000 characters, which may omit results and
conclusions. It can also cut mid-sentence or mid-word.

### KI-09 — PDF extraction is imperfect (low)
`pypdf` fails on some layouts; scanned PDFs raise "no extractable text". Extraction
quality on real papers has not been measured in this repository.

## B. Retrieval

### KI-10 — Exact titles are not always enough (medium)
arXiv relevance search can bury canonical papers whose titles are reused by newer
papers ("Attention Is All You Need", "Generative Adversarial Networks"). More specific
topic queries retrieve them. Author/title-aware search is not implemented (TD-11).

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
