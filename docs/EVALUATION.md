# Evaluation

## 1. Purpose

`researchos/evaluation.py` measures three things on a fixed question set:

1. **Retrieval recall** — of the arXiv papers expected for a question, how many were
   retrieved?
2. **Answer coverage** (`--answers`) — of the expected papers, how many did the answer
   actually cite?
3. **Citation support** (`--answers`) — how many answer claims were judged
   `SUPPORTED` versus partial/unverified/unsupported, with claims the checker
   skipped kept in the denominator as unchecked.

It is a regression check, not a benchmark.

## 2. Golden set

`eval/questions.json` contains 18 questions. Each entry has:

| Field | Meaning |
|---|---|
| `id` | Stable slug |
| `question` | Natural-language question |
| `expected` | Bare arXiv IDs (no version) that should be relevant |
| `notes` | Why those papers are expected (optional) |
| `queries` | Fixed search phrases for reproducible retrieval (optional) |

Coverage: graph neural networks (over-smoothing methods, topology, deep-GNN limits),
transformers, retrieval-augmented generation, RLHF, PPO, DQN, vision transformers,
diffusion models, and GANs.

Fixed queries exist so retrieval scores do not depend on an LLM. `--generated-queries`
forces the LLM query path and measures end-to-end variability instead.

## 3. Metrics

- **Per question:** `retrieved` (unique papers), `found` / `expected`, `recall`,
  `missing` IDs.
- **Summary:** question count and failures, `retrieval hits` (questions with ≥1 expected
  paper), `mean recall` over completed questions.
- **With `--answers`:** answer coverage (`covered / expected`), expected papers the
  answer did not cite, claim count (judged plus unchecked), supported count,
  support rate (`supported / claims`), and the full verdict breakdown including
  unchecked.
- **Summary with `--answers`:** aggregate answer coverage, coverage hits (questions
  with at least one expected paper cited), claims, support rate, and verdicts.

A claim the checker skipped is counted as unchecked, not silently dropped. This keeps
the support rate conservative and makes checker coverage visible in the summary.

`paper_key()` strips the `/abs/` prefix and a trailing `vN`, so version changes do not
break matching.

## 4. Commands

```bash
# Retrieval only, fixed queries (fast; no LLM call and no Groq credentials when
# every selected question has fixed queries)
python -m researchos.evaluation

# Force LLM query generation
python -m researchos.evaluation --generated-queries --limit 3

# Full answer + citation check (slow, more API calls; uses generated queries)
python -m researchos.evaluation --answers --limit 3

# Change depth or pacing
python -m researchos.evaluation --per-query 8 --delay 5
```

Defaults: `--per-query 4`, `--delay 5.0`, all questions, file `eval/questions.json`.
Exit code is 0 only if every question completed without error.

## 5. Recorded baselines

### Retrieval baselines

All dates are 2026-11-30. Retrieval-only runs use fixed queries unless stated.

| Configuration | Result |
|---|---|
| 18 questions, fixed queries | 18/18 hits, mean recall **0.88**, no failures |
| 10 questions, fixed queries | 10/10 hits, mean recall **0.78** |
| 10 questions, generated queries | 6/9 hits, mean recall **0.52** (one timeout) |

Remaining misses in the 18-question set are the original GNN questions at top-4
depth: broad approaches 0.50, topology 0.50, architectures 0.50, deep-GNN limits 0.33.

### Field-query spot check (2026-12-01)

Two single live requests confirmed that explicit fields reach canonical papers that
plain topic ranking can bury:

| Query | Top result |
|---|---|
| `ti:"attention is all you need"` | `1706.03762v7` — Attention Is All You Need |
| `au:goodfellow ti:"generative adversarial networks"` | `1406.2661v1` — Generative Adversarial Networks |

These are spot checks, not golden-set scores. See TD-11 and `docs/API_SPEC.md` for the
`au:`/`ti:`/`abs:` syntax.

### First answer run (2026-12-01, 14:18 local)

First recorded **2026-12-01** with `openai/gpt-oss-120b`.

```bash
python -m researchos.evaluation --answers --limit 3
```

Configuration: first 3 golden questions, generated queries, `--per-query 4`,
`--delay 5`. Exit 0; 3 Groq 429s were retried after 25 s each.

| Metric | Value |
|---|---|
| Questions | 3 (0 failed) |
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Claims | 13 |
| Supported | 6 (**0.46**) |
| Verdicts | 6 supported, 5 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

Notes:

- These are GNN over-smoothing questions, not a cross-domain sample. The first
  question retrieved 11 papers but 0 of 6 expected papers (recall 0.00), so its 0.80
  support rate measures the answer/checker path, not retrieval quality.
- Support is checker-judged, not ground truth. Treat 0.46 as a starting point, not a
  quality target.
- Unchecked claims stay in the denominator. This run had none; a future run with a
  partial checker reply will report a lower rate rather than dropping claims.
- This first baseline predates the answer-coverage metric, so coverage is not
  recorded here. The next run reports both coverage and support.

### Answer-coverage baseline (2026-12-01, 14:26 local)

Same command and configuration as the first run, now with the coverage metric:

```bash
python -m researchos.evaluation --answers --limit 3
```

Exit 0; 3 questions, 0 failed. Model `openai/gpt-oss-120b`; two Groq 429s were
retried after 25 s each.

| Metric | Value |
|---|---|
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Answer coverage | 2/8 (**0.25**) |
| Coverage hits | 2/3 |
| Claims | 12 |
| Supported | 8 (0.67) |
| Verdicts | 8 supported, 2 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

Notes:

- This is a separate answer run, not a delta from the 14:18 run. Answer generation
  varies, so compare support only across repeated runs or controlled prompt changes.
- Question 1 retrieved 10 papers but 0 of 6 expected papers, so coverage was 0/6 while
  its support rate was 0.80. That confirms support measures the answer/checker path,
  not retrieval quality.
- Questions 2 and 3 each cited their one expected paper, giving coverage hits 2/3.
- With `--answers`, uncited expected papers are named per question (`not cited: ...`).

## 6. Caveats

1. **Small set.** 18 questions for retrieval; the answer baseline covers only the
   first 3. Treat changes as directional, not statistically meaningful.
2. **Query tuning.** Fixed queries are tuned to this set; recall on other topics
   will differ.
3. **External ranking.** arXiv relevance ranking changes over time and can bury
   canonical papers whose titles are reused (Transformer, GAN). Fixed topic queries
   mitigate this, and `au:`/`ti:` field queries now retrieve the originals; generated
   queries only benefit when the planner emits a field hint.
4. **`--answers` uses generated queries**, not fixed ones, because fixed queries apply
   only to retrieval-only runs.
5. **Credentials are mode-aware.** `GROQ_API_KEY` and `GROQ_MODEL` are required only
   for `--answers`, `--generated-queries`, or any selected question without fixed
   queries. Pure fixed-query retrieval runs without them (verified 2026-12-01).
6. **Self-judging.** The checker is an LLM, not ground truth. Support rate reflects
   checker behavior as much as answer quality.
7. **Answer coverage is citation-based.** A retrieved expected paper that the answer
   never cites counts as missing, even if the answer mentions it by name. A run can
   retrieve all expected papers and still have zero coverage.
8. **Unchecked claims are unmeasured, not supported.** They stay in the support-rate
   denominator, so a partial checker reply lowers the rate rather than disappearing.
9. **Model drift.** Generated-query and answer results depend on the model in `.env`.
   Record the model name and date with any baseline.

## 7. Adding questions

1. Add an object with a unique `id`, a real question, and bare arXiv IDs.
2. Add 2–4 fixed queries that a human has confirmed retrieve the papers at the
   default depth.
3. Run `python -m researchos.evaluation --limit N` for the new item.
4. Update the baseline table with date, configuration, and numbers.
5. Keep the test `test_golden_set_has_unique_ids_and_fixed_queries` passing.

## 8. Cost and runtime

- Retrieval-only with fixed queries: one arXiv request per query, 5 s apart.
  Eighteen questions × ~3 queries ≈ several minutes; no LLM tokens.
- `--generated-queries`: adds one LLM call per question.
- `--answers`: adds a query-planning, answer, and checker call per question, plus
  PDFs when `--full-text` is used. On a free tier, use `--limit`.
- Evaluation logs go to a temporary directory and are deleted; use `--log` on a normal
  `--ask` run to keep a record.
