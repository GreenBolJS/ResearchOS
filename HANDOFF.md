# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Make evaluation trustworthy across domains, and make full-text excerpts come from the
paper's method and results rather than its introduction. The next target is generated
query wording: fixed queries retrieve the expected papers 4/4, while generated queries
retrieve 1/4.

## 2. Work completed

- Reviewed commits `ee1c1ca` through `56aa778`: documentation baseline, interactive
  follow-up mode, live follow-up verification, checker-coverage reporting, run-log
  provenance (`model`, `package_version`, `unchecked_claims`), and credential-free
  fixed-query evaluation.
- Fixed `--answers` evaluation so claims the checker skipped remain in the support-rate
  denominator. `EvalResult` tracks `unchecked`; old logs without the field default to
  zero. Tests added.
- Closed TD-08: rejected checker quotes are retained on each `Result`, printed as
  `rejected [n]` with `--show-evidence`, and serialized in run logs under
  `results[*].rejected`.
- Closed TD-07: `--answers` evaluation reports answer coverage — expected arXiv papers
  the answer actually cited — names uncited expected papers per question, and adds
  aggregate coverage and coverage hits to the summary. Tests added.
- Closed TD-11: `build_query` supports `au:` (author), `ti:` (title), and `abs:`
  (abstract) fields with quoted multi-word values and hyphen variants; the query
  planner may emit `au:`/`ti:` hints for named or well-known papers. Nine field tests
  plus a quote-preservation test were added.
- Closed TD-24: recorded a 4-question cross-domain `--answers` baseline (transformer,
  RAG, RLHF, diffusion): coverage 1/4 (0.25), 20 claims, 12 supported (0.60), 5
  unchecked from one empty checker reply.
- Closed TD-12: fixed-query retrieval on the cross-domain subset scored 4/4 hits and
  mean recall 1.00 at both `--per-query 4` and `8`. Depth 8 nearly doubled papers with
  no recall gain, so the default stays 4.
- Closed TD-14: passage selection weights method/results sections, uses numbered
  heading hierarchies to find descriptively titled method sections, and skips the
  abstract. A real-PDF sample moved from related-work/conclusion to
  method/evaluation/conclusion excerpts.
- Fixed Groq empty replies: they are now retried up to twice before `LLMError`. The
  cross-domain baseline hit one empty checker reply and left 5 claims unchecked.
- Fixed stale documentation about credentials, run-log provenance, test counts,
  evaluation output, coverage, field search, and passage selection.

## 3. Files modified in this session

- `researchos/ingestion/arxiv_client.py` — field-aware query building.
- `researchos/agents/research_agent.py` — query prompt mentions `au:`/`ti:` hints;
  field quotes survive query cleanup.
- `researchos/evaluation.py` — unchecked-claim denominator, answer coverage, output.
- `researchos/agents/citations.py` — `Result.rejected`, rejected-quote capture/display.
- `researchos/storage/run_store.py` — serialize `results[*].rejected`.
- `researchos/processing/passages.py` — section weights, numbered method inference,
  abstract skipping.
- `researchos/llm/groq_client.py` — empty-reply retry.
- `researchos/main.py` — `--show-evidence` help text.
- `tests/test_arxiv_client.py` — field-query tests.
- `tests/test_evaluation.py` — denominator, coverage, and output tests.
- `tests/test_citations.py` — rejected-quote capture and display tests.
- `tests/test_run_store.py` — rejected-quote serialization test.
- `tests/test_passages.py` — section detection, weights, numbered inference, abstract.
- `tests/test_groq_client.py` — empty-reply retry tests.
- `tests/test_research_agent.py` — field-quote preservation test.
- `docs/EVALUATION.md` — metrics, caveats, two GNN baselines, cross-domain baseline,
  retrieval-depth check, field and passage samples.
- `docs/API_SPEC.md` — mode-aware credentials; `--show-evidence`; field syntax.
- `docs/DATABASE_SCHEMA.md` — `results[*].rejected` field.
- `docs/DEPLOYMENT.md` — run-log reproducibility wording.
- `docs/DATA_FLOW.md` — field-aware search, section-aware excerpts, evaluation flows.
- `docs/KNOWN_ISSUES.md` — checker, coverage, passage, and ranking updates.
- `docs/ARCHITECTURE.md` — field-aware ingestion, rejected-quote invariant, metrics.
- `docs/TESTING.md` — 169-test baseline and coverage notes.
- `context.md`, `README.md` — dates, counts, field syntax, behavior.
- `CURRENT_STATUS.md`, `CHANGELOG.md`, `TODO.md`, `IMPLEMENTATION_PLAN.md`,
  `HANDOFF.md` — status, history, and next priorities.

## 4. Current implementation state

- Step 19 follow-up mode is complete and committed: sources stay loaded, the last two
  turns are context, each turn is citation-checked, sources print per turn, and each
  logged turn is a normal run log.
- Fixed-query retrieval evaluation runs without Groq credentials.
- `--answers` evaluation counts unchecked claims in the support-rate denominator and
  reports answer coverage from papers the answer actually cited.
- Rejected checker quotes are visible with `--show-evidence` and persisted in logs.
- `build_query` handles plain phrases, all-words queries, and explicit `au:`/`ti:`/`abs:`
  fields. Plain-only queries keep their old query strings.
- Passage selection is section-aware: method/results weights, numbered hierarchy for
  descriptive method headings, abstract skipped.
- Groq empty replies are retried; a repeated empty reply becomes a skipped check, not
  a silent success.
- Answer baselines cover 3 GNN and 4 cross-domain questions; no full 18-question answer
  run yet.

## 5. Live results

### Cross-domain `--answers` baseline (2026-12-01, 14:38 local)

```bash
python -m researchos.evaluation --file data/eval-cross-domain.json --answers
```

Exit 0; model `openai/gpt-oss-120b`; five Groq 429s retried after 25 s each.

| Metric | Value |
|---|---|
| Questions | 4 (0 failed) |
| Retrieval hits | 1/4 |
| Mean recall | 0.25 |
| Answer coverage | 1/4 (0.25) |
| Coverage hits | 1/4 |
| Claims | 20 |
| Supported | 12 (0.60) |
| Verdicts | 12 supported, 2 partial, 0 unverified, 1 unsupported, 5 unchecked |

The RAG question's 0.00 support rate is a checker failure: an empty reply left all 5
claims unchecked. Empty replies are now retried; the baseline predates the retry. Only
diffusion retrieved its expected paper, and its generated query matched a fixed query.
The RLHF question scored 6/6 support with 0/1 retrieval, confirming support measures
the answer/checker path rather than retrieval quality.

### Retrieval-depth check (2026-12-01, 14:44–14:45 local)

Fixed queries, 4 cross-domain questions, blank Groq keys, exit 0 for both.

| Depth | Papers per question | Hits | Mean recall |
|---|---:|---:|---:|
| 4 | 10–12 | 4/4 | 1.00 |
| 8 | 21–24 | 4/4 | 1.00 |

Depth 8 adds no recall and nearly doubles the papers, so the default stays 4.

### Passage-selection sample (2026-12-01)

Real PDF `2202.12508` (deep supervision for GNNs), question "How does deep supervision
address over-smoothing in graph neural networks?". Selected excerpts came from the
method section, empirical evaluation, and conclusion. Before numbered-section
inference, two of three came from related work. One sample, not a scored evaluation.

### Earlier GNN baselines

- 14:18: 3 questions, 13 claims, 6 supported (0.46), 0 unchecked; predates coverage.
- 14:26: 3 questions, coverage 2/8 (0.25), 12 claims, 8 supported (0.67), 0 unchecked.

### Field-query spot check (2026-12-01)

| Query | Top result |
|---|---|
| `ti:"attention is all you need"` | `1706.03762v7` Attention Is All You Need |
| `au:goodfellow ti:"generative adversarial networks"` | `1406.2661v1` Generative Adversarial Networks |

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **169 passed in 0.14 s**, exit 0 |
| `grep -c '^def test_' tests/*.py` | 169 test functions in 13 files |

The unit tests use fake logs, PDFs, and HTTP responses; they do not touch the network
or require an API key. Live baselines are separate commands.

## 7. Outstanding failures

None.

## 8. Known limitations

1. Answer baselines cover 7 questions total across two subsets, not all 18.
2. Generated queries are the retrieval bottleneck: 1/4 hits versus 4/4 for fixed
   queries on the same cross-domain questions.
3. The checker can skip claims; unchecked claims are visible and counted, but remain
   unjudged.
4. Answer coverage is citation-based: a paper mentioned by name but not cited counts as
   uncovered.
5. Field hints are optional: generated queries only use `au:`/`ti:` when the planner
   emits them.
6. Follow-ups intentionally do not search arXiv again.
7. `--summarize` and end-to-end `--ask --full-text` remain unverified live.

## 9. Exact next steps

1. **TD-13**: improve the query-planning prompt using the recorded failures. Measure
   with `python -m researchos.evaluation --file data/eval-cross-domain.json
   --generated-queries`. Target 4/4 retrieval hits at `--per-query 4`.
2. **TD-25**: live-verify `--summarize` and `--ask --full-text`; record exit codes and
   output in `CURRENT_STATUS.md`, `docs/EVALUATION.md`, and this file.
3. **TD-07 / TD-11 / TD-12 / TD-14 / TD-24 are closed**; do not reintroduce a second
   coverage implementation, change plain-query strings, or raise the depth default
   without new evidence.

## 10. Important decisions

- Unchecked claims stay in the evaluation denominator; skipping a check must not look
  like support.
- Rejected checker quotes are retained and shown with `--show-evidence`; a failed
  quote should be diagnosable without opening the run log.
- Answer coverage is measured against papers the answer actually cited (`cited` in the
  run log), not against all retrieved papers. This distinguishes "could not find" from
  "found but ignored".
- Field syntax is explicit and additive: `au:`/`ti:`/`abs:` clauses are ANDed, quoted
  multi-word values stay intact, and plain-only queries keep their previous strings.
- Passage selection prefers method/results sections and uses numbered section
  hierarchies; it never returns a passage with zero question-keyword overlap.
- Retrieval depth stays at 4: depth 8 added no recall on the cross-domain subset and
  nearly doubled context size.
- Evaluation remains mode-aware about credentials: fixed-query retrieval is key-free;
  `--answers` and generated queries require the LLM.
- Follow-up mode still reuses loaded sources and does not silently re-search.

## 11. Information to avoid repeating work

- Commits `ee1c1ca` through `b7bccc8` were reviewed or authored; do not re-review them
  unless code changes.
- The credential-free retrieval baseline, live two-turn follow-up, both GNN `--answers`
  runs, the cross-domain `--answers` run, the depth check, and the field-query checks
  were already run on 2026-12-01. Do not repeat them unless prompts, retrieval,
  credentials handling, or a metric definition changes.
- The first GNN answer baseline has **no coverage number**; do not infer one from
  recall.
- Current verified test count is **169** in 13 files.
- `data/runs/` and `data/pdfs/` hold live artifacts and `data/` is gitignored.
