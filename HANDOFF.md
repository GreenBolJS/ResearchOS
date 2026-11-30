# ResearchOS — Session Handoff

Handoff date: **2026-11-30**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture.

## 1. Current objective

1. Commit the repository documentation so a new agent can resume without chat history.
2. Finish step 19: interactive follow-up mode (`--follow-up`), which had been
   implemented in the working tree but was uncommitted and missing error-path tests.

## 2. Work completed

- Committed the documentation set as `ee1c1ca` ("Document the repository for agent
  handoffs"): 22 files, no application behavior changes.
- Reviewed and preserved the pre-existing follow-up implementation (session model,
  `answer_question`, per-turn logging, CLI loop).
- Added graceful `Ctrl-C` handling while a follow-up answer is being generated.
- Added 8 tests covering follow-up error/exit paths and history capping.
- Updated status docs (`CURRENT_STATUS.md`, `CHANGELOG.md`, `TODO.md`,
  `IMPLEMENTATION_PLAN.md`, `docs/TESTING.md`, ADR-0005) in the same feature commit.
- Ran the full suite: **138 passed**.

## 3. Current implementation state

- Follow-up mode is complete for the offline-tested scope:
  - `--ask ... --follow-up` runs the initial pipeline once, then reads questions.
  - Empty line, `exit`, `quit`, EOF, and Ctrl-C (at the prompt or during an answer)
    exit cleanly.
  - Each turn reuses the loaded papers/excerpts, gets the last two turns as context,
    is renumbered, checked, annotated, and printed with its own sources.
  - `--log` writes one JSON record per turn.
- Live behavior against real arXiv/Groq was **not** exercised.
- No application features outside step 19 were changed.

## 4. Files created / modified / deleted

Documentation commit `ee1c1ca` (created):

- `AGENTS.md`, `IMPLEMENTATION_PLAN.md`, `CURRENT_STATUS.md`, `HANDOFF.md`,
  `CHANGELOG.md`, `TODO.md`
- `docs/ARCHITECTURE.md`, `docs/DATA_FLOW.md`, `docs/DATABASE_SCHEMA.md`,
  `docs/API_SPEC.md`, `docs/TESTING.md`, `docs/EVALUATION.md`,
  `docs/KNOWN_ISSUES.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`
- `docs/DECISIONS/README.md` plus ADR-0001 through ADR-0005

Modified in the documentation commit:

- `context.md` — replaced the step diary with a stable overview; history moved to
  `CHANGELOG.md`.

Follow-up completion commit:

- `researchos/main.py` — Ctrl-C during an answer breaks the loop cleanly.
- `tests/test_main.py` — 7 new tests (LLM error continue, EOF, Ctrl-C at prompt,
  Ctrl-C during answer, `exit` keyword, exit code 2, no-papers skip).
- `tests/test_research_agent.py` — history capped to the last two turns.
- Pre-existing uncommitted feature files included in this commit: `README.md`,
  `researchos/agents/citations.py`, `researchos/agents/research_agent.py`,
  `tests/test_citations.py` (all from the earlier step 19 work).
- Status docs updated as listed above.

Deleted: none.

## 5. Tests executed and actual results

| Command | Result |
|---|---|
| `python -m pytest -q` (before step 19 tests) | 130 passed, exit 0 |
| `python -m pytest -q` (after step 19 tests) | **138 passed in 0.15 s**, exit 0 |
| `python -V` | `Python 3.14.5` |
| Documentation link/secret check | 22 docs, no broken links, no secrets |

Not executed: live arXiv queries, Groq calls, `--ask`, `--follow-up`, evaluation,
real PDF download/extraction. Do not treat these paths as verified.

## 6. Outstanding failures

None. The suite is green and the working tree is clean after the follow-up commit.

## 7. Known bugs and quirks

1. `evaluation.main()` requires Groq credentials even for fixed-query retrieval runs
   that make no LLM call (KI-01).
2. Follow-up run logs record session-wide `queries`/`papers`, not per-turn retrieval
   (KI-14, TD-04).
3. `--show-evidence`, `--full-text`, `--log` are silently ignored without `--ask`
   (KI-15).
4. `--save` is ignored with `--load`, silently (KI-16).
5. Same-second filename collisions for saves/run logs (KI-17).

## 8. Exact next steps

1. **Live smoke test** (needs a real `.env`; spends arXiv/Groq calls):

   ```bash
   python -m researchos.main --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" --follow-up --show-evidence
   ```

   Ask one follow-up, confirm sources stay the same and no new arXiv searches appear,
   exit with an empty line. Record the outcome here (TD-02).
2. Decide follow-up log semantics: session-wide (current) or turn-specific. If
   changed, update `save_turn_log`, `docs/DATABASE_SCHEMA.md`, and tests (TD-04).
3. Record a real `--answers` baseline in `docs/EVALUATION.md` with model name and date.
4. Begin Phase 2: author/title-aware arXiv search (TD-11), then re-run the
   `--per-query 8` experiment (TD-12).

## 9. Important decisions

- CLI-first, local-only tool; no service or UI (ADR-0001).
- JSON files are the persistence layer; no database (ADR-0002).
- One LLM client module; provider choice isolated (ADR-0003).
- Citation verdicts are code-verified against quotes (ADR-0004).
- Follow-ups reuse the initial source set rather than re-searching (ADR-0005,
  now committed).

## 10. Information to avoid repeating work

- The follow-up implementation was written before this session; it was reviewed and
  completed, not rewritten. Do not rebuild the session model from scratch.
- Documentation is committed in `ee1c1ca`; status files now describe the follow-up
  completion commit. Do not re-run the audit.
- Current verified test count is **138** (13 files). Old notes saying 124/130 are stale.
- `context.md` no longer holds the step-by-step history; it lives in `CHANGELOG.md`.
- `.env.example` begins with a `[TEMPLATE]` line that `python-dotenv` ignores.
- `data/` contents are gitignored and machine-local.
