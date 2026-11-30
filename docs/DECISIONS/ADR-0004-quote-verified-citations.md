# ADR-0004: Code-verified citation quotes

- Status: Accepted
- Date: 2026-11-30
- Deciders: project owner

## Context

Early `--ask` answers cited sources that did not support the attached claim: a graph
attention paper cited for over-smoothing, an AGNN citation attached to a residual
connection claim, and claims stretched beyond a paper's domain. Asking the same LLM to
check its own answer helped but was unreliable in both directions: lenient on
multi-citation lines and harsh on non-verbatim quotes.

A purely LLM-based checker cannot be trusted, and a purely string-based checker cannot
judge entailment. The project needed a mechanism that makes fabricated quotes visible
without pretending to prove claims.

## Decision

Use a two-stage check (implemented in `agents/research_agent.py` and the pure
functions in `agents/citations.py`):

1. **LLM stage:** for each cited claim line, a checker returns
   `n|SUPPORTED|PARTIAL|UNSUPPORTED|[src] "quote" ; ...`, requiring one verbatim quote
   per cited source.
2. **Code stage:** `quote_in_text()` verifies each quote appears in that source's
   title, abstract, or full-text excerpts after normalization (lowercase, dash and
   curly-quote unification, whitespace collapse). Quotes under 4 words are rejected;
   `...` splits a quote into fragments that must all appear.
3. **Verdict rules, applied in order:**
   - checker `UNSUPPORTED` → `UNSUPPORTED`;
   - no cited source has a verified quote → `UNVERIFIED`;
   - some cited sources lack a verified quote → `PARTIAL`;
   - otherwise the checker's verdict stands.

Answers are renumbered by first appearance before checking, and only cited papers are
sent to the checker. If the checker call fails, the answer is shown with a warning.

## Consequences

Positive:

- A fabricated or misattributed quote becomes `UNVERIFIED` instead of "supported".
- Partial support is visible per source, not hidden behind one verdict.
- The rules are pure functions and cheap to test (24 tests in `test_citations.py`).
- `--show-evidence` exposes exactly what was verified.

Negative:

- Verification proves the text exists, not that it entails the claim (KI-02).
- The checker remains an LLM with its own errors (KI-03).
- Non-verbatim but correct quotes are rejected, producing false `UNVERIFIED` results.
- Extra LLM call per answer increases latency and free-tier usage.

## Alternatives considered

- **Trust the answer LLM's citations.** Rejected: observed fabricated attributions.
- **LLM-only checker.** Rejected: unverifiable and inconsistent; the project already
  saw a silent no-op while 83 tests passed.
- **Strict NLI/entailment model.** Not adopted: adds a model dependency and still needs
  calibration; no offline evaluation set for entailment.
- **Model-judged scope flag (NARROW).** Tried and removed: noisy and inconsistent
  (4 of 6 lines flagged). Scope is now stated in the answer item itself.
