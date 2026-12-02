# ResearchOS — Session Handoff

Handoff date: **2026-12-02**. This is the latest handoff. Read `CURRENT_STATUS.md`
for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Add `pyproject.toml` packaging (TD-16) so the project can be installed editable and
exposes `researchos` / `researchos-eval`, without changing the existing `python -m`
invocation. The earlier retrieval-evaluation work remains blocked by the arXiv API 403;
no new retrieval score exists.

## 2. Work completed

- **Packaging (TD-16, 2026-12-02).** Added `pyproject.toml` with setuptools metadata,
  runtime dependencies, a `dev` extra for pytest, `testpaths = ["tests"]`, and
  `researchos` / `researchos-eval` console scripts. `requirements.txt` is now
  `-e .[dev]`. Verified an editable install, the requirements alias, both console
  scripts, both `python -m` entry points, and the full test suite. The version stays in
  `researchos.__version__` and is read dynamically.
- **Removed the tuning leak (ADR-0007).** `researchos/evaluation.py` used to read
  `queries` from `eval/questions.json` by default. Those 18 query lists had been tuned
  against the expected papers. Generated queries are now the default;
  `--fixed-queries` is an explicit offline diagnostic; `--generated-queries` is a
  deprecated no-op kept for CLI compatibility.
- **Removed prompt leakage.** The planner prompt used `ti:"attention is all you need"`
  and `ti:"retrieval-augmented generation"` as examples and used GNN/transformer
  phrasing from the golden set. It now uses domain-neutral examples. A test asserts that
  no evaluation topic appears in the prompt.
- **Removed the tuned query arrays** from `eval/questions.json`; the loader still accepts
  `queries` so custom diagnostic files keep working. A test asserts the shipped dev set
  has none.
- **Added a disjoint held-out set**, `eval/heldout.json`: 8 questions (LoRA,
  chain-of-thought, CLIP, batch normalization, dropout, Whisper, BERT, GPT-3). Tests
  assert disjoint IDs/questions and no tuned queries.
- **Real retrieval improvements** in `agents/research_agent.py`:
  - up to 5 planned queries, up to 3 complete-title `ti:` queries for multi-paper
    questions, dedupe across singular/plural and field-equivalent repeats;
  - `relax_query()` turns a failed query into plain content words;
  - `_needs_recovery()` triggers on an empty result or a `ti:` result whose best title
    coverage is below `TITLE_MATCH_THRESHOLD`;
  - the relaxed query is searched with `match="any_words"` (OR), and candidates are
    reranked by title/abstract coverage before replacing the weak set;
  - `gather_papers()` paces every request, including recovery, by `--delay`.
- **arXiv client (`ingestion/arxiv_client.py`)**: added `match="any_words"`, a
  `User-Agent` header, and `ArxivBlockedError` for HTTP 403 (not retried as a 429).
- **Evaluation metrics (`evaluation.py`)**: `Ranking` + `measure_ranking()` compute
  pooled recall, recall@k, MRR@k, and binary nDCG@k. `--top-k` defaults to 10. The
  per-question and summary output print all of them. Precision is intentionally absent
  because the expected lists are incomplete qrels.
- **Tests**: 16 new tests (211 total). They cover `any_words` construction, the 403
  path, generated-by-default vs `--fixed-queries`, the tuned-query-free dev set, held-out
  disjointness, ranking arithmetic, 5-query planning, plural dedupe, and three recovery
  scenarios (empty title, near-miss title, strong title no retry).
- **Docs**: rewrote `EVALUATION.md`, updated `../README.md`, `API_SPEC.md`,
  `ARCHITECTURE.md`, `DATA_FLOW.md`, `TESTING.md`,
  `KNOWN_ISSUES.md`, `DEPLOYMENT.md`, `DECISIONS/README.md`,
  `context.md`, `IMPLEMENTATION_PLAN.md`, `CURRENT_STATUS.md`, `TODO.md`, `CHANGELOG.md`,
  and added `DECISIONS/ADR-0007-generated-query-evaluation.md`.
- **Documentation layout (2026-12-02)**: moved `CHANGELOG.md`, `CURRENT_STATUS.md`,
  `HANDOFF.md`, `IMPLEMENTATION_PLAN.md`, `TODO.md`, and `context.md` into `docs/`.
  `../AGENTS.md` stays at the repository root so agent tooling auto-loads it, and the
  repository root now has only the root README plus `../AGENTS.md`.

## 3. Files modified in this session

- `pyproject.toml` — new; project metadata, dependencies, dev extra, scripts, pytest
  config, dynamic version.
- `requirements.txt` — now `-e .[dev]`.
- `.gitignore` — ignores `*.egg-info/`, `build/`, and `dist/`.
- `researchos/evaluation.py` — generated-query default, `--fixed-queries`,
  `--top-k`, `Ranking`/`measure_ranking`, budgeted output, credential rules.
- `researchos/agents/research_agent.py` — `MAX_QUERIES=5`, planner prompt,
  `relax_query`, coverage/overlap scoring, recovery, pacing, requested-query dedupe.
- `researchos/ingestion/arxiv_client.py` — `any_words`, `USER_AGENT`,
  `ArxivBlockedError`.
- `tests/test_evaluation.py`, `tests/test_research_agent.py`,
  `tests/test_arxiv_client.py` — updated fakes and new coverage.
- `eval/questions.json` — removed stored queries.
- `eval/heldout.json` — new.
- `DECISIONS/ADR-0007-generated-query-evaluation.md` — new.
- `EVALUATION.md` — rewritten for the new default, metrics, and blockers.
- `../README.md`, `../AGENTS.md`, `API_SPEC.md`, `ARCHITECTURE.md`, `DATA_FLOW.md`,
  `TESTING.md`, `KNOWN_ISSUES.md`, `DEPLOYMENT.md`,
  `DECISIONS/README.md`, `context.md`, `IMPLEMENTATION_PLAN.md`,
  `CURRENT_STATUS.md`, `TODO.md`, `CHANGELOG.md`, `HANDOFF.md` — updated.
- `docs/` layout — moved the root status/history docs here; kept `../AGENTS.md` and the
  README at the repository root, and added a root README documentation index.
- A temp planner script was written to `/tmp/planner_check.py`; it is not part of the
  repository.

The ADR-0006 hybrid retrieval work was committed at `bdb9058`. The ADR-0007
generated-query evaluation work was committed at `1233512` and pushed to
`origin/main`. The documentation reorganization was committed at `ec6ea31` and pushed.
The `pyproject.toml` packaging change is **uncommitted** in the working tree.

## 4. Current implementation state

- The package is installable with `pip install -e ".[dev]"`; `researchos` and
  `researchos-eval` work, and `python -m researchos.main` / `python -m
  researchos.evaluation` still work. `requirements.txt` delegates to the same install.
- `--ask` and `--answers` were already using generated queries; now retrieval-only
  evaluation does too. The default evaluation is honest relative to the product path.
- Query recovery and multi-title planning are implemented and unit-tested. They have
  **not** produced a live retrieval score because arXiv blocked the API on this date.
- The old `13/18 hits, mean recall 0.65` baseline is still the last real generated-query
  measurement. Do not claim the recovery work improved it without a new run.
- No existing CLI flag, JSON field, or function signature was removed. `evaluate_question`
  gained keyword arguments with defaults; `requires_llm` gained a `fixed_queries`
  argument with a default.
- `EVALUATION.md` labels all pre-2026-12-02 numbers as historical and not
  comparable to the new metrics.

## 5. Live results

### Planner check (2026-12-02, Groq live, no arXiv)

`generate_queries()` on all 18 dev questions with `openai/gpt-oss-120b`, exit 0.

| Observation | Result |
|---|---|
| Queries per question | 4–5 (18/18) |
| Questions with a `ti:` query | 16/18 |
| Multiple title queries | 5 questions planned 2 `ti:` clauses: `over-smoothing-approaches`, `residual-connections`, `gnn-architectures`, `deep-gnn-limits`, `deep-q-networks` |
| Near-miss titles | `ti:"Generative Adversarial Nets"` (arXiv title ends `Networks`), `ti:"Deep Supervision for Graph Neural Networks"` (likely not the real title) |

The near-miss titles are the reason recovery exists. Full output is in
`/tmp/planner-dev.txt` on this machine; temp files may disappear.

### arXiv API block (2026-12-02)

The evaluator run failed all 18 questions with HTTP 403; exit 1. That log was
`/tmp/researchos-before.txt`. Direct checks:

| Check | Result |
|---|---|
| `export.arxiv.org/api/query` | 403 |
| browser UA + Atom `Accept` + `Accept-Language` | 403 |
| IPv6 | 403 |
| HTTP URL with `-L` | 403 |
| `export.arxiv.org/pdf/1706.03762` | 200 |
| `arxiv.org/abs/1706.03762` | 200 |
| `export.arxiv.org/oai2` | 301 → `oaipmh.arxiv.org`, 200 |

Conclusion: an IP-level robot block on the API path, not a rate limit and not caused by
these changes. No retrieval score exists for 2026-12-02.

## 6. Tests executed and actual results

| Command | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **211 passed**, exit 0 (2026-12-02) |
| `venv/bin/python -m pip install -e ".[dev]" --no-build-isolation` | exit 0, `researchos 0.1.0` (2026-12-02) |
| `venv/bin/python -m pip install -r requirements.txt --no-build-isolation` | exit 0 (2026-12-02) |
| `venv/bin/researchos --help` / `venv/bin/researchos-eval --help` | both exit 0 (2026-12-02) |
| `venv/bin/python -m researchos.main --help` / `-m researchos.evaluation --help` | both exit 0 (2026-12-02) |
| `grep -c '^def test_' tests/*.py` | 211 test functions in 15 files |

The suite is offline: no network, no API key, and no embedding-model download.

## 7. Outstanding failures

- No live retrieval score: `export.arxiv.org` returns 403 from this network.
- TD-27 and TD-28 are implemented and tested, but their acceptance says "on a recorded
  run"; they remain open until arXiv is reachable.
- TD-25 (`--summarize`, end-to-end `--ask --full-text`) remains unverified live.
- No `--answers` run has used the new generated-query default.

## 8. Known limitations

1. The expected-ID lists are a sample, not exhaustive qrels; recall is a lower bound and
   precision is deliberately not reported (KI-28).
2. Generated queries vary at temperature 0.2; a run is a sample, not a benchmark.
3. Query recovery can add noise; it is visible in the printed queries and missing IDs,
   but there is no LLM relevance judge to filter relaxed results.
4. The held-out set has never been run; running it repeatedly and tuning on it would
   destroy its purpose.
5. The planner still emits near-miss titles for papers it half-remembers; recovery is a
   mitigation, not exact-title knowledge.
6. `--answers` and the citation checker remain self-judging and expensive.
7. `--full-text` imports `torch` and downloads a ~90 MB model on first use; without it,
   ranking degrades to BM25 + section weights.

## 9. Exact next steps

1. **When arXiv API access returns**, run the honest default and the held-out set:

   ```bash
   venv/bin/python -m researchos.evaluation --delay 5
   venv/bin/python -m researchos.evaluation --file eval/heldout.json --delay 5
   ```

   Record model, date, per-question query lists, pooled recall, recall@k, MRR@k, nDCG@k,
   and missing IDs in `EVALUATION.md`, `CURRENT_STATUS.md`, and `CHANGELOG.md`.
2. Compare the dev result with the 13/18 (0.65) pre-recovery baseline. Check whether the
   multi-paper questions (`over-smoothing-approaches` 0/6, `topology` 1/2,
   `gnn-architectures` 1/4, `deep-gnn-limits` 0/3) and the near-miss title questions
   improved. Close TD-27/TD-28 only if the recorded run supports it.
3. If the score is still poor, inspect the printed query lists and missing IDs before
   changing code. Do not add question-specific strings, title aliases, or paper IDs to
   prompts or retrieval logic.
4. Run the held-out set once after the dev conclusions are fixed; report it separately.
5. **TD-25**: run `python -m researchos.main --ask "<question>" --full-text
   --show-evidence --log` with real credentials; confirm exit 0 and `passage_scores` in
   the log.
6. Commit the working tree when asked; do not push unasked.

## 10. Important decisions

- Packaging uses `pyproject.toml` (setuptools backend); `requirements.txt` is only an
  editable-install alias. The version remains `researchos.__version__` (dynamic metadata)
  so run logs and package metadata cannot drift.
- Console scripts are additive: `python -m researchos.main` and `python -m
  researchos.evaluation` remain the documented module entry points.
- The evaluation headline must be the product path. Fixed queries are a diagnostic, not
  a score. See ADR-0007.
- No evaluation topic may appear in the planner prompt or in shipped question files as a
  query hint.
- Relevance is binary and judged against expected IDs; unlabelled results are unjudged,
  so precision is not reported.
- Recovery is generic code (content words + OR + coverage rerank), never a title list.
- A 403 is not a zero score: it is an explicit failed question, and it is not retried.
- The held-out set is for one final check, not for iteration.

## 11. Information to avoid repeating work

- Do not re-add `queries` to `eval/questions.json`; a test fails if you do.
- Do not restore evaluation paper titles to the planner prompt; a test fails if you do.
- Do not "fix" the 403 by scraping `arxiv.org/search` or rotating user agents. arXiv asks
  programmatic clients to use `export.arxiv.org`; wait for the block to clear.
- Do not quote an improved generated-query score until a live run is recorded. The only
  current generated-query number is 13/18 (0.65) from 2026-12-01.
- The pre-change test count was 195; the current verified count is **211** in 15 files.
- `data/` is gitignored and holds live artifacts; `eval/` is tracked.
