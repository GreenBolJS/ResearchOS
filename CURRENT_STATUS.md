# ResearchOS — Current Status

Snapshot date: **2026-12-01 local (2026-11-30 UTC)**. Branch: `main`. HEAD: latest
commit on `main`. Working tree: the ADR-0006 hybrid passage-retrieval change plus its
tests and doc updates are uncommitted (see `HANDOFF.md`).

This file reports what exists and what was actually verified. It is not a roadmap;
see `IMPLEMENTATION_PLAN.md`.

## 1. Summary

ResearchOS is a working local Python CLI for arXiv search, PDF/text ingestion,
LLM summarization, citation-checked question answering, interactive follow-ups, and
golden-set evaluation. There is no frontend, backend service, database, or HTTP API.

- Test suite: **195 passed** (`python -m pytest -q`, 0.14 s, exit 0).
- Live two-turn follow-up re-verified on 2026-12-01: exit 0, 11 sources reused,
  no re-search, logs contain `model`, `package_version`, and `unchecked_claims`.
- Live fixed-query evaluation verified with **no Groq credentials**: exit 0,
  1 question, recall 0.50 (the known weak over-smoothing question).
- Live `--answers` coverage baseline recorded on 2026-12-01 (14:26): 3 questions,
  answer coverage **2/8 (0.25)**, 12 claims, 8 supported (0.67), 0 unchecked, model
  `openai/gpt-oss-120b`. An earlier 14:18 run (13 claims, 0.46) predates coverage.
- Cross-domain `--answers` baseline (14:38): 4 questions, retrieval hits 1/4, answer
  coverage **1/4 (0.25)**, 20 claims, 12 supported (0.60), 5 unchecked from one empty
  checker reply. Fixed queries on the same questions score 4/4 retrieval hits, so
  generated-query wording is the bottleneck, not retrieval depth.
- Generated-query retrieval on that same 4-question subset (17:22): **4/4 hits, mean
  recall 1.00**, exit 0, up from 1/4 (0.25). The planner now demands specific
  technical phrasing and a complete-title `ti:` query for a landmark paper; the
  partial title `ti:"retrieval-augmented generation"` was the recorded miss. TD-13
  closed.
- Full 18-question generated-query run: **13/18 retrieval hits, mean recall 0.65**,
  exit 0. The 4/4 cross-domain result does not generalize: fixed queries on the same
  18 questions score 18/18 (0.88). Four of the five hit-less questions expect 2–6
  papers, and single-title field queries cannot cover them; two more were lost to
  misremembered titles that return zero results. TD-26 closed; TD-27/TD-28 added.
- `--per-query 8` added no recall over 4 on the cross-domain subset (both 4/4), so the
  default stays 4.
- Section-aware passage selection now uses numbered heading hierarchies; a real-PDF
  sample moved from related-work/conclusion to method/evaluation/conclusion excerpts.
- `--full-text` is now a two-stage hybrid pipeline (ADR-0006): section-tagged
  ~1,000-character chunks with 150-character overlap, then BM25 + dense
  `all-MiniLM-L6-v2` scoring with multiplicative section weights over the top **5**
  papers. Every chunk's `bm25`, `dense`, and final `score` are written to the run log
  under `passage_scores`. Verified live on two extracted texts (80 chunks scored);
  no live `--ask --full-text` run with downloads and an LLM recorded.
- Field-aware arXiv search (`au:`, `ti:`, `abs:`) is implemented and live-checked:
  canonical Transformer and GAN papers returned first.
- Still unverified live: `--summarize` and end-to-end `--ask --full-text`.

## 2. Implemented and tested

| Capability | Module | Evidence |
|---|---|---|
| Immutable `Paper` record | `models.py` | `tests/test_models.py` |
| arXiv phrase search, `--sort`, result parsing | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| Field-aware search: `au:`, `ti:`, `abs:` with quoted values | `ingestion/arxiv_client.py` | tests + live field queries |
| Agent all-words queries with hyphen aliases | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| arXiv timeout/429/5xx retries with backoff | `ingestion/arxiv_client.py` | `tests/test_arxiv_client.py` |
| PDF download, cache, safe filenames, atomic replace | `ingestion/pdf_downloader.py` | `tests/test_pdf_downloader.py` |
| PDF text extraction and empty/scanned detection | `processing/pdf_text.py` | `tests/test_pdf_text.py` |
| Keyword passage ranking and reference stripping (legacy selector) | `processing/passages.py` | `tests/test_passages.py` |
| Section-aware passage selection (method/results weights, numbered hierarchy) | `processing/passages.py` | tests + real-PDF sample |
| Structure-aware chunking: section tags, 1,000-char chunks, 150-char overlap | `processing/chunking.py` | `tests/test_chunking.py` |
| Hybrid ranking: BM25 + dense embeddings, section multipliers, per-chunk scores | `processing/hybrid.py` | `tests/test_hybrid.py` + live sample |
| Per-paper LLM summary with cache, 12k-char truncation | `processing/summarizer.py` | `tests/test_summarizer.py` |
| Groq client with 429 and empty-reply retry, typed errors | `llm/groq_client.py` | `tests/test_groq_client.py` |
| `--ask` pipeline: plan → gather → answer → renumber → check → annotate | `agents/research_agent.py` | tests + live runs |
| Citation renumbering, quote parsing, quote verification, verdicts | `agents/citations.py` | tests + live runs |
| Checker coverage reporting (`unchecked_claims`, warning) | `agents/research_agent.py`, `storage/run_store.py` | test; live field confirmed |
| Full-text excerpts for top 5 papers via hybrid ranking | `agents/research_agent.py`, `processing/chunking.py`, `processing/hybrid.py` | `tests/test_research_agent.py` + live sample |
| Per-chunk `bm25`/`dense`/`score` rows in run logs | `storage/run_store.py` | `tests/test_research_agent.py` |
| Run logging with model/version provenance | `storage/run_store.py` | tests + live run |
| Save/load search results as JSON | `storage/json_store.py` | `tests/test_json_store.py` |
| CLI flags, output, exit codes | `main.py` | `tests/test_main.py` |
| Golden-set recall and verdict metrics | `evaluation.py` | `tests/test_evaluation.py` |
| Credential-free fixed-query retrieval evaluation | `evaluation.py` | tests + live run |
| `--answers` evaluation counts unchecked claims in the denominator | `evaluation.py` | `tests/test_evaluation.py` |
| Answer coverage: expected papers cited in the answer | `evaluation.py` | `tests/test_evaluation.py` |
| Rejected checker quotes shown with `--show-evidence` and logged | `agents/citations.py`, `storage/run_store.py` | `tests/test_citations.py`, `tests/test_run_store.py` |
| Interactive follow-ups reusing loaded sources | `main.py`, `agents/research_agent.py` | tests + live runs |

## 3. Live verification

### Two-turn follow-up (2026-12-01, 01:17–01:18 local)

Same questions as the earlier run; `--follow-up --log`, no `--show-evidence`.

| Metric | Turn 1 | Follow-up |
|---|---|---|
| arXiv searches | 3 | 0 |
| Unique sources | 11 | 11 (reused) |
| Cited | 7 | 3 |
| Checker verdicts | 4 supported, 2 partial, 0 unchecked | 2 supported, 2 partial, 0 unchecked |
| Run log | written | written |

Exit 0; two Groq 429s retried after 25 s each. Both logs contain
`"model": "openai/gpt-oss-120b"`, `"package_version": "0.1.0"`, and
`"unchecked_claims": []`. Because the checker judged every claim this time, the
unchecked warning did not fire; the warning path remains unit-tested only.

### Credential-free retrieval evaluation (2026-12-01)

```bash
GROQ_API_KEY= GROQ_MODEL= python -m researchos.evaluation --limit 1 --delay 0
```

Exit 0. One question, 12 papers retrieved, 3 of 6 expected found, recall 0.50,
no LLM call. `--answers`, `--generated-queries`, or a question without fixed queries
still requires credentials and says so.

### `--answers` coverage baseline (2026-12-01, 14:26 local)

```bash
python -m researchos.evaluation --answers --limit 3
```

Exit 0; 3 questions, 0 failed. Model `openai/gpt-oss-120b`. Two Groq 429s were
retried after 25 s each.

| Metric | Value |
|---|---|
| Retrieval hits | 2/3 |
| Mean recall | 0.67 |
| Answer coverage | 2/8 (0.25) |
| Coverage hits | 2/3 |
| Claims | 12 |
| Supported | 8 (0.67) |
| Verdicts | 8 supported, 2 partial, 2 unverified, 0 unsupported |
| Unchecked | 0 |

An earlier 14:18 run (13 claims, 6 supported at 0.46) predates coverage; both runs are
recorded in `docs/EVALUATION.md` and are separate samples, not a trend. The first
question retrieved 10 papers but 0 of 6 expected papers, so its 0.80 support rate
measures answer/checker behavior, not retrieval quality.

### Cross-domain `--answers` baseline (2026-12-01, 14:38 local)

```bash
python -m researchos.evaluation --file data/eval-cross-domain.json --answers
```

Exit 0; 4 questions, 0 failed. Model `openai/gpt-oss-120b`; five Groq 429s retried.
The subset is transformer, RAG, RLHF, and diffusion.

| Metric | Value |
|---|---|
| Retrieval hits | 1/4 |
| Mean recall | 0.25 |
| Answer coverage | 1/4 (0.25) |
| Coverage hits | 1/4 |
| Claims | 20 |
| Supported | 12 (0.60) |
| Verdicts | 12 supported, 2 partial, 0 unverified, 1 unsupported, 5 unchecked |

The RAG question's 0.00 support rate is a checker failure: Groq returned an empty
reply and all 5 claims were unchecked. Empty replies are now retried; this run
predates that change. Only diffusion retrieved its expected paper. Support on the
RLHF question was 6/6 despite 0/1 retrieval, confirming support measures the
answer/checker path.

### Generated-query retrieval baseline (2026-12-01, 17:19–17:22 local)

```bash
python -m researchos.evaluation --file data/eval-cross-domain.json --generated-queries
```

Exit 0; 4 questions, 0 failed; no arXiv or Groq retries this run. Model
`openai/gpt-oss-120b`, generated queries, `--per-query 4`, `--delay 5`.

| Metric | Before the planner rewrite | After |
|---|---|---|
| Retrieval hits | 1/4 | **4/4** |
| Mean recall | 0.25 | **1.00** |

| Question | Third (field) query | Retrieval |
|---|---|---|
| transformer-architecture | `ti:"Attention Is All You Need"` | 1/1 |
| retrieval-augmented-generation | `ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"` | 1/1 |
| rlhf-alignment | `ti:"Training language models to follow instructions with human feedback"` | 1/1 |
| diffusion-models | `ti:"Denoising Diffusion Probabilistic Models"` | 1/1 |

Each question also got two plain phrases (one broad, one naming a task or mechanism).
Earlier readings while the prompt was being edited, with no log kept, were 0/4 with
topic-only spellings and 3/4 once exact titles appeared; RAG stayed at 0/1 while the
planner emitted the partial title. Those are successive samples of the prompt being
edited, not a controlled A/B.

### Retrieval-depth check (2026-12-01, 14:44–14:45 local)

Fixed queries, 4 cross-domain questions, no Groq credentials, exit 0 for both runs.

| Depth | Papers per question | Hits | Mean recall |
|---|---:|---:|---:|
| 4 | 10–12 | 4/4 | 1.00 |
| 8 | 21–24 | 4/4 | 1.00 |

Depth 8 nearly doubles the papers with no recall gain, so the default stays 4.
Fixed queries scoring 4/4 while generated queries scored 1/4 points at query wording
as the next target (TD-13).

### Passage-selection samples (2026-12-01)

**Keyword-overlap selector (pre-ADR-0006).** One real PDF (`2202.12508`, deep
supervision for GNNs) was downloaded and extracted. For the question "How does deep
supervision address over-smoothing in graph neural networks?", the three selected
passages came from the method section, the empirical evaluation, and the conclusion.
Before numbered-section inference, two of three came from related work.

**Hybrid BM25 + dense (ADR-0006).** Two extracted texts already on disk
(`1911.08941`, `2506.22084`), same question, real `all-MiniLM-L6-v2` weights. 80 chunks
scored; `1911.08941` produced 51 chunks tagged abstract 1 / method 9 / experiments 5 /
conclusion 1 / other 35, and its three selections were one introduction chunk plus the
method and results chunks. Top score `0.9285` (`bm25=1.000`, `dense=0.486`,
multiplier `1.25`). The survey `2506.22084` exposed a heading-heuristic limit: bold
list items such as `non-linear activation` were read as headings, so its chunks were
tagged `other` (KI-07). Neither sample is a scored evaluation, and neither ran the
full `--ask --full-text` path with PDF downloads and an LLM.

### Field-query spot check (2026-12-01)

| Query | Top result |
|---|---|
| `ti:"attention is all you need"` | `1706.03762v7` Attention Is All You Need |
| `au:goodfellow ti:"generative adversarial networks"` | `1406.2661v1` Generative Adversarial Networks |

Both requests exited 0. These are spot checks, not a retrieval baseline.

## 4. Partially implemented / needs verification

| Item | State |
|---|---|
| `--answers` evaluation baseline | Recorded 2026-12-01 on 3 GNN questions (coverage 2/8, support 0.67) and 4 cross-domain questions (coverage 1/4, support 0.60). No full 18-question answer run. |
| PDF extraction quality on real papers | One real paper extracted for a passage sample; broad quality not measured |
| Summaries on live papers | Unit-tested with fakes; no live `--summarize` run recorded |
| End-to-end `--full-text` | Hybrid selection sampled live on two extracted texts; no live `--ask --full-text` run with downloads and an LLM recorded |
| Citation checker accuracy | Works but errs both ways; no quantitative calibration |
| Checker coverage | Partial replies are visible; empty replies are retried, then skipped |
| Model selection | Model recorded in new logs; no pinned model and old logs lack it |

## 5. Not implemented

- Web/desktop UI, server, REST API.
- Database, ORM, migrations (JSON files only).
- User accounts, auth, multi-user support.
- Additional paper sources (Semantic Scholar, OpenAlex, PubMed).
- Packaging (`pyproject.toml`), CI, linters, type checking.
- License decision (`README.md` says "To be decided").
- Docker/deployment artifacts.

## 6. Verification performed

| Check | Command | Result |
|---|---|---|
| Full test suite | `python -m pytest -q` | 195 passed, exit 0 |
| Live follow-up | two-turn `--ask ... --follow-up --log` | exit 0, fields confirmed |
| Live evaluation, no keys | `GROQ_API_KEY= GROQ_MODEL= ... --limit 1` | exit 0, recall 0.50 |
| Live `--answers` coverage | `python -m researchos.evaluation --answers --limit 3` | exit 0, coverage 0.25, support 0.67, 0 unchecked |
| Cross-domain `--answers` | `... --file data/eval-cross-domain.json --answers` | exit 0, coverage 0.25, support 0.60, 5 unchecked |
| Retrieval depth | `... --file data/eval-cross-domain.json --per-query 4 / 8` | both 4/4 hits, recall 1.00 |
| Passage sample | real PDF `2202.12508` | method/evaluation/conclusion excerpts |
| Hybrid selection sample | two extracted texts, real MiniLM weights | 80 chunks scored; method/results chosen; scores logged |
| Live field queries | `ti:"attention..."`, `au:goodfellow ti:"..."` | canonical papers first |
| Generated-query retrieval | `... --file data/eval-cross-domain.json --generated-queries` | exit 0, 4/4 hits, mean recall 1.00 |
| Full-set generated queries | `... --generated-queries` (18 questions) | exit 0, 13/18 hits, mean recall 0.65 |
| Test inventory | `grep -c '^def test_' tests/*.py` | 195 functions in 15 files |
| Environment | `python -V` | 3.14.5 |
| Working tree | `git status --short` | clean after the current commit |

Not run: `--summarize`, end-to-end `--ask --full-text`.

## 7. Current risks

1. **Unjudged claims**: now visible, and empty checker replies are retried; claims can
   still be skipped by the model.
2. **Evaluation sample size**: answer coverage and support are recorded on 3 GNN and
   4 cross-domain questions; no full 18-question answer run.
3. **Generated queries still trail fixed queries**: on all 18 questions they score
   13/18 hits and mean recall 0.65, against 18/18 and 0.88 for fixed queries. The 4/4
   cross-domain result covers four questions whose landmark titles the model knows
   exactly.
4. **Multi-paper questions get one field query**: four questions expect 2–6 papers and
   scored 0/6, 1/2, 1/4, and 0/3, because the planner emits a single `ti:` clause
   (TD-28).
5. **Exact titles are brittle**: a misremembered word returns zero papers, measured
   for `ti:"An Image is Worth 16x16 Pixels"` (real title ends `Words`) and
   `ti:"Generative Adversarial Nets"` (arXiv title is `Networks`). The prompt asks the
   model to use a plain phrase when unsure, but it still chose a title in both cases
   (TD-27).
6. **Unverified live paths**: `--summarize` and end-to-end `--full-text`.
7. **No packaging/CI**: regressions are caught only when someone runs pytest.
8. **Hybrid retrieval cost**: the top 5 papers can add ~15,000 characters of excerpts
   to the answer prompt (vs ~4,800 before), and `--full-text` now imports `torch` and
   downloads a ~90 MB model on first use. Without it, ranking degrades to BM25 + section
   weights (KI-26).

## 8. Recommended next milestone

Live-verify `--ask --full-text` end to end under the new pipeline and `--summarize`
(TD-25): the selection stage is sampled, but the full path with PDF downloads and an
LLM is not. Then improve generated queries on the measured failure modes: recover when
a `ti:` field query returns no papers (TD-27) and allow more than one field query for
multi-paper questions (TD-28). TD-12, TD-13, TD-14, and TD-26 are closed.
