# ResearchOS — Session Handoff

Handoff date: **2026-12-01 local (2026-11-30 UTC)**. This is the latest handoff.
Read `CURRENT_STATUS.md` for the broad picture.

## 1. Current objective

Live-test step 19 (interactive follow-up mode) against real arXiv and Groq, record
the results, and resolve the follow-up log-semantics question.

## 2. Work completed

- Ran a real two-turn session: initial question plus one follow-up, with
  `--show-evidence` and `--log`. Exit code 0.
- Verified the follow-up reused the same 12 sources and did **not** search arXiv again.
- Verified both run logs (`data/runs/`, gitignored): initial 12 papers / 7 cited;
  follow-up 12 session papers / 4 cited.
- Decided follow-up log semantics: session-wide `queries`/`papers` are intentional;
  `cited` and verdicts are turn-specific. Added test assertions to lock it.
- Updated status docs, TODO, ADR-0005, schema doc, and known issues.
- Full suite still passes.

## 3. Live test details

Command:

```bash
printf 'How do residual connections help with over-smoothing?\n\n' | \
python -m researchos.main \
  --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" \
  --follow-up --show-evidence --log
```

Outcome: **exit 0**. Two answers printed, each with numbered sources and evidence.

| Stage | Result |
|---|---|
| Query planning | 3 phrases: over-smoothing graph neural networks; over-smoothing GNN residual connections; over-smoothing graph neural skip connections |
| Retrieval | 12 unique papers from 3 searches; 3 s spacing honored |
| Turn 1 answer | 6 items, 7 cited; checker: 1 supported, 2 unverified, 3 unchecked |
| Follow-up | No arXiv searches; 12 sources reused; 4 cited; checker: 2 supported, 2 partial, 1 unsupported |
| Groq rate limits | Two 429s, each waited 25 s and retried successfully |
| Run logs | One initial + one follow-up record written |

Run logs (machine-local, gitignored):

- `data/runs/20261201-010246-what-are-the-main-approaches-to-reducing-over-smoo.json`
- `data/runs/20261201-010402-how-do-residual-connections-help-with-over-smoothi.json`

Verified from the logs: identical `queries` and identical 12-paper set in both;
follow-up `cited` is a subset of session papers; follow-up verdicts differ from turn 1.

## 4. Current implementation state

- Step 19 is live-verified for the happy path and recorded.
- Follow-up log semantics are decided and tested.
- No application features were changed in this session; only docs, one test, and
  test assertions.
- Live `--summarize`, `--download`/`--extract` on real papers, and a full evaluation
  run remain unverified.

## 5. Files modified

- `tests/test_main.py` — extended the follow-up log test to assert session-wide
  `queries`/`papers` and turn-specific `cited`.
- `HANDOFF.md`, `CURRENT_STATUS.md`, `TODO.md`, `CHANGELOG.md`,
  `IMPLEMENTATION_PLAN.md`
- `docs/DATABASE_SCHEMA.md`, `docs/KNOWN_ISSUES.md`,
  `docs/DECISIONS/ADR-0005-follow-up-sessions.md`

Created/deleted: none (run logs are gitignored data).

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `python -m pytest -q` | **138 passed**, exit 0, after the test change |
| Live two-turn `--follow-up` command above | exit 0; results table in section 3 |

## 7. Outstanding failures

None in the offline suite or the live happy path.

## 8. Observations from the live run (not new bugs)

1. **Checker parsed only part of turn 1.** Six cited items produced three judgements;
   the summary reported "3 unchecked". This is KI-04 / TD-09 and is now evidenced
   live, not hypothetical.
2. **Verdicts are conservative.** Two turn-1 items were `UNVERIFIED` even though the
   answer looked plausible; the checker's quote was not found in the source. This may
   be a checker paraphrase or a real overreach — inspect `checker_reply` in the log.
3. **Rate limits are real.** Two 25 s waits on the follow-up added ~50 s. A long
   session can be slow on the free tier.
4. **Citation numbers change per turn** (e.g. [1] in turn 1 vs [1] in turn 2 refer to
   different papers). Sources are printed each turn, so this is expected (KI-20).
5. **Answers overreach sometimes.** Follow-up item 3 was `UNSUPPORTED` by its cited
   source; the annotation correctly flagged it.

## 9. Exact next steps

1. **TD-09**: make partially parsed checker replies explicit. Either warn per
   unparsed claim or improve parsing; re-run the same live question and confirm
   unchecked count drops or is explained. This is now the top quality bug.
2. **TD-05**: let fixed-query retrieval evaluation run without Groq credentials.
3. **TD-06**: record an `--answers` baseline with the model name and date in
   `docs/EVALUATION.md`.
4. **TD-11**: author/title-aware arXiv search, then TD-12 depth experiment.

## 10. Information to avoid repeating work

- The live follow-up test has been done; do not rerun it just to confirm the feature
  works. Re-run only after changes to prompts, checker, or session logic.
- Session-wide follow-up logs are intentional and tested; do not "fix" them into
  turn-specific papers without a superseding ADR.
- Current verified test count is **138** in 13 files.
- `data/runs/` logs contain full abstracts and are machine-local; do not commit them.
- The two 429s mean a real session may need ~1 extra minute on the free tier.
