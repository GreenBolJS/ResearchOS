# ADR-0006 — Hybrid (BM25 + dense) passage retrieval over section-tagged chunks

- Status: Accepted
- Date: 2026-12-01

## Context

`--full-text` used `best_passages()`: it downloaded the top 2 papers, split each into
800-character chunks, scored chunks by distinct keyword overlap with the question plus
an additive section bonus, and kept 3 per paper.

Three problems showed up in use:

1. Keyword overlap misses paraphrase. A question about "over-smoothing" cannot match a
   method chunk that says "feature diversity collapse".
2. Scoring each paper independently means no corpus-level statistics, so a common word
   counts as much as a distinctive one. BM25 needs the whole chunk corpus to weigh terms.
3. Two papers is a narrow evidence base: the answer saw 2 of the 10–12 retrieved papers.

## Decision

Replace keyword-overlap selection with a two-stage hybrid pipeline.

**Stage 1 — structure-aware chunking** (`processing/chunking.py`). `parse_chunks()`
splits extracted text at recognized section headings, tags every chunk
`abstract` / `method` / `experiments` / `conclusion` / `other`, and cuts each section
into ~1,000-character chunks with a 150-character word-aligned overlap. References are
stripped first. Abstract chunks are parsed but excluded from selection, because the
abstract is already in the prompt.

**Stage 2 — hybrid ranking** (`processing/hybrid.py`). Every chunk of the top 5 papers
is scored together:

```
score = (0.5 · BM25_norm + 0.5 · max(0, cos(query, chunk))) · section_multiplier
```

with multipliers method 1.30, experiments 1.25, conclusion 1.05, other 1.00. BM25
(`rank-bm25`, `BM25Okapi`) supplies IDF over the chunk corpus; dense vectors come from
`sentence-transformers` `all-MiniLM-L6-v2` (384-d, CPU). The best 3 chunks per paper,
with `bm25`, `dense`, `section_multiplier`, and `score`, are written to the run log
under `passage_scores`.

## Consequences

- **Two new dependencies**: `rank-bm25` and `sentence-transformers`. The latter pulls
  `torch`, `transformers`, `numpy`, and `scikit-learn` (hundreds of MB) and downloads
  model weights on first use. This is a deliberate, requested exception to the
  "tiny `requirements.txt`" rule.
- **Degradation, not failure**: when the model or its dependencies are unavailable,
  `dense_scores()` warns on stderr and returns zeros, leaving BM25 + section weights, so
  `--ask` keeps working offline at reduced quality.
- BM25 saturates to zero on tiny corpora (one or two chunks, where every term has
  df = N), so `lexical_scores()` falls back to normalized keyword overlap there.
- **Larger prompts**: 5 papers × 3 chunks × 1,000 characters can add ~15,000 characters
  of excerpts versus ~4,800 before. Answers get slower and cost more tokens.
- **Bigger logs**: `passage_scores` stores one row per scored chunk (roughly 100–300
  rows per run, each with a 120-character preview), not the full chunk text.
- Chunking still depends on the line-based heading heuristic in `passages.py`; bold list
  items can be mistaken for headings (observed on one real survey PDF).
- Tests never download weights: the suite injects a fake embedder through
  `hybrid.default_embedder`.

## Alternatives considered

- **BM25 only** — no model download, but paraphrase recall stays unsolved.
- **Dense only** — loses exact-term precision on method names and acronyms, and makes
  every run depend on the model.
- **Additive section bonus** (previous behavior) — a fixed +3 overwhelms text similarity
  for short chunks; a multiplier keeps the section a tie-breaker, not the deciding factor.
- **Cross-encoder reranker** — better precision, much slower on CPU, and a second model
  to download. Unnecessary for 3 passages per paper.
