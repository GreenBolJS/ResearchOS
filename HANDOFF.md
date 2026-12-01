# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Review the other agent's Step 19 work, verify the repository state, fix any issue that
would make the next measurement misleading, and recommend Step 20.

## 2. Work completed

- Inspected commits `ee1c1ca` through `56aa778`: documentation baseline, interactive
  follow-up mode, live follow-up verification, checker-coverage reporting, run-log
  provenance (`model`, `package_version`, `unchecked_claims`), and credential-free
  fixed-query evaluation.
- Confirmed the working tree is clean and in sync with `origin/main` at `56aa778`.
- Reviewed the follow-up/session, citation-checking, logging, CLI, and evaluation
  paths. No blocking defects found in Step 19 code.
- Found and fixed a measurement bug: `--answers` evaluation counted only judged
  claims, so claims the checker skipped disappeared from the denominator and inflated
  the support rate. `EvalResult` now has an `unchecked` count; `claims` is the number
  of judged results plus unchecked claims; per-question and summary output name
  unchecked claims. Old logs without `unchecked_claims` default to zero.
- Fixed stale documentation: credential requirements in `docs/API_SPEC.md` and
  `context.md`, run-log provenance in `docs/DEPLOYMENT.md`, and counts/behavior in
  `README.md`, `docs/EVALUATION.md`, `docs/DATA_FLOW.md`, `docs/KNOWN_ISSUES.md`,
  `docs/ARCHITECTURE.md`, and `docs/TESTING.md`.

## 3. Files modified in this session

- `researchos/evaluation.py` — unchecked-claim counting and reporting.
- `tests/test_evaluation.py` — new denominator and output tests; old-log fallback.
- `docs/EVALUATION.md` — metric definition and caveat.
- `docs/API_SPEC.md` — mode-aware credential contract.
- `docs/DEPLOYMENT.md` — run-log reproducibility wording.
- `docs/DATA_FLOW.md` — evaluation flow includes unchecked claims.
- `docs/KNOWN_ISSUES.md` — KI-04 notes the denominator change.
- `docs/ARCHITECTURE.md` — evaluation component description.
- `docs/TESTING.md` — 143-test baseline and coverage note.
- `context.md` — date, test count, credential requirement.
- `README.md` — evaluation output description.
- `CURRENT_STATUS.md`, `CHANGELOG.md`, `TODO.md`, `HANDOFF.md` — status and history.

## 4. Current implementation state

- Step 19 follow-up mode is complete and committed: sources stay loaded, the last two
  turns are context, each turn is citation-checked, sources print per turn, and each
  logged turn is a normal run log.
- Fixed-query retrieval evaluation runs without Groq credentials.
- `--answers` evaluation now keeps unchecked claims in the support-rate denominator.
- No changes were made to retrieval, prompts, answer quality, or follow-up searching.

## 5. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **143 passed in 0.13 s**, exit 0 |
| `grep -c '^def test_' tests/*.py` | 143 test functions in 13 files |

No live `--answers` run was performed in this session. The new tests use fake logs and
do not touch the network or require an API key.

## 6. Outstanding failures

None.

## 7. Known limitations

1. There is still no recorded `--answers` baseline. The harness is now honest about
   unchecked claims, but no live run has been recorded.
2. The checker can skip claims; they are visible in `unchecked_claims` and counted in
   evaluation, but they remain unjudged.
3. Rejected checker quotes are still not printed (TD-08).
4. Follow-ups intentionally do not search arXiv again; if the loaded papers do not
   cover a topic, the answer says so.
5. `--summarize`, real PDF download/extract, and `--answers` remain unverified live.

## 8. Exact next steps

1. **TD-06**: run `python -m researchos.evaluation --answers --limit 3` with real
   credentials, then record date, model, support rate, verdict counts, and unchecked
   count in `docs/EVALUATION.md`.
2. **TD-08**: print rejected checker quotes (or add a debug flag) so failed quotes are
   diagnosable without opening the run log.
3. **TD-07**: add answer-coverage (whether the answer cites expected papers).
4. **TD-11**: author/title-aware arXiv search; the no-key run reconfirmed the
   over-smoothing question at recall 0.50.

## 9. Important decisions

- Unchecked claims stay in the evaluation denominator; skipping a check must not look
  like support.
- Evaluation remains mode-aware about credentials: fixed-query retrieval is key-free;
  `--answers` and generated queries require the LLM.
- Follow-up mode still reuses loaded sources and does not silently re-search.

## 10. Information to avoid repeating work

- Commits `ee1c1ca` through `56aa778` were reviewed in this session; do not re-review
  them unless code changes.
- The credential-free retrieval baseline and the live two-turn follow-up were already
  verified on 2026-12-01; do not repeat them unless prompts, retrieval, or credentials
  handling change.
- Current verified test count is **143** in 13 files.
- `data/runs/` holds live logs and is gitignored.
