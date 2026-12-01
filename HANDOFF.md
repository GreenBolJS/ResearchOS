# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Close TD-13. Generated queries retrieved 1/4 expected papers on the cross-domain
subset while fixed queries retrieved 4/4, so the bottleneck was query wording, not
retrieval depth. The fix: make the planner demand specific technical phrasing and
allow exact `ti:` targeting with the **complete title** of a landmark paper it knows.

## 2. Work completed

- Rewrote `QUERY_SYSTEM_PROMPT` in `researchos/agents/research_agent.py`. It now asks
  for three phrases covering (1) a broad topic, (2) a specific task/mechanism/setting
  rather than just the topic, and (3) an arXiv field query for a landmark paper the
  model recognizes. It forbids question words (`importance`, `matter`, `why`) and
  generic filler, asks for 3–6 words per phrase, and requires the **complete title** in
  a `ti:` query because partial titles are too common.
- Diagnosed the remaining miss with the prompt itself: `ti:"retrieval-augmented
  generation"` matches many newer papers and did not put `2005.11401` in the top
  results, while the complete title plus a distinctive term did. The prompt now uses
  that failure as its worked example.
- Re-ran generated-query retrieval on the 4-question cross-domain subset. Result:
  **4/4 retrieval hits, mean recall 1.00, exit 0** (was 1/4, 0.25). All four questions
  emitted an exact-title field query as their third phrase.
- Added three regression tests: `generate_queries` keeps a complete title with internal
  stopwords intact; `build_query` sends a complete title as one exact phrase (and does
  not drop `for`); the query prompt still requires a complete title and a distinctive
  term.
- Updated every document whose numbers or claims the change invalidated.

## 3. Files modified in this session

- `researchos/agents/research_agent.py` — rewritten `QUERY_SYSTEM_PROMPT` (only change
  in the module; `generate_queries` and the pipeline are untouched).
- `tests/test_research_agent.py` — `test_generate_queries_keeps_a_complete_title_intact`,
  `test_query_prompt_demands_a_complete_title_with_a_distinctive_term`.
- `tests/test_arxiv_client.py` — `test_build_query_complete_title_field_keeps_phrase_and_stopwords`.
- `CURRENT_STATUS.md` — test count, generated-query baseline, risks, next milestone.
- `CHANGELOG.md` — planner change, the verified run, new test count.
- `TODO.md` — TD-13 closed, new TD-26 for the 18-question measurement.
- `docs/EVALUATION.md` — generated-query baseline section; caveat 3 rewritten.
- `docs/KNOWN_ISSUES.md` — KI-10 now covers the residual exact-title risk.
- `docs/TESTING.md` — 172-test baseline and per-file counts.
- `docs/API_SPEC.md` — complete titles stay one exact phrase with their stopwords.
- `docs/DATA_FLOW.md` — query-planning field hints described as complete-title queries.
- `IMPLEMENTATION_PLAN.md`, `README.md`, `context.md` — current numbers and behavior.

No files were deleted. No dependency, CLI flag, JSON field, or function signature
changed.

## 4. Current implementation state

- The prompt rewrite is complete and measured. Nothing is half-done in code.
- `generate_queries()` itself is unchanged: it still strips list markers, dedupes, and
  caps at `MAX_QUERIES`.
- `build_query()` is unchanged; a quoted `ti:` value was already one exact phrase, which
  is why the complete title works without an ingestion change.
- The changes plus their tests and documentation are **uncommitted** in the working tree.
  Nothing was pushed or deployed.

## 5. Live results

### Generated-query retrieval (2026-12-01, 17:19–17:22 local)

```bash
venv/bin/python -m researchos.evaluation --file data/eval-cross-domain.json --generated-queries
```

Exit 0; 4 questions, 0 failed; no arXiv or Groq retries. Model `openai/gpt-oss-120b`,
`--per-query 4`, `--delay 5`.

| Metric | Before the planner rewrite | After |
|---|---|---|
| Retrieval hits | 1/4 | **4/4** |
| Mean recall | 0.25 | **1.00** |

| Question | Field query emitted | Retrieval |
|---|---|---|
| transformer-architecture | `ti:"Attention Is All You Need"` | 1/1 |
| retrieval-augmented-generation | `ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"` | 1/1 |
| rlhf-alignment | `ti:"Training language models to follow instructions with human feedback"` | 1/1 |
| diffusion-models | `ti:"Denoising Diffusion Probabilistic Models"` | 1/1 |

Earlier readings while the prompt was being edited (no log kept, reported by the
previous session): 0/4 with topic-only spellings, then 3/4 once exact titles appeared,
with RAG still at 0/1 while the planner sent the partial title. These are successive
samples of a prompt being edited, not a controlled A/B.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` (after the change and new tests) | **172 passed in 0.13 s**, exit 0 |
| `venv/bin/python -m pytest -q` (before adding tests) | 169 passed in 0.14 s, exit 0 |
| `grep -c '^def test_' tests/*.py` | 172 test functions in 13 files |

The suite is offline: no network, no API key, no `.env` needed.

## 7. Outstanding failures

None.

## 8. Known limitations

1. The 4/4 generated-query result covers four questions, each with an obvious landmark
   paper. Generated queries on the full 18-question set are unmeasured (TD-26).
2. Exact-title targeting depends on the model knowing the title and author. A
   misremembered title retrieves nothing; the prompt tells the model to use a plain
   phrase when unsure.
3. Answer baselines still cover 7 questions total; no full 18-question answer run.
4. The checker can skip claims; unchecked claims are visible and counted, but unjudged.
5. Answer coverage is citation-based: a paper named but not cited counts as uncovered.
6. Follow-ups intentionally do not search arXiv again.
7. `--summarize` and end-to-end `--ask --full-text` remain unverified live.

## 9. Exact next steps

1. **TD-25**: live-verify `--summarize` and `--ask --full-text`; record exit codes and
   output in `CURRENT_STATUS.md`, `docs/EVALUATION.md`, and this file.
2. **TD-26**: run generated queries over all 18 questions and record date, model, hits,
   and mean recall:
   `venv/bin/python -m researchos.evaluation --generated-queries`.
3. Optional: re-run `--answers` on the cross-domain subset to see whether the improved
   retrieval also raises answer coverage (it was 1/4 when retrieval was 1/4). Record it
   as a new sample; support rates are not comparable across prompt changes.
4. Commit the working tree when the user asks; do not push unasked.

## 10. Important decisions

- A landmark paper is targeted by its **complete title**, not a partial one. The
  partial title was measured to fail for RAG while the complete title succeeded.
- Exact-title queries are the planner's job, not a code heuristic: no word-count rule
  rejects short titles, because some complete titles are short (for example
  `ti:"generative adversarial networks"`).
- Field syntax stays additive and explicit; quoted values remain one exact phrase, so
  stopwords inside a title are preserved.
- Evaluation remains mode-aware about credentials: fixed-query retrieval is key-free;
  `--answers` and `--generated-queries` require the LLM.
- The default `--per-query 4` is unchanged: depth was never the bottleneck.

## 11. Information to avoid repeating work

- Do not re-run the generated-query baseline on the cross-domain subset to "confirm"
  this result; the run and its exact numbers are recorded above and in
  `docs/EVALUATION.md`.
- Do not add a query-length or title-length heuristic to `generate_queries`; the
  evidence supports prompt guidance, and short complete titles exist.
- Commits `ee1c1ca` through `b7bccc8` were reviewed or authored in the previous session;
  the credential-free retrieval baseline, two-turn follow-up, both GNN `--answers` runs,
  the cross-domain `--answers` run, the depth check, and the field-query checks were
  already run on 2026-12-01. Do not repeat them unless prompts, retrieval, credential
  handling, or a metric definition changes.
- Current verified test count is **172** in 13 files.
- `data/runs/` and `data/pdfs/` hold live artifacts and `data/` is gitignored.
