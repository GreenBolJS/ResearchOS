# ADR-0005: Follow-up sessions reuse loaded sources

- Status: Accepted
- Date: 2026-11-30
- Deciders: project owner

## Context

`--ask` originally answered one question per process and exited. Users naturally ask
follow-ups ("what about residual connections?"), and re-running the whole pipeline
would repeat three arXiv searches, PDF downloads, and query planning, while possibly
retrieving a different source set. The project notes identified interactive
follow-ups as the highest-value next step once retrieval became repeatable.

## Decision

Add a session abstraction and an interactive loop:

- `ResearchSession` holds the initial question, generated queries, all retrieved
  papers, excerpts, and a history of previous turns.
- `research_session()` runs the initial pipeline once and returns
  `(AnswerTurn, session)`; `research()` remains the one-shot wrapper and preserves its
  signature.
- `answer_question(session, question, ...)` answers from the existing papers and
  excerpts only. It does **not** search arXiv, download PDFs, or add sources.
- The answer prompt receives the last two `(question, answer)` pairs, with citation
  markers stripped from prior answers.
- `--follow-up` (requires `--ask`) runs a stdin loop: empty line, `exit`, `quit`,
  EOF, or Ctrl-C (at the prompt or during an answer) ends it. Each turn is
  renumbered, checked, annotated, printed with its own numbered sources, and logged
  separately when `--log` is set.

## Consequences

Positive:

- Fast, cheap follow-ups: no search or ingestion.
- Answers stay grounded in the same evidence set, making comparisons coherent.
- History gives the model conversational context without replaying old citations.

Negative:

- New topics are not covered; the prompt must say the sources do not address them.
- Citation numbers are per-turn, so the same paper changes number between turns
  (KI-20).
- Follow-up run logs deliberately store session-wide `queries`/`papers` because no
  retrieval occurs per turn; `cited` and verdicts stay turn-specific. This is locked
  by a test so log consumers can rely on it (ADR-0005; KI-14).
- History is capped at two turns; earlier context is dropped.
- `--full-text` excerpts are loaded once for the first question and never refreshed
  for follow-ups.

## Alternatives considered

- **Re-run the full pipeline per follow-up.** Rejected: slow, costly, and changes the
  evidence set mid-conversation.
- **Re-search but merge new papers into the session.** Plausible later; it complicates
  numbering, deduplication, and logging. Would need a superseding ADR.
- **Stateless follow-up via a conversation transcript only.** Rejected: the model
  would lose the source set or need it resent in full each turn.
