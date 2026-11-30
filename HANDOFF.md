# ResearchOS — Session Handoff

Handoff date: **2026-12-01 local (2026-11-30 UTC)**. This is the latest handoff.
Read `CURRENT_STATUS.md` for the broad picture.

## 1. Current objective

Fix the checker coverage gap observed in the live run (fewer judgements than cited
claims) and make run logs comparable across models by recording the model name and
package version.

## 2. Work completed

- When the checker judges fewer claims than were cited, `check_claims()` now prints
  `Warning: checker judged X of Y claims; unchecked: 2, 4` with the claim numbers.
- The unchecked claims (number + exact claim line) flow through `AnswerTurn` and
  `ResearchRun` into the run log as `unchecked_claims`.
- Run logs now include `model` (the `GROQ_MODEL` value) and `package_version`.
- Added `researchos.__version__ = "0.1.0"` as the version source.
- Extended follow-up logs to carry model and unchecked claims.
- Added/extended tests: partial checker reply names and logs the skipped claim; run
  logs assert model, version, and unchecked claims.
- Updated schema, status, changelog, known issues, testing docs, and the roadmap.

## 3. Current implementation state

- Checker coverage is reported and persisted; the claims are still unjudged by the
  model (reporting fix, not a parsing guarantee).
- `unchecked_claims` is empty when all claims were judged, and when the check was
  skipped entirely (no citations or `LLMError`).
- Live behavior after the change has not been re-run; unit tests cover the path.

## 4. Files modified

- `researchos/__init__.py` — package version.
- `researchos/agents/research_agent.py` — `CheckReport.unchecked_claims`,
  `AnswerTurn.unchecked_claims`, warning with claim numbers, propagation to the run.
- `researchos/storage/run_store.py` — `model`, `package_version`, `unchecked_claims`
  fields and serialization.
- `researchos/main.py` — follow-up logs include model and unchecked claims.
- `tests/test_research_agent.py`, `tests/test_main.py`, `tests/test_run_store.py`.
- `CURRENT_STATUS.md`, `HANDOFF.md`, `CHANGELOG.md`, `TODO.md`, `context.md`,
  `IMPLEMENTATION_PLAN.md`, `docs/TESTING.md`, `docs/DATABASE_SCHEMA.md`,
  `docs/KNOWN_ISSUES.md`, `docs/ARCHITECTURE.md`.

## 5. Tests executed and actual results

| Command | Result |
|---|---|
| `python -m pytest -q` | **139 passed in 0.16 s**, exit 0 |

No live API calls were made in this session.

## 6. Outstanding failures

None.

## 7. Known limitations

1. The checker can still skip claims; the system now makes that visible.
2. Old run logs (before this change) lack `model` and `package_version`.
3. `--answers` evaluation still requires Groq credentials even for fixed-query runs.
4. Rejected checker quotes are still not printed (TD-08).
5. Follow-up logs intentionally store session-wide papers; `cited` is turn-specific.

## 8. Exact next steps

1. Re-run the earlier live question and confirm the new warning lists the previously
   unchecked claims and that the log contains `unchecked_claims`, `model`, and
   `package_version` (quick, but costs a few API calls).
2. **TD-05**: allow fixed-query retrieval evaluation without Groq credentials.
3. **TD-06**: record an `--answers` baseline with model name and date in
   `docs/EVALUATION.md`.
4. **TD-08**: surface rejected quotes; then **TD-11** (author/title-aware search).

## 9. Important decisions

- `unchecked_claims` stores both the 1-based claim number and the claim text, because
  the number alone is not useful after the terminal scrolls away.
- Run-log metadata is additive; existing fields and meanings are unchanged.
- Package version is a manual constant for now (no packaging metadata yet).

## 10. Information to avoid repeating work

- The checker coverage fix is implemented and tested; do not re-add a separate
  "unchecked count" field — `len(unchecked_claims)` and `results` already give it.
- `unchecked_claims` is intentionally empty when no check ran.
- Current verified test count is **139** in 13 files; old notes saying 138 are stale.
- Do not commit `data/runs/` logs; they are gitignored and contain paper text.
