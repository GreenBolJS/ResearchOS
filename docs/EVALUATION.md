# Evaluation

## 1. Purpose

`researchos/evaluation.py` measures the path a user actually runs:

1. **Retrieval** — the LLM plans arXiv queries, the client gathers papers, and the
   evaluator compares the ranked pool with the expected arXiv IDs.
2. **Ranking** — recall@k, MRR@k, and nDCG@k inside a fixed retrieval budget, so a
   paper found at rank 20 does not score like one found at rank 1.
3. **Answer coverage** (`--answers`) — of the expected papers, how many the answer
   actually cited.
4. **Citation support** (`--answers`) — how many claims were judged `SUPPORTED`
   versus partial/unverified/unsupported, with claims the checker skipped kept in the
   denominator as unchecked.

It is a regression check, not a benchmark.

## 2. Golden sets

### Development set: `eval/questions.json`

18 questions covering graph neural networks (over-smoothing methods, topology,
deep-GNN limits, architectures), transformers, retrieval-augmented generation, RLHF,
PPO, DQN, vision transformers, diffusion models, and GANs.

Each entry has `id`, `question`, `expected` (bare arXiv IDs), and optional `notes`.
The shipped entries intentionally do **not** contain `queries`. Generated queries are
the measured path; a stored query list can still be loaded from a custom file and used
with `--fixed-queries` for an offline diagnostic.

### Held-out set: `eval/heldout.json`

Eight questions that were not used to tune the planner or the recovery rules: LoRA,
chain-of-thought, CLIP, batch normalization, dropout, Whisper, BERT, and GPT-3. Run it
with `--file` and report it separately. Do not tune against it.

### Why the old fixed queries were removed

The previous default read human-authored queries from `eval/questions.json`. Those
queries had been tuned against the expected papers, so the headline 18/18 hits and
0.88 recall measured authored strings, not the planner. The planner prompt also named
golden-set titles as examples. Both were removed in ADR-0007. Historical fixed-query
numbers are kept below only as diagnostic history.

## 3. Metrics

- **Pooled recall** — expected papers found anywhere in the deduplicated pool.
- **recall@k** — expected papers found in the first `k` ranked results. `k` is
  `--top-k` (default 10; `0` means no budget).
- **MRR@k** — reciprocal rank of the first expected paper in the budget, or 0.
- **nDCG@k** — binary-relevance nDCG over the budget.
- **Retrieval hit** — a question with at least one expected paper in the pool;
  `retrieval hits@k` requires it in the budget.
- **Answer coverage** (`--answers`) — expected papers the answer cited.
- **Support rate** (`--answers`) — `supported / claims`, where claims include
  unchecked claims.

Precision is deliberately not reported. The expected lists do not label every relevant
paper in arXiv, so an unlabelled result is unjudged, not irrelevant. A precision score
would punish valid papers outside the list.

`paper_key()` strips the `/abs/` prefix and a trailing `vN`, so version changes do not
break matching.

## 4. Commands

```bash
# Default: LLM-generated queries. Requires GROQ_API_KEY and GROQ_MODEL.
python -m researchos.evaluation

# Held-out generalization check (report separately).
python -m researchos.evaluation --file eval/heldout.json

# Full answer and citation check (slow, more API calls).
python -m researchos.evaluation --answers --limit 3

# Change depth, pacing, or the ranking budget.
python -m researchos.evaluation --per-query 4 --delay 5 --top-k 10

# Offline diagnostic for a custom file that stores its own queries.
python -m researchos.evaluation --file custom.json --fixed-queries
```

Defaults: generated queries, `--per-query 4`, `--delay 5.0`, `--top-k 10`, all
questions, file `eval/questions.json`. Exit code is 0 only if every question completed
without error. `--fixed-queries` and `--generated-queries` are mutually exclusive;
`--generated-queries` is a deprecated no-op because generated queries are now the
default.

## 5. Live baselines

### Fixed-query diagnostic (2026-11-30, historical)

```bash
python -m researchos.evaluation
```

At the time this used the stored fixed queries. Result: 18/18 hits, mean recall 0.88,
no failures. This number is **not** comparable to current runs: the query strings were
tuned to the expected papers, and the harness has since moved to generated queries and
budgeted metrics.

### Generated-query baseline (2026-12-01, pre-recovery)

```bash
python -m researchos.evaluation --generated-queries
```

18 questions, generated queries, `--per-query 4`, `--delay 5`, model
`openai/gpt-oss-120b`. Result: **13/18 hits, mean recall 0.65**. The four
multi-paper questions scored 0/6, 1/2, 1/4, and 0/3 because the planner emitted one
`ti:` clause, and three single-paper questions lost retrieval to a near-miss title
(`Pixels` for `Words`, `Nets` for `Networks`, and a different RLHF landmark).

This is the "before" sample for the recovery and multi-query changes. It predates the
new recall@k/MRR/nDCG metrics, so only pooled recall is recorded.

### 2026-12-02 live attempt: arXiv HTTP 403

```bash
python -m researchos.evaluation
```

Every arXiv request returned `403 Forbidden` from `export.arxiv.org`; the summary was
`questions: 18 (18 failed)`, so no retrieval score exists for 2026-12-02. The block is
IP-level (the main site and PDF downloads still respond; the API path is denied), not a
rate-limit response. `ArxivBlockedError` now reports it as an explicit failure and the
client does not retry it. Re-run the command when arXiv restores API access.

The planner itself was checked live on the same date with Groq (see
`HANDOFF.md`): the LLM returned 4–5 queries per question, including multiple `ti:`
queries for multi-paper questions and no fixed-query fallback. Retrieval scoring is
pending the API block.

### Cross-domain generated-query sample (2026-12-01, historical)

Four questions (transformer, RAG, RLHF, diffusion) scored 4/4 hits and mean recall
1.00 after the planner learned to emit complete titles. This sample is why the
generated path looked healthy, but it did not generalize: the full 18-question run
scored 13/18. It is kept as a reminder that a small, landmark-heavy subset is
directional only.

### Answer-coverage baselines (2026-12-01, historical)

Three GNN questions: retrieval hits 2/3, answer coverage 2/8 (0.25), 12 claims,
8 supported (0.67), 0 unchecked.

Four cross-domain questions: retrieval hits 1/4, answer coverage 1/4 (0.25), 20 claims,
12 supported (0.60), 5 unchecked from one empty checker reply. The empty-reply retry
was added after this run.

These baselines predate generated-query recovery and the new ranking metrics. They
measure the answer/checker path as much as retrieval; for example, one question had a
0.80 support rate with 0/6 expected papers.

## 6. Caveats

1. **Small sets.** 18 dev questions and 8 held-out questions. Treat changes as
   directional, not statistically meaningful. Generated queries vary between runs.
2. **Generated-query variance.** The planner runs at temperature 0.2 and can choose a
   different landmark for the same question. Record the model, date, and full query
   list with every baseline.
3. **Incomplete relevance labels.** Expected IDs are a sample of relevant papers, not
   an exhaustive qrel set. Recall is a lower bound; precision is not meaningful.
4. **Budget matters.** A paper at rank 1 and a paper at rank 20 both count for pooled
   recall. Use recall@k/MRR/nDCG to compare ranking changes.
5. **Query recovery is not free.** A relaxed OR search can add noise. The per-question
   query list and missing IDs are printed so a bad relaxation is visible.
6. **`--answers` uses generated queries**, even if a custom file has fixed queries.
7. **Self-judging.** The citation checker is an LLM, not ground truth.
8. **Answer coverage is citation-based.** A retrieved expected paper the answer never
   cites counts as missing.
9. **Unchecked claims are unmeasured, not supported.** They stay in the denominator.
10. **Model drift.** Results depend on `GROQ_MODEL` in `.env`.
11. **arXiv blocks are explicit failures.** A 403 is an IP-level robot block; it is
    not retried and not reported as a zero score.

## 7. Adding questions

1. Add an object with a unique `id`, a real question, and bare arXiv IDs.
2. Do **not** add tuned `queries` to the shipped dev set. If you need an offline
   diagnostic, keep the query list in a separate custom file and pass `--fixed-queries`.
3. Run `python -m researchos.evaluation --limit N` for the new item.
4. Update the baseline table with date, model, configuration, and numbers.
5. Keep `test_golden_set_has_unique_ids_and_no_tuned_queries` passing.

## 8. Cost and runtime

- Retrieval with generated queries: one LLM call per question, then up to five arXiv
  requests plus recovery requests, paced by `--delay` (5 s in evaluation). A full
  18-question run takes several minutes and no longer needs fixed-query fallbacks.
- `--answers` adds answer and checker calls per question, plus PDFs with `--full-text`.
  On a free tier, use `--limit`.
- Evaluation logs go to a temporary directory and are deleted; use `--log` on a normal
  `--ask` run to keep a record.
