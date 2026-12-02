# Architecture Decision Records

This directory records decisions that shape the codebase, so a new agent can
understand *why* without chat history. ADRs are append-only: supersede, do not rewrite.

## Index

| ADR | Title | Status | Date |
|---|---|---|---|
| [0001](ADR-0001-cli-first-local-tool.md) | CLI-first, local-only tool | Accepted; amended by 0008 | 2026-11-30 |
| [0002](ADR-0002-json-file-storage.md) | JSON files as the persistence layer | Accepted | 2026-11-30 |
| [0003](ADR-0003-single-groq-client.md) | One Groq client module for all LLM calls | Accepted | 2026-11-30 |
| [0004](ADR-0004-quote-verified-citations.md) | Code-verified citation quotes | Accepted | 2026-11-30 |
| [0005](ADR-0005-follow-up-sessions.md) | Follow-up sessions reuse loaded sources | Accepted | 2026-11-30 |
| [0006](ADR-0006-hybrid-passage-retrieval.md) | Hybrid BM25 + dense passage retrieval | Accepted | 2026-12-01 |
| [0007](ADR-0007-generated-query-evaluation.md) | Generated-query evaluation, query recovery, budgeted metrics | Accepted | 2026-12-02 |
| [0008](ADR-0008-local-web-ui.md) | Local web UI and in-memory conversation API | Accepted | 2026-12-02 |

ADRs 0001–0004 were reconstructed from the existing implementation and history. ADR-0005
records the follow-up feature, ADR-0006 the hybrid passage pipeline, ADR-0007 the
move to generated-query evaluation with query recovery and ranking metrics, and
ADR-0008 the optional local web UI that reuses the follow-up session code.

## When to write one

Write an ADR when a change:

- adds or removes a layer, external service, database, or dependency;
- changes the public CLI contract or on-disk format incompatibly;
- changes how citations are judged or how sources are selected;
- introduces concurrency, caching, or a deployment target.

Small refactors and bug fixes do not need an ADR.

## Rules

- Number sequentially: `ADR-000N-short-title.md`.
- Status is one of `Proposed`, `Accepted`, `Deprecated`, `Superseded by ADR-000N`.
- Include context, decision, consequences (positive and negative), and alternatives.
- Record facts, not aspirations. If something is planned but not built, say so.
- Never delete an ADR; add a new one that supersedes it.

## Template

```markdown
# ADR-000N: Title

- Status: Proposed
- Date: YYYY-MM-DD
- Deciders: project owner

## Context

What problem or constraint forced a choice? What exists today?

## Decision

What was decided, concretely enough to implement.

## Consequences

Positive, negative, and follow-up work.

## Alternatives considered

What else was possible, and why it was rejected.
```
