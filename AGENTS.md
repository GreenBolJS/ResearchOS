# AGENTS.md — Instructions for coding agents

This file is the entry point for any coding agent (or human) working on ResearchOS.
It is platform-independent: nothing here depends on a particular model, IDE, or vendor.
It lives at the repository root so agent tooling can auto-load it.

Read this file first, then `docs/context.md`, then `docs/CURRENT_STATUS.md` before changing code.

## 1. What this repository is

ResearchOS is a **local Python application**. It searches arXiv, downloads and reads
papers, summarizes them with an LLM (Groq), and answers research questions with
citation-checked sources.

It has two interfaces over the same pipeline: a command-line program and an optional
localhost-only web UI with a small JSON API (`researchos/web.py`, ADR-0008). There is
**no database, no hosted service, and no authenticated/public API**. Web conversations
are in memory and are lost on restart. `docs/CURRENT_STATUS.md` is the single source of
truth for what is implemented.

## 2. Required reading before you implement

| Question | Read |
|---|---|
| What is this project, and how is it structured? | `docs/context.md`, `docs/ARCHITECTURE.md` |
| What actually works right now? | `docs/CURRENT_STATUS.md` |
| What should be built next, and in what order? | `docs/IMPLEMENTATION_PLAN.md`, `docs/TODO.md` |
| What was the last session doing? | `docs/HANDOFF.md` |
| How does data move and get stored? | `docs/DATA_FLOW.md`, `docs/DATABASE_SCHEMA.md` |
| What is the public interface? | `docs/API_SPEC.md` |
| Why was a design chosen? | `docs/DECISIONS/` |
| How do I test it? | `docs/TESTING.md` |
| What is known to be broken or risky? | `docs/KNOWN_ISSUES.md`, `docs/SECURITY.md` |
| How is it run or shipped? | `docs/DEPLOYMENT.md` |

Then read the source modules you will touch **and their tests**. Do not rely on
this documentation alone for behavior; the code is authoritative. If documentation
and code disagree, trust the code and fix the documentation in the same change.

## 3. Operating protocol (mandatory)

1. **Inspect before implementing.** Read the relevant docs, source, and tests first.
2. **Never assume conversation history exists.** A new agent may see only the
   repository. Put decisions and state in files, not in chat.
3. **Never overwrite existing functionality without understanding dependencies.**
   Search for call sites and tests before changing a function's behavior or signature.
4. **Follow the established architecture** unless a justified change is approved.
   Structural changes require an ADR in `docs/DECISIONS/` before or with the change.
5. **Break large tasks into small, independently verifiable milestones.** One
   milestone should be reviewable and testable on its own.
6. **Write or update tests for implemented functionality.** Tests must not touch
   the network or require an API key.
7. **Run the relevant tests after implementation.** Report the real command and result.
8. **Update documentation when implementation makes it inaccurate.** At minimum:
   `docs/CURRENT_STATUS.md`, `docs/CHANGELOG.md`, `docs/TODO.md`, and the affected
   reference file.
9. **Record significant architectural changes in an ADR** (`docs/DECISIONS/`).
10. **Never claim a feature is complete without verification.** "It compiles" is
    not "it works". Say what you ran and what you did not run.
11. **Never invent test results or claim commands passed when they were not run.**
    Copy actual exit status and summary lines.
12. **Preserve backward compatibility unless explicitly instructed otherwise.**
    CLI flags, JSON file fields, and module-level function signatures are contracts.

### Additional local rules

- Do **not** commit `.env`, API keys, tokens, or run logs containing paper text.
- Do **not** add dependencies casually. `pyproject.toml` is the dependency source of
  truth and stays intentionally small; `requirements.txt` is only a one-line editable
  install alias. A new dependency needs a clear justification (and preferably an ADR).
- Do **not** make tests perform real HTTP calls. Use `monkeypatch`, fixtures, and
  in-memory PDFs, following the existing tests.
- Respect arXiv rate limits: keep existing delays (3 s between agent searches,
  5 s between evaluation searches) and retry behavior.
- Keep modules small and single-purpose; do not introduce frameworks or layers
  that the task does not need.

## 4. Definition of done

A change is done only when all of the following are true:

- [ ] Behavior matches the request, with no unrelated refactors or features.
- [ ] Tests were added or updated for the changed behavior.
- [ ] `python -m pytest` was run and passed (record the exact count).
- [ ] `docs/CURRENT_STATUS.md` reflects the new reality.
- [ ] `docs/CHANGELOG.md` has an entry under `Unreleased` (or the release heading).
- [ ] `docs/TODO.md` no longer lists finished work and lists new debt.
- [ ] `docs/HANDOFF.md` is updated if the session ends with work in progress.
- [ ] Any architectural decision is recorded as an ADR.
- [ ] No secret or user data was added to a tracked file.

## 5. Environment and commands

```bash
cd <repo root>
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env              # then fill GROQ_API_KEY and GROQ_MODEL
python -m pytest
python -m researchos.main --help
```

- Supported Python: **3.10+** (README). The audited machine runs 3.14.5.
- Runtime dependencies: `python-dotenv`, `requests`, `pypdf`, `rank-bm25`,
  `sentence-transformers`; `pytest` is the `dev` extra. All are declared in
  `pyproject.toml`.
- Runtime settings come from `.env` at the repo root via `researchos/config.py`.
  `GROQ_API_KEY` and `GROQ_MODEL` are required for any LLM feature.
- Packaging is defined in `pyproject.toml`. An editable install exposes `researchos`,
  `researchos-eval`, and `researchos-web`; the module invocations above remain
  supported. There is no CI configuration.
- Run everything from the repository root.

## 6. Code conventions in use

- Standard library first; small pure functions; explicit error types.
- One module owns each external dependency:
  `groq_client.py` (LLM), `arxiv_client.py` (arXiv), `pdf_text.py` (pypdf),
  `json_store.py` / `run_store.py` (on-disk formats), `web.py` (HTTP transport).
- The web layer is a thin adapter: it must call `research_session()` /
  `answer_question()` rather than reimplementing retrieval or citation logic. The
  frontend is plain HTML/CSS/JS with no build step; do not add `innerHTML` for paper or
  model text, and keep the server localhost-only and unauthenticated by design.
- Pure logic (parsing, formatting, citation rules) stays separate from I/O so it
  can be tested without network or disk.
- Dataclasses for records (`Paper`, `ResearchRun`, `ResearchSession`, `AnswerTurn`).
- User-facing progress and warnings go to **stderr**; answers and results go to **stdout**.
- Failures should be diagnosable and distinct: "could not verify" (evidence check
  failed) is not "not supported" (checker found no support).

## 7. Documentation map and ownership

| File | Contains | Update when |
|---|---|---|
| `README.md` | User-facing setup and usage | CLI or setup changes |
| `AGENTS.md` | Agent rules (this file) | Process changes |
| `docs/context.md` | Stable project overview | Scope/stack changes |
| `docs/IMPLEMENTATION_PLAN.md` | Phased roadmap | Priorities change |
| `docs/CURRENT_STATUS.md` | Snapshot of reality | Every substantial change |
| `docs/HANDOFF.md` | Latest session handoff | End of every session |
| `docs/CHANGELOG.md` | Significant changes, append-only | Every notable change |
| `docs/TODO.md` | Outstanding work and debt | Every change |
| `docs/ARCHITECTURE.md`, `docs/DATA_FLOW.md`, `docs/DATABASE_SCHEMA.md`, `docs/API_SPEC.md`, `docs/TESTING.md`, `docs/EVALUATION.md`, `docs/KNOWN_ISSUES.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md` | Deep reference | When the subject changes |
| `docs/DECISIONS/ADR-*.md` | Architecture decisions | New/revised decisions |

All project documentation except this file and `README.md` lives in `docs/`;
the repository root keeps only `README.md` and `AGENTS.md`. Avoid duplicating
content across files; link instead. Each file should have one job.

## 8. Session handoff protocol

Before ending a substantial session, update `docs/HANDOFF.md` with:

1. Current objective.
2. Work completed.
3. Files created, modified, or deleted.
4. Current implementation state (what works, what is half-done).
5. Tests executed and their **actual** results.
6. Outstanding failures.
7. Known bugs.
8. Exact next steps (file paths and commands).
9. Important architectural decisions.
10. Anything the next agent needs to avoid repeating work.

Then update `docs/CURRENT_STATUS.md`. Append to `docs/CHANGELOG.md`; never rewrite
history there.

## 9. When to ask a human

Ask only when the repository cannot answer the question and the choice is
irreversible or materially changes scope. Examples: choosing a database or web
framework, adding a paid dependency, changing the public CLI contract, or
deleting user data. Routine implementation choices are the agent's job.
