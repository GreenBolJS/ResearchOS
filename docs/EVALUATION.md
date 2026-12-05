# Evaluation

## 1. Purpose

`researchos/evaluation.py` measures the path a user actually runs:

1. **Retrieval** — the LLM plans arXiv queries, the client gathers papers, and the
   evaluator compares the ranked pool with the expected arXiv IDs.
2. **Ranking** — recall@k, MRR@k, and nDCG@k inside a fixed retrieval budget, so a
   paper found at rank 20 does not score like one found at rank 1.
3. **Judged relevance** (`--judge`) — an LLM grades every retrieved paper against the
   question, producing precision and precision@k for the actual pool.
4. **Answer coverage** (`--answers`) — of the expected papers, how many the answer
   actually cited.
5. **Citation support** (`--answers`) — how many claims were judged `SUPPORTED`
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
- **Judged precision** (`--judge`) — the LLM grades every retrieved paper as relevant
  or not to the question; precision is the relevant fraction over all graded papers,
  and precision@k restricts it to the ranking budget. Papers the judge skipped are
  excluded from the denominator and reported as unjudged.

Golden-set precision is not reported by default. The expected lists do not label every
relevant paper in arXiv, so an unlabelled result is unjudged, not irrelevant; computing
precision from the golden list would punish valid papers outside it. `--judge` is the
explicit opt-in that supplies relevance labels for the retrieved pool.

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

# Ask the LLM to grade retrieved-paper relevance, and save a JSON run record.
python -m researchos.evaluation --judge --output data/evals/dev.json

# Print every retrieved title/URL for a diagnosis run.
python -m researchos.evaluation --limit 1 --show-papers

# Offline diagnostic for a custom file that stores its own queries.
python -m researchos.evaluation --file custom.json --fixed-queries
```

Defaults: generated queries, `--per-query 4`, `--delay 5.0`, `--top-k 10`, all
questions, file `eval/questions.json`. Exit code is 0 only if every question completed
without error. `--fixed-queries` and `--generated-queries` are mutually exclusive;
`--generated-queries` is a deprecated no-op because generated queries are now the
default. Run records under `data/` are local and gitignored; the tables and verbatim
queries in this file are the durable record.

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
queries for multi-paper questions and no fixed-query fallback.

### 2026-12-04: API access restored

`export.arxiv.org/api/query` returned HTTP 200 with valid Atom XML on 2026-12-04, and a
live web question retrieved 17 papers. That was a product smoke check, not a scored
evaluation; the generated-query score was recorded the next day (2026-12-05, below).

### 2026-12-05: generated-query run, dev set (scored)

```bash
venv/bin/python -u -m researchos.evaluation --delay 15
```

18 questions, **LLM-generated queries** (the default; no fixed or hand-written
queries), `--per-query 4`, `--delay 15`, model `openai/gpt-oss-120b`. Summary:
**18 questions (1 failed), retrieval hits 12/17, mean recall 0.65, hits@10 9/17,
mean recall@10 0.50, MRR@10 0.14, nDCG@10 0.21.** The one failure was a Groq read
timeout while planning `deep-q-networks`, not an arXiv error, so that question is
excluded from the denominator. Retried separately, `deep-q-networks` found its
expected paper at rank 1, giving a complete **13/18 hits, mean recall 0.67, hits@10
10/18, mean recall@10 0.53, MRR@10 0.19, nDCG@10 0.25**.

| # | Question | Retrieved | Expected | Found | Recall |
|---|---|---|---|---|---|
| 1 | over-smoothing-approaches | 13 | 6 | 0 | 0.00 |
| 2 | residual-connections | 15 | 1 | 0 | 0.00 |
| 3 | deep-supervision | 16 | 1 | 1 | 1.00 |
| 4 | topology | 14 | 2 | 1 | 0.50 |
| 5 | gradient-regularization | 14 | 1 | 1 | 1.00 |
| 6 | dropnode | 11 | 1 | 1 | 1.00 |
| 7 | anderson-localization | 10 | 1 | 1 | 1.00 |
| 8 | gnn-architectures | 17 | 4 | 2 | 0.50 |
| 9 | graph-attention | 13 | 1 | 1 | 1.00 |
| 10 | deep-gnn-limits | 16 | 3 | 0 | 0.00 |
| 11 | transformer-architecture | 20 | 1 | 1 | 1.00 |
| 12 | retrieval-augmented-generation | 13 | 1 | 1 | 1.00 |
| 13 | rlhf-alignment | 13 | 1 | 0 | 0.00 |
| 14 | proximal-policy-optimization | 16 | 1 | 1 | 1.00 |
| 15 | deep-q-networks | — | 1 | — | error (Groq timeout); retry found it at rank 1 |
| 16 | vision-transformers | 13 | 1 | 1 | 1.00 |
| 17 | diffusion-models | 14 | 1 | 1 | 1.00 |
| 18 | generative-adversarial-networks | 20 | 1 | 0 | 0.00 |

Pooled recall matches the 2026-12-01 baseline (0.65) and hits are slightly lower
(12/17 vs 13/18); this run is the first with recall@k/MRR/nDCG recorded. The loss is
still concentrated in the multi-paper questions: `over-smoothing-approaches` 0/6,
`deep-gnn-limits` 0/3, `gnn-architectures` 2/4, `topology` 1/2. A previous attempt at
`--delay 5` was stopped at 8/18 after arXiv returned `429 Rate exceeded.` on the
complex generated queries; `--delay 15` completed without a 429.

The planner wrote these queries (verbatim; `deep-q-networks` failed before planning):

```text
over-smoothing-approaches: graph neural network oversmoothing | oversmoothing mitigation techniques in GNNs | ti:"PairNorm: Tackling Oversmoothing in Graph Neural Networks" | ti:"DropEdge: Towards Deep Graph Convolutional Networks"
residual-connections: graph neural network over-smoothing | residual connections graph neural networks | deep graph neural networks residual | ti:"DeepGCN: Going Deeper with Graph Convolutional Networks" | ti:"On the Over-smoothing Problem in Graph Neural Networks"
deep-supervision: graph neural networks over-smoothing | deep supervision graph neural networks | over-smoothing mitigation deep supervision | ti:"Deep Supervision for Graph Neural Networks" | ti:"Understanding the over-smoothing problem in graph neural networks"
topology: graph topology over-smoothing | graph neural networks over-smoothing analysis | ti:"On the Over-smoothing Problem in Graph Neural Networks" | ti:"Understanding the Limitations of Graph Neural Networks: Over-smoothing and Over-squashing" | graph convolutional network topology effect
gradient-regularization: graph neural networks regularization | gradient regularization over-smoothing | ti:"Understanding the over-smoothing problem in graph neural networks" | smoothness penalty graph convolutional networks
dropnode: graph neural network over-smoothing | DropNode regularization for GNNs | node dropout mitigates over-smoothing | ti:"DropNode: A Simple Regularization Method for Graph Neural Networks"
anderson-localization: graph neural network over-smoothing | Anderson localization in graph neural networks | over-smoothing explained by Anderson localization | spectral graph convolution localization phenomenon
gnn-architectures: graph neural network architectures | graph convolutional network | graph attention network | ti:"Semi-Supervised Classification with Graph Convolutional Networks" | ti:"Graph Attention Networks"
graph-attention: graph attention networks | neighbor aggregation attention mechanism | graph attention network message passing | ti:"Graph Attention Networks"
deep-gnn-limits: graph neural networks depth | deep graph neural networks over-smoothing | graph neural network vanishing gradients | ti:"On the Limitations of Deep Graph Neural Networks"
transformer-architecture: transformer architecture overview | self-attention mechanism in transformers | ti:"Attention Is All You Need" | self-attention importance for sequence modeling | transformer models and self-attention
retrieval-augmented-generation: retrieval augmented generation | search augmented language model | knowledge retrieval language model | ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" | ti:"REALM: Retrieval-Augmented Language Model Pre-Training"
rlhf-alignment: reinforcement learning from human feedback language models | language model alignment with human feedback | ti:"Training language models to follow instructions with human feedback" | ti:"Deep Reinforcement Learning from Human Preferences" | human preference reinforcement learning alignment
proximal-policy-optimization: proximal policy optimization | clipped surrogate objective | ti:"Proximal Policy Optimization Algorithms" | policy gradient stability
vision-transformers: vision transformer image processing | self-attention image encoding | vision transformer patch embedding | ti:"An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale"
diffusion-models: denoising diffusion image generation | denoising diffusion probabilistic models | reverse diffusion process image synthesis | ti:"Denoising Diffusion Probabilistic Models"
generative-adversarial-networks: generative adversarial networks training | adversarial training generator discriminator | minimax game GAN training | ti:"Generative Adversarial Nets" | alternating gradient updates GAN
```

### 2026-12-05: generated-query run, held-out set (scored)

```bash
venv/bin/python -u -m researchos.evaluation --file eval/heldout.json --delay 15
```

8 cross-domain questions, **LLM-generated queries** (the default), `--per-query 4`,
`--delay 15`, model `openai/gpt-oss-120b`. Summary: **8 questions (1 failed), retrieval
hits 6/7, mean recall 0.86, hits@10 5/7, mean recall@10 0.71, MRR@10 0.26, nDCG@10
0.36.** The failure was a Groq connection reset while planning `bert`, not an arXiv
error. No `429` and no arXiv timeout occurred. Retried separately, `bert` found its
expected paper outside the top 10, so the complete 8-question set scores **7/8 hits,
mean recall 0.88, hits@10 5/8, mean recall@10 0.63, MRR@10 0.23, nDCG@10 0.32**.

| # | Question | Retrieved | Expected | Found | Recall | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| 1 | lora | 13 | 1 | 1 | 1.00 | 0.00 | 0.00 | 0.00 |
| 2 | chain-of-thought | 11 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 |
| 3 | clip | 12 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 |
| 4 | batch-normalization | 17 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 |
| 5 | dropout | 15 | 1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 |
| 6 | whisper | 16 | 1 | 1 | 1.00 | 1.00 | 0.50 | 0.63 |
| 7 | bert | — | 1 | — | error (Groq reset); retry found it outside top 10 | — | — | — |
| 8 | gpt-3 | 16 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 |

The planner wrote these queries (verbatim; `bert` failed before planning):

```text
lora: low-rank adaptation large language models | parameter-efficient fine-tuning large language models | LoRA fine-tuning low-rank adaptation | ti:"LoRA: Low-Rank Adaptation of Large Language Models"
chain-of-thought: chain-of-thought prompting reasoning | large language model chain-of-thought | chain-of-thought prompting improves reasoning | ti:"Chain of Thought Prompting Elicits Reasoning in Large Language Models" | language model reasoning via chain-of-thought
clip: contrastive language-image pretraining | CLIP visual representation learning | natural language supervision visual models | ti:"Learning Transferable Visual Models From Natural Language Supervision"
batch-normalization: batch normalization training stability | internal covariate shift reduction | ti:"Batch Normalization: Accelerating Deep Network Training by Reducing Internal Covariate Shift" | deep network convergence batch normalization | gradient variance reduction batch normalization
dropout: dropout regularization neural networks | dropout reduces overfitting | ti:"Dropout: A Simple Way to Prevent Neural Networks from Overfitting" | stochastic dropout training
whisper: weak supervision speech recognition | large-scale weakly supervised ASR | ti:"Robust Speech Recognition via Large-Scale Weak Supervision" | Whisper model training methodology | self-supervised pretraining speech recognition
gpt-3: few-shot prompting GPT-3 | in-context learning language models | ti:"Language Models are Few-Shot Learners" | few-shot learning large language models
```

Two retrieval observations:

- `lora` was found only outside the top 10 (pooled recall 1.00, recall@10 0.00); `clip`,
  `batch-normalization`, and `gpt-3` were each found at rank 9 (MRR 0.11), and `bert`
  (retry) was also outside the top 10. Pooled recall is healthy, but results are often
  deep in the pool.
- `dropout` is a label/title mismatch. The expected ID `1207.0580` is
  *Improving neural networks by preventing co-adaptation of feature detectors*, not the
  JMLR paper *Dropout: A Simple Way to Prevent Neural Networks from Overfitting* that
  the planner searched for. The exact-title query therefore could not match; the plain
  queries did not surface the 2012 preprint either. This is a known limitation of the
  expected-ID sample, not a planner crash.

### 2026-12-06: generated-query run with relevance judging, dev set (scored, pre-ranking-fix)

```bash
venv/bin/python -u -m researchos.evaluation --delay 15 --judge \
  --output data/evals/dev-2026-12-06.json
```

18 questions, **LLM-generated queries** (the default), `--per-query 4`, `--delay 15`,
model `openai/gpt-oss-120b`. This run completed all 18 questions with no Groq or arXiv
failure. Summary: **retrieval hits 16/18, mean recall 0.80, hits@10 10/18, mean
recall@10 0.56, MRR@10 0.14, nDCG@10 0.24.** The LLM relevance judge graded every
retrieved paper: **mean precision 0.44, mean precision@10 0.44.**

| # | Question | Retrieved | Expected | Found | Recall | Recall@10 | MRR@10 | nDCG@10 | Precision | Precision@10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | over-smoothing-approaches | 12 | 6 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.75 | 0.70 |
| 2 | residual-connections | 13 | 1 | 1 | 1.00 | 1.00 | 0.20 | 0.39 | 0.31 | 0.40 |
| 3 | deep-supervision | 13 | 1 | 1 | 1.00 | 1.00 | 0.20 | 0.39 | 0.15 | 0.10 |
| 4 | topology | 15 | 2 | 1 | 0.50 | 0.00 | 0.00 | 0.00 | 0.40 | 0.30 |
| 5 | gradient-regularization | 16 | 1 | 1 | 1.00 | 1.00 | 0.10 | 0.29 | 0.19 | 0.20 |
| 6 | dropnode | 12 | 1 | 1 | 1.00 | 1.00 | 0.20 | 0.39 | 0.08 | 0.10 |
| 7 | anderson-localization | 12 | 1 | 1 | 1.00 | 1.00 | 0.20 | 0.39 | 0.08 | 0.10 |
| 8 | gnn-architectures | 18 | 4 | 2 | 0.50 | 0.00 | 0.00 | 0.00 | 0.22 | 0.20 |
| 9 | graph-attention | 14 | 1 | 1 | 1.00 | 1.00 | 0.33 | 0.50 | 0.43 | 0.40 |
| 10 | deep-gnn-limits | 17 | 3 | 1 | 0.33 | 0.00 | 0.00 | 0.00 | 0.76 | 0.80 |
| 11 | transformer-architecture | 16 | 1 | 1 | 1.00 | 0.00 | 0.00 | 0.00 | 0.19 | 0.20 |
| 12 | retrieval-augmented-generation | 12 | 1 | 1 | 1.00 | 0.00 | 0.00 | 0.00 | 0.83 | 0.90 |
| 13 | rlhf-alignment | 14 | 1 | 1 | 1.00 | 0.00 | 0.00 | 0.00 | 0.50 | 0.50 |
| 14 | proximal-policy-optimization | 16 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 | 0.56 | 0.50 |
| 15 | deep-q-networks | 16 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0.56 | 0.60 |
| 16 | vision-transformers | 13 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 | 0.38 | 0.50 |
| 17 | diffusion-models | 17 | 1 | 1 | 1.00 | 1.00 | 0.11 | 0.30 | 0.59 | 0.50 |
| 18 | generative-adversarial-networks | 16 | 1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.88 | 0.90 |

The planner wrote these queries (verbatim):

```text
over-smoothing-approaches: graph neural network over-smoothing | over-smoothing mitigation techniques | ti:"PairNorm: Tackling Oversmoothing in GNNs" | ti:"DropEdge: Towards Deep Graph Convolutional Networks" | ti:"Jumping Knowledge Networks"
residual-connections: graph neural networks over-smoothing | residual connections deep GNN | ti:"DeepGCN: Going Deeper with Graph Convolutional Networks" | ti:"Residual Gated Graph ConvNet"
deep-supervision: graph neural networks over-smoothing | deep supervision graph neural networks | ti:"Deep Supervision for Graph Neural Networks" | ti:"Understanding the over-smoothing problem in graph neural networks"
topology: graph neural network over-smoothing | graph topology influence over-smoothing | spectral graph theory over-smoothing | ti:"On the over-smoothing problem in graph neural networks" | ti:"Understanding the over-smoothing phenomenon in graph neural networks"
gradient-regularization: gradient regularization | over-smoothing graph neural networks | gradient regularization over-smoothing | ti:"Understanding the over-smoothing problem in graph neural networks"
dropnode: graph neural networks over-smoothing | DropNode regularization graph neural networks | ti:"DropNode: A Simple Regularization Method for Graph Neural Networks" | node dropout over-smoothing mitigation
anderson-localization: graph neural network over-smoothing | Anderson localization graph neural networks | ti:"Understanding Over-smoothing in Graph Neural Networks via Anderson Localization" | spectral graph convolution Anderson localization | over-smoothing perspective Anderson localization
gnn-architectures: graph neural network architectures | graph convolutional network | graph attention network | message passing neural network | ti:"Semi-supervised classification with graph convolutional networks"
graph-attention: graph attention networks | neighbor aggregation attention | message passing attention graph | ti:"Graph Attention Networks"
deep-gnn-limits: graph neural network depth | graph neural network over-smoothing | graph neural network vanishing gradients | ti:"DeepGCN: Going Deeper with Graph Convolutional Networks" | ti:"On the Over-smoothing Problem of Graph Neural Networks"
transformer-architecture: deep transformer architecture | self-attention mechanism importance | neural machine translation transformer | ti:"Attention Is All You Need"
retrieval-augmented-generation: retrieval augmented generation | search augmented language model | knowledge intensive generation | ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"
rlhf-alignment: reinforcement learning from human feedback | language model alignment | human feedback alignment | ti:"Training language models to follow instructions with human feedback" | ti:"Deep Reinforcement Learning from Human Preferences"
proximal-policy-optimization: reinforcement learning stability | proximal policy optimization | ti:"Proximal Policy Optimization Algorithms" | clipped surrogate objective
deep-q-networks: deep reinforcement learning Atari | deep Q-network experience replay | deep Q-learning target network | ti:"Human-level control through deep reinforcement learning"
vision-transformers: vision transformer image processing | self-attention on image patches | ti:"An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale" | vision transformer tokenization method
diffusion-models: diffusion models image generation | denoising diffusion reverse process | denoising diffusion probabilistic models | ti:"Denoising Diffusion Probabilistic Models" | ti:"Improved Denoising Diffusion Probabilistic Models"
generative-adversarial-networks: generative adversarial networks training | adversarial training generator discriminator | minimax game GAN training dynamics | ti:"Generative Adversarial Nets"
```

Two findings drove the next change:

- **Correct title hits were pushed out of the budget.** `transformer-architecture`,
  `retrieval-augmented-generation`, `rlhf-alignment`, and `gnn-architectures` all had a
  correct `ti:` query and pooled recall 1.00/0.50, yet recall@10 was 0.00: the broad
  queries ran first and filled the ten-paper budget. `topology`'s title queries were
  near-misses, so recovery found only one expected paper, also outside the budget.
- **Generated-query variance is large.** This run scored 16/18 hits and 0.80 recall,
  versus 13/18 and 0.67 on 2026-12-05 with the same model and prompt. `residual-connections`
  and `rlhf-alignment` were found this time. Treat a single run as directional.

`generative-adversarial-networks` remains a title-variant miss: arXiv titles
`1406.2661` *Generative Adversarial Networks*, while the planner wrote
`ti:"Generative Adversarial Nets"`. The relaxed OR search did not surface it in the
four-paper budget.

### 2026-12-06: generated-query run, dev set (scored, title priority + deeper fetch)

```bash
venv/bin/python -u -m researchos.evaluation --delay 15 --judge \
  --output data/evals/dev-2026-12-06-final.json
```

18 questions, LLM-generated queries, `--per-query 4`, `--delay 15`, model
`openai/gpt-oss-120b`. **17/18 completed; `generative-adversarial-networks` failed before
planning because Groq returned HTTP 429 (daily token limit, 198,804/200,000 used).**
Summary over completed questions: **retrieval hits 13/17, mean recall 0.71, hits@10
13/17, mean recall@10 0.69, MRR@10 0.50, nDCG@10 0.50; judged precision 0.44,
precision@10 0.47.**

| # | Question | Retrieved | Expected | Found | Recall | Recall@10 | MRR@10 | nDCG@10 | Precision | Precision@10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | over-smoothing-approaches | 15 | 6 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.73 | 0.70 |
| 2 | residual-connections | 17 | 1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.29 | 0.30 |
| 3 | deep-supervision | 12 | 1 | 1 | 1.00 | 1.00 | 0.17 | 0.36 | 0.08 | 0.10 |
| 4 | topology | 16 | 2 | 1 | 0.50 | 0.50 | 1.00 | 0.61 | 0.25 | 0.20 |
| 5 | gradient-regularization | 16 | 1 | 1 | 1.00 | 1.00 | 0.17 | 0.36 | 0.12 | 0.20 |
| 6 | dropnode | 16 | 1 | 1 | 1.00 | 1.00 | 0.20 | 0.39 | 0.06 | 0.10 |
| 7 | anderson-localization | 13 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0.08 | 0.10 |
| 8 | gnn-architectures | 17 | 4 | 2 | 0.50 | 0.25 | 1.00 | 0.39 | 0.65 | 0.70 |
| 9 | graph-attention | 15 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0.53 | 0.70 |
| 10 | deep-gnn-limits | 17 | 3 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.65 | 0.80 |
| 11 | transformer-architecture | 16 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0.12 | 0.20 |
| 12 | retrieval-augmented-generation | 13 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| 13 | rlhf-alignment | 15 | 1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.60 | 0.60 |
| 14 | proximal-policy-optimization | 20 | 1 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0.15 | 0.30 |
| 15 | deep-q-networks | 20 | 1 | 1 | 1.00 | 1.00 | 0.25 | 0.43 | 0.60 | 0.60 |
| 16 | vision-transformers | 15 | 1 | 1 | 1.00 | 1.00 | 0.50 | 0.63 | 0.87 | 0.80 |
| 17 | diffusion-models | 14 | 1 | 1 | 1.00 | 1.00 | 0.14 | 0.33 | 0.64 | 0.60 |
| 18 | generative-adversarial-networks | — | 1 | — | — | — | — | — | — | — |

The planner wrote these queries (verbatim; GAN failed before planning):

```text
over-smoothing-approaches: graph neural network over-smoothing | over-smoothing mitigation techniques | residual connections graph neural networks | ti:"PairNorm: Tackling Oversmoothing in GNNs" | ti:"DropEdge: Towards Deep Graph Convolutional Networks"
residual-connections: graph neural network over-smoothing | residual connections graph neural networks | ti:"On the Over-smoothing Problem in Graph Neural Networks" | ti:"DeepGCN: Going Deeper with Graph Convolutional Networks" | deep graph convolutional networks residual
deep-supervision: graph neural networks over-smoothing | deep supervision graph neural networks | deep supervision over-smoothing | ti:"Deep Supervision for Graph Neural Networks"
topology: graph neural networks over-smoothing | graph topology influence over-smoothing | ti:"On the Over-smoothing Problem in Graph Neural Networks" | graph convolutional networks graph smoothness | spectral graph theory over-smoothing GNN
gradient-regularization: over-smoothing gradient regularization | gradient penalty over-smoothing mitigation | graph neural networks over-smoothing regularization | ti:"Understanding Over-smoothing in Graph Neural Networks"
dropnode: graph neural network over-smoothing | DropNode regularization graph neural networks | ti:"DropNode: A Simple Regularization Method for Graph Neural Networks" | node dropout graph convolutional networks | over-smoothing mitigation dropout nodes
anderson-localization: Anderson localization graph neural networks | over-smoothing graph convolutional networks | Anderson localization perspective over-smoothing | spectral graph neural network over-smoothing | graph neural network diffusion over-smoothing
gnn-architectures: graph neural network architectures | graph convolutional network models | graph attention network architecture | ti:"Semi-supervised Classification with Graph Convolutional Networks" | ti:"Graph Attention Networks"
graph-attention: graph attention networks aggregation | neighbor attention weighting mechanism | message passing with attention coefficients | ti:"Graph Attention Networks"
deep-gnn-limits: graph neural networks depth limitation | deep graph neural networks over‑smoothing | ti:"Understanding the Over-smoothing Problem in Graph Neural Networks" | ti:"How Powerful are Graph Neural Networks" | graph neural network expressivity bottleneck
transformer-architecture: transformer architecture overview | self-attention mechanism importance | ti:"Attention Is All You Need" | neural machine translation transformer
retrieval-augmented-generation: retrieval augmented generation | search augmented language model | knowledge retrieval language model | ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" | ti:"REALM: Retrieval-Augmented Language Model Pre-Training"
rlhf-alignment: reinforcement learning human feedback alignment | language model alignment reinforcement learning | ti:"InstructGPT: Improving Language Model Alignment via Reinforcement Learning from Human Feedback" | ti:"Deep Reinforcement Learning from Human Preferences" | reward modeling human feedback language
proximal-policy-optimization: proximal policy optimization | clipped surrogate objective reinforcement learning | trust region policy optimization comparison | ti:"Proximal Policy Optimization Algorithms" | policy gradient variance reduction
deep-q-networks: deep reinforcement learning Atari | deep Q-network Atari learning | experience replay deep Q-learning | target network deep Q-learning | ti:"Human-level control through deep reinforcement learning"
vision-transformers: vision transformer image processing | vision transformer patch embedding | ti:"An Image is Worth 16x16 Words" | vision transformer self attention
diffusion-models: denoising diffusion image generation | denoising diffusion probabilistic models | reverse diffusion sampling process | ti:"Denoising Diffusion Probabilistic Models"
generative-adversarial-networks: (failed before planning)
```

Ranking effect, same day and model, dev set:

| Run | Completed | Hits | Mean recall | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|---|
| Pre-ranking-fix | 18/18 | 16/18 | 0.80 | 0.56 | 0.14 | 0.24 |
| Title hits fronted (v1) | 18/18 | 14/18 | 0.72 | 0.61 | 0.41 | 0.43 |
| Title hits fronted + deeper title fetch (final) | 17/18 | 13/17 | 0.71 | 0.69 | 0.50 | 0.50 |

The pooled-recall differences are generated-query variance (different planner output),
not the ranking change; recall@10/MRR/nDCG move in the same direction across both
fixes. The final run shows the intended effect clearly: Transformer, RAG, PPO,
Graph-attention, and Anderson-localization are now at rank 1, and RAG's judged
precision is 1.00. `rlhf-alignment` missed because the planner invented an InstructGPT
title (`ti:"InstructGPT: Improving Language Model Alignment..."`) instead of the real
one, which the pre-fix run had used correctly. `deep-gnn-limits` emitted a non-breaking
hyphen in `over‑smoothing` (U+2011), which was not normalized before search in that run;
`generate_queries()` now normalizes Unicode dashes to `-` (unit-tested, not yet exercised
by a live generated-query run).

One gap remained after this run: `diffusion-models` was already at rank 7 because a
broad query found it first, so the later exact-title query skipped it as a duplicate
and could not promote it. `gather_papers()` now moves a re-found exact-title paper out
of discovery order and into the title-hit group. This is verified in the controlled
diagnostic below; the generated-query numbers above predate it.

#### Controlled ranking diagnostic (same pre-fix queries, no LLM planning)

The generated-query runs cannot isolate the ranking change because the planner writes
different queries each time. For a controlled comparison, the six affected query sets
from the pre-fix run were stored in a temporary file and rerun with `--fixed-queries`
(no LLM, so no planner variance):

```bash
venv/bin/python -u -m researchos.evaluation --file /tmp/ranking-controlled.json \
  --fixed-queries --delay 15 \
  --output data/evals/ranking-controlled-2026-12-06.json
```

Six questions, six completed, same pooled recall as the pre-fix run (**6/6 hits, mean
recall 0.83**), so the query sets are identical and only ranking changed. The budgeted
metrics moved sharply:

| Run | Hits@10 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| Pre-fix code, same six queries | 1/6 | 0.17 | 0.02 | 0.05 |
| Title priority + deeper fetch | 4/6 | 0.46 | 0.67 | 0.50 |

| Question | Expected | Pre-fix rank | Diagnostic rank | Recall@10 | MRR@10 |
|---|---|---|---|---|---|
| topology | 2 | 12 | 1 | 0.50 | 1.00 |
| gnn-architectures | 4 | 17, 11 | 1, 13 | 0.25 | 1.00 |
| transformer-architecture | 1 | 13 | 1 | 1.00 | 1.00 |
| retrieval-augmented-generation | 1 | 11 | 11 | 0.00 | 0.00 |
| rlhf-alignment | 1 | 13 | 1 | 1.00 | 1.00 |
| diffusion-models | 1 | 9 | 14 | 0.00 | 0.00 |

This confirms the ranking fix on four questions and exposes the remaining bug:
RAG and diffusion were already found by broad queries, so the later exact-title query
was skipped as a duplicate and could not promote them. Diffusion actually moved
backwards (9 → 14) because new papers from the deeper title fetch were fronted ahead of
it. That is why the duplicate-promotion fix is required.

#### Duplicate-promotion verification (same queries)

The same six query sets were rerun after `gather_papers()` was changed to promote a
paper that a broad query found before a later exact-title query re-finds it:

```bash
venv/bin/python -u -m researchos.evaluation --file /tmp/ranking-controlled.json \
  --fixed-queries --delay 15 \
  --output data/evals/ranking-controlled-promotion-2026-12-06.json
```

Six questions, six completed. Pooled recall is still **6/6 hits, 0.83** (the expected
papers were already in the pool), while the budgeted metrics improved again:

| Run | Hits@10 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| Pre-fix code, same six queries | 1/6 | 0.17 | 0.02 | 0.05 |
| Title priority + deeper fetch | 4/6 | 0.46 | 0.67 | 0.50 |
| + duplicate promotion | 6/6 | 0.79 | 1.00 | 0.83 |

| Question | Pre-fix rank | Ranking-only rank | Promotion rank |
|---|---|---|---|
| topology | 12 | 1 | 1 |
| gnn-architectures | 17, 11 | 1, 13 | 1, 13 |
| transformer-architecture | 13 | 1 | 1 |
| retrieval-augmented-generation | 11 | 11 | 1 |
| rlhf-alignment | 13 | 1 | 1 |
| diffusion-models | 9 | 14 | 1 |

RAG and diffusion moved to rank 1, confirming the fix. The remaining misses are query
coverage, not ranking: the pre-fix GNN query set names only GCN, so GAT is found by a
broad query at rank 13 and GIN/GraphSAGE are never named. A generated-query run with the
promotion code is still needed for a headline score; this diagnostic is not one.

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
   an exhaustive qrel set. Recall is a lower bound. `--judge` supplies relevance labels
   for the retrieved pool (title + abstract only), so its precision measures topical
   relevance, not whether a paper is in the golden list.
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
12. **Expected IDs can name a different paper than the familiar title.** The `dropout`
    label is `1207.0580` (*preventing co-adaptation*), while the planner searched the
    JMLR title. Treat that miss as a label ambiguity and check the ID before blaming
    retrieval.
13. **Wall clock can be much longer than the search count suggests.** The two
    single-question retries took about an hour of wall clock for 4–5 searches while the
    main runs finished normally. arXiv retry/backoff is the likely cause, and the client
    prints nothing while it waits, so a run can look hung. Check the process and the
    `Searching arXiv for:` lines before assuming a stall.
14. **Groq's free-tier daily token limit can stop a run mid-set.** A failed question is
    reported as an error and excluded from the means (exit 1); it is not scored as zero.
15. **Generated-query runs are not controlled.** The planner can choose different
    queries between runs. To isolate a ranking change, store one run's queries in a
    custom file and rerun with `--fixed-queries`; label that as a diagnostic, not a
    headline score.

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
- `--judge` adds one LLM call per question that grades every retrieved paper.
- Evaluation logs go to a temporary directory and are deleted; use `--log` on a normal
  `--ask` run to keep a record. `--output PATH` writes a durable JSON run record.
