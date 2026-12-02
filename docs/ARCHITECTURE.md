# Architecture

ResearchOS is a synchronous, single-process Python CLI. There is no server, no
background worker, no database, and no browser code. One invocation does one thing
and exits.

## 1. Layers

```
┌──────────────────────────────────────────────────────────────┐
│ Interface: researchos/main.py (argparse), researchos/evaluation.py │
├──────────────────────────────────────────────────────────────┤
│ Features: agents/research_agent.py, processing/summarizer.py │
├──────────────────────────────────────────────────────────────┤
│ Services: ingestion/arxiv_client.py, ingestion/pdf_downloader.py, │
│           processing/pdf_text.py, processing/passages.py,     │
│           llm/groq_client.py, storage/*.py                    │
├──────────────────────────────────────────────────────────────┤
│ Core: models.py (Paper), agents/citations.py (pure logic),    │
│       config.py (paths + env)                                 │
└──────────────────────────────────────────────────────────────┘
```

Dependencies point downward only. `main` and `evaluation` may import features;
features import services and core; core imports nothing from the project except
`models`. `agents/citations.py` performs no I/O.

## 2. Components

| Module | Responsibility | Key entry points |
|---|---|---|
| `main.py` | Parse args, dispatch commands, format terminal output, own exit codes | `main`, `build_parser`, `ask_command`, `follow_up_loop`, `fetch_papers`, `summarize_papers` |
| `config.py` | Resolve project paths, load `.env`, expose Groq settings | module constants |
| `models.py` | Immutable `Paper` record | `Paper` |
| `ingestion/arxiv_client.py` | Build phrase/all-words/any-words and field-aware `search_query` (`au:`/`ti:`/`abs:`), fetch Atom XML, retry transient failures, report 403 blocks, parse entries | `build_query`, `search_arxiv`, `parse_arxiv_response`, `ArxivBlockedError` |
| `ingestion/pdf_downloader.py` | Turn abs URL into PDF URL, derive safe ID, cached download, polite delay | `paper_id`, `pdf_url`, `download_pdf` |
| `processing/pdf_text.py` | PDF → text with error detection | `extract_text`, `extract_text_to_file` |
| `processing/passages.py` | Keyword extraction/scoring, section detection and weights, reference stripping; also the legacy keyword-overlap selector | `keywords`, `section_weight`, `split_sections`, `best_passages` |
| `processing/chunking.py` | Structure-aware chunking: section tags, ~1,000-char chunks with 150-char overlap | `parse_chunks`, `section_tag`, `split_chunks`, `Chunk` |
| `processing/hybrid.py` | Stage two retrieval: BM25 + dense embedding blend, section multipliers, per-paper top-k, score rows for the run log | `hybrid_passages`, `lexical_scores`, `dense_scores`, `ScoredChunk`, `default_embedder` |
| `processing/summarizer.py` | Build source text (full text or abstract), cache LLM summary | `build_source`, `summarize_paper` |
| `llm/groq_client.py` | The only network client for the LLM; 429 and empty-reply retry; typed error | `complete`, `LLMError` |
| `agents/research_agent.py` | Planning, gathering, prompting, checking, sessions, follow-ups, run logging | `generate_queries`, `gather_papers`, `answer_from_sources`, `answer_question`, `research_session`, `research` |
| `agents/citations.py` | Pure citation logic: parse, renumber, verify quotes, verdicts, annotate | `renumber_citations`, `apply_evidence`, `annotate_claims`, `summarize_verdicts` |
| `storage/json_store.py` | Save/load `Paper` lists | `save_papers`, `load_papers`, `default_save_path` |
| `storage/run_store.py` | `ResearchRun` record and JSON serialization | `ResearchRun`, `save_run`, `default_run_path` |
| `evaluation.py` | Golden-set harness for pooled recall, recall@k/MRR/nDCG, answer coverage, and verdict metrics | `load_questions`, `measure_recall`, `measure_ranking`, `evaluate_question`, `main` |

## 3. Command dispatch

`main(argv)`:

1. Parse arguments. `--follow-up` without `--ask` is a parser error (exit 2).
2. If `--ask`: check credentials, then either `research()` (one-shot) or
   `research_session()` + `follow_up_loop()` (interactive).
3. Else: require a positional query or `--load`; search or load papers; print.
4. Optionally save, download, extract, summarize.
5. Return 0, or 1 if any download/extract/summary failed.

`--ask` is terminal: other flags such as `--download` do not run in the same
invocation, and `--save` is skipped when `--load` is used.

## 4. The `--ask` pipeline

```
question
  │
  ├─ generate_queries()        1 LLM call → up to 5 phrases (fallback: question)
  ├─ gather_papers()           N arXiv calls, paced, dedupe by URL; empty or weak
  │                            title queries retry as any-words OR and are
  │                            re-ranked by title/abstract coverage
  ├─ load_excerpts()           optional: top 5 papers by title/abstract overlap
  │                            → chunk by section → hybrid BM25 + dense ranking
  │                            → 3 passages per paper (+ score rows)
  ├─ answer_from_sources()     1 LLM call → structured answer
  ├─ renumber_citations()      pure: renumber by first appearance, keep cited only
  ├─ check_claims()            1 LLM call → verdict + quote per cited source
  ├─ apply_evidence()          pure: verify each quote in the cited source text
  └─ annotate_claims()         pure: append notes / optional evidence lines
```

Important invariants:

- Answers may only cite retrieved sources; out-of-range citations are removed.
- The checker receives only the papers actually cited, already renumbered.
- A claim passes only if **every** cited source has a code-verified quote; otherwise
  it is `PARTIAL` (some missing) or `UNVERIFIED` (none).
- Rejected checker quotes are retained on the `Result`; `--show-evidence` prints them
  and the run log records them under `results[*].rejected`.
- If the checker call raises `LLMError`, the answer is still returned, unannotated.
- If no papers are found, the answer prompt is never called; a fixed message is returned.

## 5. Sessions and follow-ups

`ResearchSession` holds the initial question, generated queries, all retrieved
papers, excerpts, the per-chunk retrieval scores, and a history of
`(question, answer_without_citations)` pairs.

- `research_session()` runs the initial pipeline and returns `(AnswerTurn, session)`.
- `answer_question()` reuses the session's papers/excerpts, sends the last two turns
  as context, renumbers and checks the new answer, and appends to history.
- Follow-ups **never** search arXiv or load new full text. If the sources do not
  cover the new topic, the prompt requires the model to say so.
- The loop ends on an empty line, `exit`, `quit`, EOF, or Ctrl-C (at the prompt or
  during an answer). `LLMError` prints an error and keeps the session alive.
- `research()` remains the one-shot API: it calls `research_session()` and returns
  `(final_answer, cited_papers)`, preserving its old signature.

## 6. Error strategy

| Failure | Behavior |
|---|---|
| arXiv timeout / 429 / 5xx | Retry up to 4 attempts with 5/10/20 s backoff or `Retry-After`; then raise |
| arXiv 4xx (non-retryable) | Raise immediately |
| PDF download failure | Per-paper error printed; batch continues; exit 1 at end |
| PDF unreadable/empty | `ValueError` with a human-readable reason |
| Full text unavailable during `--ask` | Warning; answer proceeds from abstracts |
| Groq network error | `LLMError("could not reach Groq ...")` |
| Groq 429 | Wait 25 s, retry twice, then `LLMError` |
| Groq empty reply | Retry immediately up to twice, then `LLMError` |
| Groq non-200 | `LLMError` with status and response prefix |
| Citation check fails | Answer shown with a warning; run still logged |
| Checker quote fails verification | Claim marked `UNVERIFIED` or `PARTIAL`; rejected quote shown with `--show-evidence` and logged |
| Checker reply unparseable or partial | Warning names the unchecked claim numbers; run log records `unchecked_claims` |
| Run log write fails | Warning only; command still succeeds |

User-facing results go to stdout. Progress, warnings, and errors go to stderr.

## 7. Extension points

- **New paper source:** add an ingestion module returning `Paper` objects, then let
  `gather_papers` accept a source function. Keep deduplication by URL (consider
  canonical IDs for non-arXiv sources). Requires an ADR.
- **Different LLM provider:** implement the same `complete(system, user, api_key, model)`
  contract and swap the import; do not scatter HTTP calls. Requires an ADR.
- **New storage backend:** keep `Paper` JSON as the export format; add a repository
  layer rather than changing every caller. Requires an ADR.
- **New evaluation metric:** add a field to `EvalResult` and print it in both the
  per-question line and the summary; add a unit test with a fake log.

## 8. Deliberate non-goals in the current architecture

- No async/concurrency; sequential calls keep rate limiting simple.
- No plugin system, dependency injection container, or config framework.
- No caching of arXiv responses or LLM answers beyond summaries/PDFs/text.
- No database or ORM; JSON is the contract.
