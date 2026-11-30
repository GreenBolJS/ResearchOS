# ResearchOS — Session Handoff

Handoff date: **2026-12-01 local (2026-11-30 UTC)**. This is the latest handoff.
Read `CURRENT_STATUS.md` for the broad picture.

## 1. Current objective

1. Re-run the earlier over-smoothing question with `--follow-up --log` and confirm
   the unchecked-claim warning and new run-log fields live.
2. Let fixed-query retrieval evaluation run without Groq credentials.

## 2. Work completed

- Live two-turn run: exit 0, 11 sources reused on the follow-up, no re-search.
- Confirmed both logs contain `model`, `package_version`, and `unchecked_claims`.
- Confirmed the checker judged all claims this run, so `unchecked_claims` is empty and
  the warning did not fire. The warning path is covered by a unit test, not this run.
- Added `requires_llm()` to `evaluation.py`: credentials are required only for
  `--answers`, `--generated-queries`, or any selected question without fixed queries.
  Validation now happens after loading/limiting questions.
- Added tests: no-key fixed-query run succeeds; no-key run with a question lacking
  fixed queries fails; `--answers` still requires credentials.
- Live-verified credential-free evaluation with one golden question.
- Updated status, changelog, TODO, evaluation docs, known issues, API spec,
  deployment, testing, and context.

## 3. Current implementation state

- Follow-up mode and its logging fields are live-verified.
- Fixed-query retrieval evaluation works with empty `GROQ_API_KEY`/`GROQ_MODEL`.
- LLM modes still fail fast with a clear message when credentials are missing.
- No changes to retrieval, prompts, or answer quality.

## 4. Files modified

- `researchos/evaluation.py` — `requires_llm()`, reordered credential check.
- `tests/test_evaluation.py` — 2 new tests; credential test now targets LLM modes.
- `CURRENT_STATUS.md`, `HANDOFF.md`, `CHANGELOG.md`, `TODO.md`, `context.md`,
  `README.md`, `docs/TESTING.md`, `docs/EVALUATION.md`, `docs/KNOWN_ISSUES.md`,
  `docs/API_SPEC.md`, `docs/DEPLOYMENT.md`.

## 5. Live results

### Follow-up run

| Metric | Turn 1 | Follow-up |
|---|---|---|
| Searches | 3 | 0 |
| Sources | 11 | 11 (reused) |
| Cited | 7 | 3 |
| Verdicts | 4 supported, 2 partial, 0 unchecked | 2 supported, 2 partial, 0 unchecked |
| Log | written | written |

Log fields present: `model = openai/gpt-oss-120b`, `package_version = 0.1.0`,
`unchecked_claims = []`. Two 429s retried after 25 s each. Exit 0.

### Evaluation run

```bash
GROQ_API_KEY= GROQ_MODEL= python -m researchos.evaluation --limit 1 --delay 0
```

Exit 0; 12 papers, 3/6 expected, recall 0.50. No LLM call, no credentials.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `python -m pytest -q` | **141 passed in 0.11 s**, exit 0 |
| Live follow-up command | exit 0 |
| Live no-key evaluation command | exit 0 |

## 7. Outstanding failures

None.

## 8. Known limitations

1. The checker can still skip claims; the system now makes that visible.
2. The unchecked-claim warning was not triggered by this live run (0 unchecked).
3. Old run logs lack `model`, `package_version`, and `unchecked_claims`.
4. Rejected checker quotes are still not printed (TD-08).
5. `--answers` and generated-query evaluation still require credentials by design.

## 9. Exact next steps

1. **TD-06**: run `python -m researchos.evaluation --answers --limit 3` with real
   credentials and record the support/verdict baseline (model + date) in
   `docs/EVALUATION.md`.
2. **TD-07**: add answer-coverage (did the answer cite the expected papers?).
3. **TD-08**: surface rejected checker quotes.
4. **TD-11**: author/title-aware arXiv search; the no-key run reconfirmed the
   over-smoothing question at recall 0.50.

## 10. Important decisions

- Credential checks are mode-aware: retrieval with fixed queries is a pure arXiv
  path and must remain runnable offline/key-free.
- Legacy behavior is preserved at CLI level; only the ordering of validation changed.

## 11. Information to avoid repeating work

- The live follow-up and no-key evaluation have been run; do not repeat them unless
  prompts, retrieval, or credentials handling change.
- `requires_llm()` is the single place defining credential need; extend it rather
  than adding ad-hoc checks in `evaluate_question`.
- Current verified test count is **141** in 13 files.
- `data/runs/` holds the live logs and is gitignored.
