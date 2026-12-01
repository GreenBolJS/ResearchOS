# ResearchOS — Session Handoff

Handoff date: **2026-12-01**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Replace raw keyword-overlap passage selection in `researchos/processing/` with a
two-stage hybrid retrieval pipeline: structure-aware chunks, then BM25 + dense
embeddings with section weights over the top 5 papers, with per-chunk scores logged.

## 2. Work completed

- Added `processing/chunking.py`: `parse_chunks()` splits extracted text at recognized
  section headings, tags each chunk `abstract`/`method`/`experiments`/`conclusion`/
  `other`, and cuts sections into ~1,000-character chunks with a 150-character
  word-aligned overlap. References are stripped first.
- Added `processing/hybrid.py`: `hybrid_passages()` scores every chunk of the top 5
  papers together with `0.5·BM25_norm + 0.5·max(0, cos)` times a section multiplier
  (method 1.30, experiments 1.25, conclusion 1.05, other 1.00), returning the best 3
  chunks per paper plus a `ScoredChunk` row for every chunk scored.
- `agents/research_agent.py`: `FULL_TEXT_PAPERS` 2 → 5, passages 800 → 1,000 characters,
  `load_excerpts()` now returns `(excerpts, score rows)` and injects an optional
  embedder; `start_session()` stores the rows on the session.
- `storage/run_store.py`: `ResearchRun.passage_scores` is serialized, so `--log` records
  `bm25`, `dense`, `section_multiplier`, final `score`, section, heading, and a
  120-character preview for every chunk.
- Dependencies added to `requirements.txt`: `rank-bm25>=0.2`, `sentence-transformers>=3.0`
  (installed: rank-bm25 0.2.2, sentence-transformers 6.3.0, torch 2.15.0, numpy 2.5.5).
- Wrote ADR-0006 for the pipeline, the dependency decision, the degradation path, and
  the prompt/log size consequences.
- 23 new tests (195 total): `tests/test_chunking.py` (9), `tests/test_hybrid.py` (12),
  plus two in `tests/test_research_agent.py` for the 5-paper limit and per-chunk logging.
  An autouse fixture injects a fake embedder, so the suite never loads weights.
- Verified the pipeline live on two real extracted texts with real model weights (see
  below), which also exposed a heading-heuristic limit on one survey PDF.

## 3. Files modified in this session

- `researchos/processing/chunking.py` — new.
- `researchos/processing/hybrid.py` — new.
- `researchos/agents/research_agent.py` — constants, imports, `load_excerpts` signature
  and body, session field, run-log wiring.
- `researchos/storage/run_store.py` — `passage_scores` field and serialization.
- `requirements.txt` — two new dependencies.
- `tests/test_chunking.py`, `tests/test_hybrid.py` — new.
- `tests/test_research_agent.py` — fake-embedder fixture, 5-paper test, log-scores test.
- `docs/DECISIONS/ADR-0006-hybrid-passage-retrieval.md` — new.
- `docs/ARCHITECTURE.md`, `docs/DATA_FLOW.md`, `docs/DATABASE_SCHEMA.md`,
  `docs/API_SPEC.md`, `docs/TESTING.md`, `docs/KNOWN_ISSUES.md` (`KI-06`, `KI-07`,
  new `KI-26`, `KI-27`), `docs/DEPLOYMENT.md` — updated for the new pipeline and schema.
- `CURRENT_STATUS.md`, `CHANGELOG.md`, `TODO.md`, `README.md`, `context.md`,
  `HANDOFF.md` — status, history, setup, and handoff.

Nothing was deleted. No CLI flag, JSON field, or existing function signature was
removed; `load_excerpts()` gained an optional argument and a tuple return, and its only
caller was updated.

## 4. Current implementation state

- The pipeline is complete and working: chunk → score → select → log.
- `best_passages()` in `processing/passages.py` is now unused by `--ask` but still
  exported and tested. Removing it is TD-30; do not delete it without checking
  `docs/API_SPEC.md` and `tests/test_passages.py`.
- The change is **uncommitted** in the working tree (15 modified files + 3 new).
- Nothing was pushed or deployed.

## 5. Live results

### Hybrid selection sample (2026-12-01, 17:50 local)

Real `all-MiniLM-L6-v2` weights, two extracted texts already on disk (`1911.08941`,
`2506.22084`), question "How does deep supervision address over-smoothing in graph
neural networks?", 3 chunks per paper, 1,000 characters.

| Observation | Value |
|---|---|
| Chunks scored | 80 |
| `1911.08941` chunks | 51: abstract 1, method 9, experiments 5, conclusion 1, other 35 |
| `1911.08941` selections | introduction (other) + method + experiments |
| Top hybrid score | `0.9285` (`bm25=1.000`, `dense=0.486`, multiplier `1.25`) |
| `2506.22084` behaviour | bold list items (`non-linear activation`) read as headings → chunks tagged `other` |

Model load and encoding succeeded; the degradation path was exercised only by tests
(`FailingEmbedder`), not by a live offline run.

### Earlier measurements (already recorded, do not redo)

- Full-set generated-query retrieval: 13/18 hits, mean recall 0.65 (fixed: 18/18, 0.88).
- Cross-domain generated-query retrieval after the planner rewrite: 4/4, mean recall 1.00.
- Retrieval depth 4 vs 8: both 4/4 on the cross-domain subset; default stays 4.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **195 passed in 0.14 s**, exit 0 |
| `grep -c '^def test_' tests/*.py` | 195 test functions in 15 files |

The suite is offline: no network, no API key, and no model download.

## 7. Outstanding failures

None.

## 8. Known limitations

1. `--ask --full-text` has not been run end to end (PDF download + LLM) with the new
   pipeline; only the selection stage is sampled (TD-25).
2. Heading detection is unchanged and line-based; bold list items can be mistaken for
   headings, which mis-tags chunks on some PDFs (KI-07).
3. The top 5 papers can add ~15,000 characters of excerpts to the answer prompt
   (previously ~4,800), and `--full-text` now imports `torch` and downloads a ~90 MB
   model on first use.
4. Without the model, ranking silently drops to BM25 + section weights (warns on stderr).
5. Embeddings are recomputed every run; there is no chunk-embedding cache (TD-29).
6. `best_passages()` is dead code in the `--ask` path (TD-30).
7. `--summarize` remains unverified live.

## 9. Exact next steps

1. **TD-25**: run `python -m researchos.main --ask "<question>" --full-text --show-evidence --log`
   with real credentials, confirm exit 0, confirm `passage_scores` rows in the log, and
   record the output in `CURRENT_STATUS.md`, `docs/EVALUATION.md`, and this file.
2. **TD-27 / TD-28**: the two measured generated-query retrieval gaps (recover a query
   slot when a `ti:` field query returns nothing; allow several field queries for
   multi-paper questions).
3. **TD-29**: cache chunk embeddings keyed by paper id + model name, then measure a
   second run on the same paper.
4. **TD-30**: remove `best_passages()` and repoint its tests once nothing imports it.
5. Commit the working tree when asked; do not push unasked.

## 10. Important decisions

- Section weights are **multipliers**, not addends: the old fixed +3 overwhelmed text
  similarity for short chunks.
- BM25 and dense are weighted 50/50; BM25 is normalized per corpus and dense cosine is
  clamped at zero, so unrelated chunks score 0 and are never returned.
- Abstract chunks are parsed (so the tag exists) but excluded from selection, because
  the abstract is already in the prompt.
- Tiny corpora are a BM25 blind spot: with one or two chunks every term has df = N, IDF
  goes negative, and BM25 returns zero even for a perfect match, so `lexical_scores()`
  falls back to normalized keyword overlap.
- Dense failure degrades instead of raising: a run without the model still answers.
- Tests must never download weights; the fake embedder is injected at
  `hybrid.default_embedder`.

## 11. Information to avoid repeating work

- Do not re-run the live hybrid sample to "confirm" it; the numbers are above and in
  `docs/EVALUATION.md`/`CURRENT_STATUS.md`.
- Do not add a second selection path or a third scoring signal without an ADR; ADR-0006
  is the decision of record.
- The installed versions already satisfy `requirements.txt`; no reinstall is needed.
- Current verified test count is **195** in 15 files.
- `data/text/` and `data/pdfs/` hold live artifacts and `data/` is gitignored.
