# ResearchOS — Session Handoff

Handoff date: **2026-11-30**. This is the latest handoff and supersedes earlier
chat-only context. Read `CURRENT_STATUS.md` first for the broad picture.

## 1. Current objective

Establish persistent, agent-independent development documentation for ResearchOS:
permanent agent rules, project context, an implementation roadmap, an accurate
status snapshot, a changelog, a debt list, reference docs, and ADRs. No application
features were to be implemented.

## 2. Work completed

- Inspected the full repository: 20 Python modules, 13 test files, `eval/`, `data/`,
  README, `.env.example`, requirements, git history, and uncommitted diff.
- Ran the offline suite: **130 passed** (`python -m pytest -q`, 0.13 s, exit 0).
- Confirmed the architecture is a local CLI with JSON storage; no frontend, backend,
  database, or HTTP API exists.
- Recorded the uncommitted follow-up feature as the newest work and the main
  repository risk.
- Created the documentation set listed in section 4.
- Migrated the old step-by-step progress history from `context.md` into
  `CHANGELOG.md` and distilled known issues into `docs/KNOWN_ISSUES.md`.

## 3. Current implementation state

- Application code was **not modified**. It is unchanged from the working tree at
  the start of this session.
- Working tree remains **dirty**: follow-up mode (`--follow-up`) plus tests and
  README edits are uncommitted on top of `24d8946`.
- Everything documented as implemented is backed by code and tests, except live
  API/network behavior, which was not exercised.

## 4. Files created / modified / deleted

Created:

- `AGENTS.md`
- `IMPLEMENTATION_PLAN.md`
- `CURRENT_STATUS.md`
- `HANDOFF.md`
- `CHANGELOG.md`
- `TODO.md`
- `docs/ARCHITECTURE.md`
- `docs/DATA_FLOW.md`
- `docs/DATABASE_SCHEMA.md`
- `docs/API_SPEC.md`
- `docs/TESTING.md`
- `docs/EVALUATION.md`
- `docs/KNOWN_ISSUES.md`
- `docs/SECURITY.md`
- `docs/DEPLOYMENT.md`
- `docs/DECISIONS/README.md`
- `docs/DECISIONS/ADR-0001-cli-first-local-tool.md`
- `docs/DECISIONS/ADR-0002-json-file-storage.md`
- `docs/DECISIONS/ADR-0003-single-groq-client.md`
- `docs/DECISIONS/ADR-0004-quote-verified-citations.md`
- `docs/DECISIONS/ADR-0005-follow-up-sessions.md`

Modified (documentation only):

- `context.md` — replaced the step diary with a stable project overview; history
  moved to `CHANGELOG.md`.

Deleted: none. Application source and tests untouched by this session.

## 5. Tests executed and actual results

| Command | Result |
|---|---|
| `python -m pytest -q` | `130 passed in 0.13s`, exit 0 |
| `python -V` | `Python 3.14.5` |
| `git status --short` | 7 modified tracked files (follow-up work), nothing from this session |
| `dotenv_values('.env.example')` | Parsed both keys correctly (template line is ignored) |

Not executed: live arXiv queries, Groq calls, `--ask`, `--follow-up`, evaluation,
real PDF download/extraction. The next agent must not assume these were verified.

## 6. Outstanding failures

None observed. The suite is green.

## 7. Known bugs and quirks (see `docs/KNOWN_ISSUES.md`)

1. `evaluation.main()` requires `GROQ_API_KEY` and `GROQ_MODEL` even for
   retrieval-only runs with fixed queries that make no LLM call.
2. Follow-up run logs record the session's full `queries`/`papers`, not the
   per-turn retrieval (no re-search happens, so this is semantics, not a crash).
3. `--show-evidence`, `--full-text`, `--log` are silently ignored without `--ask`
   (only `--follow-up` errors).
4. `context.md` was stale (written after "Step 18") while the code already had
   follow-up mode. This is now corrected; keep status files current.
5. `--save` is ignored when `--load` is used, silently.

## 8. Exact next steps

1. Review the diff and commit the follow-up feature:
   `git diff` then commit `README.md`, `researchos/agents/citations.py`,
   `researchos/agents/research_agent.py`, `researchos/main.py`,
   `tests/test_citations.py`, `tests/test_main.py`, `tests/test_research_agent.py`.
2. Live smoke test (requires a real `.env`):
   `python -m researchos.main --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" --follow-up --show-evidence`
   Ask one follow-up, confirm sources stay the same, exit with an empty line.
3. Add tests for follow-up error paths: `LLMError` continues the loop, EOF/Ctrl-C
   exits cleanly, `--follow-up` without `--ask` exits with code 2.
4. Record a real `--answers` baseline and paste it into `docs/EVALUATION.md`.
5. Start Phase 2 (author/title-aware arXiv search) only after steps 1–2.

## 9. Important decisions recorded

- CLI-first, local-only tool; no service or UI (ADR-0001).
- JSON files are the persistence layer; no database (ADR-0002).
- One LLM client module; provider choice isolated (ADR-0003).
- Citation verdicts are code-verified against quotes, not trusted from the LLM
  (ADR-0004).
- Follow-ups reuse the initial source set rather than re-searching (ADR-0005,
  status: accepted but uncommitted).

## 10. Information to avoid repeating work

- `context.md` previously contained a 18-step progress table. Its content now lives
  in `CHANGELOG.md`; do not re-add a step log to `context.md`.
- Test counts in old notes (124) predate the follow-up tests. Current verified
  count is 130.
- `.env.example` begins with a `[TEMPLATE]` line; `python-dotenv` ignores it, so
  copying it to `.env` is safe.
- The repository has no `pyproject.toml`; do not assume installable package metadata.
- `data/` contents (PDFs, text, summaries, run logs) are gitignored and machine-local.
- Do not "fix" the checker's leniency by adding more LLM prompts without measuring;
  prior attempts (scope flag) were removed for being noisy (see `CHANGELOG.md`).
