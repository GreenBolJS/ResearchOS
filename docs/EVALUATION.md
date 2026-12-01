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

Retrieval-only runs use fixed queries unless stated. The 2026-11-30 rows are fixed-query
runs; the generated-query runs are dated separately below.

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

### Cross-domain answer baseline (2026-12-01, 14:38 local)

```bash
python -m researchos.evaluation --file data/eval-cross-domain.json --answers
```

Configuration: 4 questions (transformer, RAG, RLHF, diffusion), generated queries,
`--per-query 4`, `--delay 5`. Exit 0; 4 questions, 0 failed. Model
`openai/gpt-oss-120b`; five Groq 429s were retried after 25 s each.

| Metric | Value |
|---|---|
| Retrieval hits | 1/4 |
| Mean recall | 0.25 |
| Answer coverage | 1/4 (**0.25**) |
| Coverage hits | 1/4 |
| Claims | 20 |
| Supported | 12 (0.60) |
| Verdicts | 12 supported, 2 partial, 0 unverified, 1 unsupported, 5 unchecked |

| Question | Retrieval | Coverage | Claims | Supported |
|---|---|---|---|---|
| transformer-architecture | 0/1 | 0/1 | 4 | 3 (0.75) |
| retrieval-augmented-generation | 0/1 | 0/1 | 5 | 0 (0.00) |
| rlhf-alignment | 0/1 | 0/1 | 6 | 6 (1.00) |
| diffusion-models | 1/1 | 1/1 | 5 | 3 (0.60) |

Notes:

- The RAG question's 0.00 support rate is a **checker failure**, not answer quality:
  Groq returned an empty reply, so all 5 claims were unchecked and stayed in the
  denominator. Empty replies are now retried before giving up; this run predates that
  change.
- Retrieval is the bottleneck: three of four expected papers were never retrieved, so
  coverage could not exceed 1/4 regardless of answer quality. High support on the RLHF
  question (6/6) measures the answer/checker path, not retrieval.
- The one successful retrieval and citation was diffusion, whose generated query
  matched a fixed query exactly.
- Fixed-query retrieval on the same 4 questions scores 4/4 hits and mean recall 1.00
  (below). The gap is generated-query wording, not retrieval depth.

### Retrieval-depth check (2026-12-01, 14:44–14:45 local)

```bash
GROQ_API_KEY= GROQ_MODEL= python -m researchos.evaluation \
  --file data/eval-cross-domain.json --per-query 4 --delay 5
GROQ_API_KEY= GROQ_MODEL= python -m researchos.evaluation \
  --file data/eval-cross-domain.json --per-query 8 --delay 5
```

Fixed queries, 4 questions, exit 0 for both runs, no Groq credentials.

| Depth | Papers retrieved per question | Hits | Mean recall |
|---|---:|---:|---:|
| 4 | 10–12 | 4/4 | 1.00 |
| 8 | 21–24 | 4/4 | 1.00 |

Decision: keep the default `--per-query 4`. Depth 8 adds no recall on this subset and
roughly doubles the papers sent to the answer prompt. TD-12 closed.

### Generated-query retrieval baseline (2026-12-01, 17:19–17:22 local)

```bash
python -m researchos.evaluation --file data/eval-cross-domain.json --generated-queries
```

Configuration: 4 cross-domain questions, generated queries, `--per-query 4`,
`--delay 5`. Exit 0; 0 failed; no retries. Model `openai/gpt-oss-120b`.

| Metric | Before the planner rewrite | After |
|---|---|---|
| Retrieval hits | 1/4 | **4/4** |
| Mean recall | 0.25 | **1.00** |

| Question | Field query the planner emitted | Retrieval |
|---|---|---|
| transformer-architecture | `ti:"Attention Is All You Need"` | 1/1 |
| retrieval-augmented-generation | `ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"` | 1/1 |
| rlhf-alignment | `ti:"Training language models to follow instructions with human feedback"` | 1/1 |
| diffusion-models | `ti:"Denoising Diffusion Probabilistic Models"` | 1/1 |

What changed: the prompt now asks for one broad topic phrase, one phrase naming the
specific task or mechanism, and — for a landmark paper the model recognizes — a `ti:`
query with the complete title plus a distinctive term. Partial titles were the failure:
`ti:"retrieval-augmented generation"` matches many newer papers and did not put
`2005.11401` in the top results, while the complete title did.

Earlier readings while the prompt was being edited (no log kept) were 0/4 with
topic-only spellings and 3/4 once exact titles appeared, with RAG still at 0/1 for the
partial title. These are successive samples of the same prompt being edited, not a
controlled A/B, and one 4-question sample is directional evidence only. TD-13 closed.

### Full-set generated-query baseline (2026-12-01, finished 17:33 local)

```bash
python -m researchos.evaluation --generated-queries
```

Configuration: all 18 golden questions, generated queries, `--per-query 4`,
`--delay 5`. Exit 0; 0 of 18 failed; 54 arXiv searches with no retries in the log.
Model `openai/gpt-oss-120b`. TD-26.

| Metric | Generated queries | Fixed queries (2026-11-30) |
|---|---|---|
| Retrieval hits | **13/18** | 18/18 |
| Mean recall | **0.65** | 0.88 |
| Failed questions | 0 | 0 |

Per question:

| # | id | found/expected | recall | Emitted field query | Outcome |
|---|---|---|---|---|---|
| 1 | over-smoothing-approaches | 0/6 | 0.00 | `ti:"PairNorm: Tackling Oversmoothing in GNNs"` | title is real (`1909.12223`) but outside the six expected; one field query cannot cover six methods |
| 2 | residual-connections | 1/1 | 1.00 | `ti:"DeepGCN: Going Deeper with Graph Convolutional Networks"` | hit anyway; the plain phrases carried it |
| 3 | deep-supervision | 1/1 | 1.00 | `ti:"Understanding the Limitations of Graph Neural Networks"` | hit |
| 4 | topology | 1/2 | 0.50 | `ti:"On the Over-smoothing Problem of Graph Neural Networks"` | partial; two expected papers |
| 5 | gradient-regularization | 1/1 | 1.00 | `ti:"Reducing over-smoothing ... with gradient regularization"` | hit |
| 6 | dropnode | 1/1 | 1.00 | `ti:"DropNode: A Simple Regularization Method for Graph Neural Networks"` | hit |
| 7 | anderson-localization | 1/1 | 1.00 | `ti:"Anderson Localization Perspective on Over-smoothing"` | hit |
| 8 | gnn-architectures | 1/4 | 0.25 | `ti:"Semi-supervised classification with graph convolutional networks"` | only GCN of four architectures targeted |
| 9 | graph-attention | 1/1 | 1.00 | `ti:"Graph Attention Networks"` | hit |
| 10 | deep-gnn-limits | 0/3 | 0.00 | `ti:"On the Expressive Power of Graph Neural Networks"` | generic title; returns expressiveness papers, none expected |
| 11 | transformer-architecture | 1/1 | 1.00 | `ti:"attention is all you need"` | hit |
| 12 | retrieval-augmented-generation | 1/1 | 1.00 | `ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"` | hit |
| 13 | rlhf-alignment | 0/1 | 0.00 | `ti:"Deep Reinforcement Learning from Human Preferences"` | correct title of a *different* RLHF landmark; the expected InstructGPT paper was never targeted |
| 14 | proximal-policy-optimization | 1/1 | 1.00 | `ti:"Proximal Policy Optimization Algorithms"` | hit |
| 15 | deep-q-networks | 1/1 | 1.00 | `ti:"Playing Atari with Deep Reinforcement Learning"` | hit |
| 16 | vision-transformers | 0/1 | 0.00 | `ti:"An Image is Worth 16x16 Pixels"` | misremembered: the real title ends `Words` |
| 17 | diffusion-models | 1/1 | 1.00 | `ti:"Denoising Diffusion Probabilistic Models"` | hit |
| 18 | generative-adversarial-networks | 0/1 | 0.00 | `ti:"Generative Adversarial Nets"` | misremembered: the arXiv title is `Networks` |

Proximity checks run after the evaluation (single live requests, spaced 3 s apart) to
test the misremembered-title explanation rather than assume it:

| Emitted query | Result | Control query | Result |
|---|---|---|---|
| `ti:"An Image is Worth 16x16 Pixels"` | 0 papers | `ti:"An Image is Worth 16x16 Words"` | `2010.11929` returned (2nd of 3) |
| `ti:"Generative Adversarial Nets"` | `1406.2661` absent; unrelated "…Nets" papers | `ti:"Generative Adversarial Networks"` | `1406.2661` first |
| `ti:"PairNorm: Tackling Oversmoothing in GNNs"` | `1909.12223` | expected `1909.03211` is "Measuring and Relieving the Over-smoothing Problem … from the Topological View" | |
| `ti:"On the Expressiveness of Graph Neural Networks"` | no expected paper | — | |

What this shows:

1. **The 4/4 does not generalize.** On the full set, generated queries score 13/18 hits
   and mean recall 0.65 against 18/18 and 0.88 for fixed queries. The cross-domain
   subset is four questions whose landmark titles the model happens to know exactly.
2. **Multi-paper questions are the structural gap.** All four questions expecting 2–6
   papers came out partial or empty (0/6, 1/2, 1/4, 0/3) because the planner emits
   exactly one `ti:` clause. The 14 single-paper questions scored 11 hits.
3. **A near-miss title is worse than a vague one** — it returns zero papers. Two of 18
   questions lost their retrieval to one wrong word (`Pixels` for `Words`, `Nets` for
   `Networks`), and the prompt's "use a plain phrase when unsure" instruction did not
   prevent either. One question (2) emitted a wrong title too but still hit, because its
   plain phrases were strong enough.
4. **The RLHF miss is a landmark disagreement, not a title error.**
   `ti:"Deep Reinforcement Learning from Human Preferences"` (Christiano et al.) is a
   genuine RLHF landmark, but the golden set expects InstructGPT. The 4-question
   cross-domain run emitted the InstructGPT title for the same question, so the
   planner's landmark choice varies between identical runs.

Follow-up work is TD-27 (recover the query slot when a field query returns nothing) and
TD-28 (allow several field queries for multi-paper questions). Neither is implemented.

## 6. Caveats

1. **Small set.** 18 questions for retrieval; the answer baselines cover the first 3
   GNN questions and a separate 4-question cross-domain subset. Treat changes as
   directional, not statistically meaningful.
2. **Query tuning.** Fixed queries are tuned to this set; recall on other topics
   will differ.
3. **External ranking.** arXiv relevance ranking changes over time and can bury
   canonical papers whose titles are reused (Transformer, GAN). Fixed topic queries
   mitigate this, and complete-title `ti:` field queries retrieve the originals. Since
   the 2026-12-01 planner rewrite, generated queries score 4/4 retrieval hits on the
   cross-domain subset, matching fixed queries; the earlier 1/4 result was query wording,
   not ranking depth. On all 18 questions they score 13/18 (0.65) against 18/18 (0.88),
   because a field query covers only one paper and a misremembered title returns nothing.
   A landmark title the model does not know falls back to plain phrases, which can miss.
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
   Empty checker replies are retried before giving up; the cross-domain baseline
   predates that retry and includes one such failure.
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
