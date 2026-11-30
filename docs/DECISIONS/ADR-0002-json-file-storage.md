# ADR-0002: JSON files as the persistence layer

- Status: Accepted
- Date: 2026-11-30
- Deciders: project owner

## Context

The tool saves search results, run logs, extracted text, summaries, and PDFs. Data
volume is small (dozens of papers per session), access is single-user and sequential,
and there is no query workload beyond "load this file". Adding a database would
introduce schema management, a driver dependency, and a server or embedded engine.

## Decision

Persist structured data as JSON files under `data/`, using explicit dataclasses and
serializers:

- Search results: JSON array of `Paper` objects (`storage/json_store.py`).
- Run logs: `ResearchRun.to_dict()` (`storage/run_store.py`).
- Text/summary caches: plain `.txt`; PDFs: raw bytes.
- Filenames combine a slug and a local timestamp; IDs come from arXiv.

Format details are the contract in `docs/DATABASE_SCHEMA.md`.

## Consequences

Positive:

- No dependency, migration, or server; files are human-inspectable and diffable.
- Easy backup: copy `data/`.
- Tests use `tmp_path` with no database fixture.

Negative:

- No transactions, indexes, or concurrent writers.
- Second-resolution timestamps can collide and overwrite (KI-17).
- `load_papers()` rejects unknown keys, so format evolution needs explicit handling
  (KI-19).
- No retention policy; `data/` grows until manually cleaned.
- Run logs cannot be queried without loading JSON.

## Alternatives considered

- **SQLite.** Rejected for now: solves querying and concurrency the tool does not need,
  at the cost of schema/migration work.
- **A document store or hosted DB.** Rejected: contradicts ADR-0001 and adds secrets,
  network dependencies, and cost.
- **One combined session file.** Rejected: per-run files are easier to inspect, share,
  and delete independently.

## Review trigger

Revisit if multi-user access, scheduled runs, cross-run analytics, or concurrency
become requirements. That change requires a superseding ADR.
