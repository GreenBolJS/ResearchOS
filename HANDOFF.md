# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Make answer evaluation trustworthy (unchecked claims, rejected quotes, answer
coverage, a recorded baseline) and improve retrieval for canonical papers with
author/title-aware arXiv fields.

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
- Recorded two live `--answers` baselines on the first 3 golden questions. The second
  run reports answer coverage. Details are in `docs/EVALUATION.md`; raw logs are in
  `data/` (gitignored).
- Closed TD-07: `--answers` evaluation reports answer coverage — expected arXiv papers
  the answer actually cited — names uncited expected papers per question, and adds
  aggregate coverage and coverage hits to the summary. Tests added.
- Closed TD-11: `build_query` supports `au:` (author), `ti:` (title), and `abs:`
  (abstract) fields with quoted multi-word values and hyphen variants; the query
  planner may emit `au:`/`ti:` hints for named or well-known papers. Nine field tests
  plus a quote-preservation test were added.
- Fixed stale documentation about credentials, run-log provenance, test counts,
  evaluation output, coverage, and author/title search.

## 3. Files modified in this session

- `researchos/ingestion/arxiv_client.py` — field-aware query building.
- `researchos/agents/research_agent.py` — query prompt mentions `au:`/`ti:` hints.
- `researchos/evaluation.py` — unchecked-claim denominator, answer coverage, output.
- `researchos/agents/citations.py` — `Result.rejected`, rejected-quote capture/display.
- `researchos/storage/run_store.py` — serialize `results[*].rejected`.
- `researchos/main.py` — `--show-evidence` help text.
- `tests/test_arxiv_client.py` — field-query tests.
- `tests/test_evaluation.py` — denominator, coverage, and output tests.
- `tests/test_citations.py` — rejected-quote capture and display tests.
- `tests/test_run_store.py` — rejected-quote serialization test.
- `docs/EVALUATION.md` — metrics, caveats, two answer baselines, field spot check.
- `docs/API_SPEC.md` — mode-aware credentials; `--show-evidence`; field syntax.
- `docs/DATABASE_SCHEMA.md` — `results[*].rejected` field.
- `docs/DEPLOYMENT.md` — run-log reproducibility wording.
- `docs/DATA_FLOW.md` — field-aware search and evaluation flows.
- `docs/KNOWN_ISSUES.md` — checker, coverage, and ranking updates.
- `docs/ARCHITECTURE.md` — field-aware ingestion, rejected-quote invariant, metrics.
- `docs/TESTING.md` — 157-test baseline and coverage notes.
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
- The recorded answer baselines cover 3 GNN questions; no cross-domain answer run yet.

## 5. Live results

### `--answers` coverage baseline (2026-12-01, 14:26 local)

```bash
python -m researchos.evaluation --answers --limit 3
```

Exit 0; model `openai/gpt-oss-120b`; 2 Groq 429s retried after 25 s each.

| Metric | Value |
|---|---|
| Questions | 3 (0 failed) |
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Answer coverage | 2/8 (0.25) |
| Coverage hits | 2/3 |
| Claims | 12 |
| Supported | 8 (0.67) |
| Verdicts | 8 supported, 2 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

An earlier 14:18 run (13 claims, 6 supported at 0.46) predates coverage; the runs are
separate samples, not a trend. In both, the first question retrieved 0 of 6 expected
papers but had high support, confirming support measures the answer/checker path rather
than retrieval.

### Field-query spot check (2026-12-01)

| Query | Top result |
|---|---|
| `ti:"attention is all you need"` | `1706.03762v7` Attention Is All You Need |
| `au:goodfellow ti:"generative adversarial networks"` | `1406.2661v1` Generative Adversarial Networks |

Both requests exited 0. These are spot checks, not golden-set scores.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **157 passed in 0.11 s**, exit 0 |
| `grep -c '^def test_' tests/*.py` | 157 test functions in 13 files |
| `python -m researchos.evaluation --answers --limit 3` | exit 0; coverage baseline above |

The unit tests use fake logs, PDFs, and HTTP responses; they do not touch the network
or require an API key. The live baseline is the separate command above.

## 7. Outstanding failures

None.

## 8. Known limitations

1. The answer baseline covers only 3 GNN questions, not the full 18-question set.
2. The checker can skip claims; they are visible in `unchecked_claims` and counted in
   evaluation, but they remain unjudged.
3. Answer coverage is citation-based: a paper mentioned by name but not cited counts as
   uncovered.
4. Field hints are optional: generated queries only use `au:`/`ti:` when the planner
   emits them, so canonical papers can still be buried.
5. Follow-ups intentionally do not search arXiv again; if the loaded papers do not
   cover a topic, the answer says so.
6. `--summarize`, real PDF download/extract, and `--full-text` remain unverified live.

## 9. Exact next steps

1. **TD-24**: record a cross-domain `--answers` baseline (at least 3 non-GNN questions)
   with coverage and support, date, and model in `docs/EVALUATION.md`.
2. **TD-12**: re-run retrieval at `--per-query 8` and change the default only if it is
   clearly better.
3. **TD-14**: if misses are evidence-selection rather than retrieval, implement
   section-aware passage selection.
4. **TD-07 / TD-11 are closed**; do not reintroduce a second coverage implementation or
   change plain-query strings.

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
- Evaluation remains mode-aware about credentials: fixed-query retrieval is key-free;
  `--answers` and generated queries require the LLM.
- Follow-up mode still reuses loaded sources and does not silently re-search.

## 11. Information to avoid repeating work

- Commits `ee1c1ca` through `56aa778` were reviewed; do not re-review them unless code
  changes.
- The credential-free retrieval baseline, live two-turn follow-up, both `--answers`
  runs, and the two field-query checks were already run on 2026-12-01. Do not repeat
  them unless prompts, retrieval, credentials handling, or the metric definition
  changes.
- The first answer baseline has **no coverage number**; do not infer one from recall.
- Current verified test count is **157** in 13 files.
- `data/runs/` holds live run logs and is gitignored; `data/` is not committed.
