# ADR-0007 — Evaluate the generated-query path, with recovery and budgeted metrics

- Status: Accepted
- Date: 2026-12-02

## Context

The retrieval evaluation had two sources of inflated scores:

1. **The headline path was not the product path.** `eval/questions.json` stored
   human-authored `queries` for every question and `python -m researchos.evaluation`
   used them by default. Those queries had been tuned against the expected papers, so
   the recorded 18/18 hits and 0.88 mean recall measured authored queries, not the LLM
   planner that `--ask` actually runs. The generated-query path was opt-in via
   `--generated-queries` and scored 13/18 hits and 0.65 on the last recorded run.
2. **The planner prompt contained evaluation answers.** The prompt named
   `ti:"attention is all you need"` and `ti:"retrieval-augmented generation"` as
   examples, and used transformer / over-smoothing phrasing. Those are golden-set
   topics, so the evaluation rewarded prompt leakage.

The metric also gave credit for an expected paper anywhere in the pooled results and
did not model a retrieval budget. A question could retrieve twenty papers, place the
expected paper last, and still score the same recall as one that ranked it first.

## Decision

1. **Generated queries are the default and the headline score.** The shipped
   `eval/questions.json` no longer stores `queries`. `--fixed-queries` remains as an
   explicit offline diagnostic for custom question files; it is not a score for the
   generated-query system. `--generated-queries` is retained as a deprecated no-op for
   command-line compatibility.
2. **Remove evaluation-specific examples from the planner prompt.** The prompt keeps
   the format rules and the complete-title guidance but uses domain-neutral examples.
3. **Recover failed queries in code, not by hardcoding.** Add an `any_words` (OR)
   match mode to the arXiv client. When a query returns nothing, or a `ti:` query
   returns only weak title matches, search the relaxed content words, rank the
   candidates by title/abstract coverage of the original query, and use the best
   results. This addresses misremembered titles and unfriendly plurals.
4. **Plan up to five queries and allow several landmark titles.** Questions that ask
   for several papers, methods, or architectures may use up to three `ti:` queries
   plus at least one broad plain phrase.
5. **Measure ranking, not only set membership.** Report pooled recall plus recall@k,
   MRR@k, and nDCG@k at a fixed retrieval budget (`--top-k`, default 10). Precision is
   deliberately not reported: the golden set does not label every relevant paper, so
   an unlabelled result is unjudged, not irrelevant.
6. **Add a disjoint held-out set.** `eval/heldout.json` contains eight questions that
   were not used for prompt or recovery tuning. It is run with `--file` and should be
   reported separately, not merged into the dev score.

## Consequences

- Retrieval evaluation now requires `GROQ_API_KEY` and `GROQ_MODEL` by default.
  Credential-free runs use `--fixed-queries` with a custom file.
- A question can issue up to five searches plus recovery searches. `gather_papers`
  paces every request, including recovery, by `--delay`.
- Query recovery trades precision for recall on weak title queries. The relaxed
  candidates are ranked by coverage, but a bad relaxation can still add noise; the
  per-question queries and missing IDs are printed so this is visible.
- Scores will probably drop relative to the old fixed-query numbers. That is the
  intended outcome: the old number was not comparable to the product path.
- A 403 from arXiv is an IP-level robot block. It is raised as
  `ArxivBlockedError`, not retried, and reported as a failed question rather than a
  zero score.

## Alternatives considered

- **Keep fixed queries as the headline.** Rejected: it measures tuned strings, not
  the planner.
- **LLM relevance judge instead of expected IDs.** More realistic for broad
  questions, but adds a second model, cost, and judge variance. Deferred.
- **Report precision.** Rejected: the pool is not exhaustively judged, so precision
  would punish valid papers that are simply not in the expected list.
- **Scrape the arXiv website search when the API is blocked.** Rejected: arXiv asks
  programmatic clients to use `export.arxiv.org`; switching endpoints would bypass
  that guidance. The evaluation reports the block instead.
