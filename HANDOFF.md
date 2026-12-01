# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Finish the trust work around answer evaluation: record a first answer baseline, make
skipped checker claims count against support, surface rejected checker quotes, and
measure whether answers actually cite the expected papers.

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
- Recorded the first live `--answers` baseline on the first 3 golden questions. Details
  are in `docs/EVALUATION.md`; the raw log is
  `data/eval-answers-baseline-20261201.log` (gitignored).
- Closed TD-07: `--answers` evaluation now reports answer coverage — expected arXiv
  papers the answer actually cited — names uncited expected papers per question, and
  adds aggregate coverage and coverage hits to the summary. Tests added.
- Fixed stale documentation about credentials, run-log provenance, test counts,
  evaluation output, and coverage.

## 3. Files modified in this session

- `researchos/evaluation.py` — unchecked-claim denominator, answer coverage, output.
- `researchos/agents/citations.py` — `Result.rejected`, rejected-quote capture/display.
- `researchos/storage/run_store.py` — serialize `results[*].rejected`.
- `researchos/main.py` — `--show-evidence` help text.
- `tests/test_evaluation.py` — denominator, coverage, and output tests.
- `tests/test_citations.py` — rejected-quote capture and display tests.
- `tests/test_run_store.py` — rejected-quote serialization test.
- `docs/EVALUATION.md` — metric definitions, caveats, recorded answer baseline.
- `docs/API_SPEC.md` — mode-aware credentials; `--show-evidence` and `--answers` behavior.
- `docs/DATABASE_SCHEMA.md` — `results[*].rejected` field.
- `docs/DEPLOYMENT.md` — run-log reproducibility wording.
- `docs/DATA_FLOW.md` — evaluation and evidence flow.
- `docs/KNOWN_ISSUES.md` — KI-03 and KI-04 updates.
- `docs/ARCHITECTURE.md` — rejected-quote invariant, coverage metrics, error rows.
- `docs/TESTING.md` — 147-test baseline and coverage notes.
- `context.md`, `README.md` — dates, counts, behavior.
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
- The recorded answer baseline covers 3 GNN questions and predates answer coverage.
  No live run has yet reported a coverage number.

## 5. Live results

### `--answers` baseline (2026-12-01, 14:18 local)

```bash
python -m researchos.evaluation --answers --limit 3
```

Exit 0; model `openai/gpt-oss-120b`; 3 Groq 429s retried after 25 s each.

| Metric | Value |
|---|---|
| Questions | 3 (0 failed) |
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Claims | 13 |
| Supported | 6 (0.46) |
| Verdicts | 6 supported, 5 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

The first question retrieved 11 papers but 0 of 6 expected papers, so its 0.80 support
rate measures the answer/checker path, not retrieval quality. This run predates answer
coverage. Full details are in `docs/EVALUATION.md`.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **147 passed in 0.10 s**, exit 0 |
| `grep -c '^def test_' tests/*.py` | 147 test functions in 13 files |
| `python -m researchos.evaluation --answers --limit 3` | exit 0; baseline above |

The unit tests use fake logs, PDFs, and HTTP responses; they do not touch the network
or require an API key. The live baseline is the separate command above.

## 7. Outstanding failures

None.

## 8. Known limitations

1. The answer baseline covers only 3 GNN questions, not the full 18-question set, and
   contains no coverage number.
2. The checker can skip claims; they are visible in `unchecked_claims` and counted in
   evaluation, but they remain unjudged.
3. Answer coverage is citation-based: a paper mentioned by name but not cited counts as
   uncovered.
4. Follow-ups intentionally do not search arXiv again; if the loaded papers do not
   cover a topic, the answer says so.
5. `--summarize`, real PDF download/extract, and `--full-text` remain unverified live.

## 9. Exact next steps

1. **TD-11**: author/title-aware arXiv search (`au:`, title variants); the no-key run
   reconfirmed the over-smoothing question at recall 0.50.
2. Rerun `--answers` with the new coverage metric, ideally on a cross-domain subset,
   and record coverage plus support in `docs/EVALUATION.md` with date and model.
3. **TD-12**: re-run `--per-query 8` only if retrieval work needs a fresh comparison.
4. **TD-07 is closed**; do not reintroduce a second coverage implementation.

## 10. Important decisions

- Unchecked claims stay in the evaluation denominator; skipping a check must not look
  like support.
- Rejected checker quotes are retained and shown with `--show-evidence`; a failed
  quote should be diagnosable without opening the run log.
- Answer coverage is measured against papers the answer actually cited (`cited` in the
  run log), not against all retrieved papers. This distinguishes "could not find" from
  "found but ignored".
- Evaluation remains mode-aware about credentials: fixed-query retrieval is key-free;
  `--answers` and generated queries require the LLM.
- Follow-up mode still reuses loaded sources and does not silently re-search.

## 11. Information to avoid repeating work

- Commits `ee1c1ca` through `56aa778` were reviewed; do not re-review them unless code
  changes.
- The credential-free retrieval baseline, live two-turn follow-up, and first
  `--answers` baseline were already run on 2026-12-01. Do not repeat them unless
  prompts, retrieval, credentials handling, or the metric definition changes.
- The first answer baseline has **no coverage number**; do not infer one from recall.
- Current verified test count is **147** in 13 files.
- `data/runs/` holds live run logs and is gitignored; `data/` is not committed.
