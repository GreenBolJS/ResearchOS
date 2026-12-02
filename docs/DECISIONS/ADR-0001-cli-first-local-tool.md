# ADR-0001: CLI-first, local-only tool

- Status: Accepted; amended by ADR-0008 (local web UI, 2026-12-02)
- Date: 2026-11-30
- Deciders: project owner

> The CLI-first, single-user, local-only principles still hold. ADR-0008 adds an
> optional localhost web UI and JSON API; it does not add hosting, auth, or a database.
> The statement "there is no HTTP server, web UI" below records the original decision,
> not the current state.

## Context

ResearchOS is a personal research assistant used interactively from a terminal. The
earliest committed version (`2d657fa`) established a Python package with no server.
Every feature since — search, PDF ingestion, summaries, `--ask`, evaluation — has been
a CLI command or a module invoked by one.

The project owner is learning professional practices and values small steps and few
dependencies. Multi-user concerns (accounts, sessions, authorization, hosting cost)
would dominate the work and are not needed to validate the core idea.

## Decision

Keep ResearchOS a synchronous, single-user, local command-line application:

- Entry points are `python -m researchos.main` and `python -m researchos.evaluation`.
- There is no HTTP server, web UI, background worker, or daemon.
- All state is local; the only network calls are arXiv and Groq.
- Modules are importable and testable without a running service.

## Consequences

Positive:

- Minimal operational surface: no hosting, auth, database, or deployment pipeline.
- Fast iteration; tests run offline in well under a second.
- Easy to reason about: one process, one request path.

Negative:

- No sharing, scheduling, or concurrent users.
- No API for other tools to call; integration requires shelling out.
- A future web UI would need a new architecture, not a thin wrapper.

Follow-up: if a hosted interface is ever wanted, write a new ADR covering server,
auth, storage, secrets, and cost before writing code (Phase 5 in
`../IMPLEMENTATION_PLAN.md`).

## Alternatives considered

- **Web app first.** Rejected: would delay validating retrieval/answer quality and
  add auth, hosting, and frontend work.
- **Library-only package.** Rejected: the primary use is interactive exploration; a
  CLI is the smallest usable interface.
- **Desktop GUI.** Rejected as unnecessary complexity for a single user.
