# ResearchOS — Session Handoff

Handoff date: **2026-12-06**. This is the latest handoff. Read
`CURRENT_STATUS.md` for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Build real evaluation infrastructure and a working product: record live generated-query
scores with honest metrics, diagnose why correct papers were retrieved but ranked
outside the budget, and fix the ranking without tuning on `eval/heldout.json`.

## 2. Work completed

- **Evaluation harness.** `python -m researchos.evaluation` now supports:
  - `--judge`: an LLM grades every retrieved paper as relevant or not, adding precision
    and precision@k over the actual pool. Judge errors are reported per question and do
    not discard retrieval metrics.
  - `--show-papers`: prints every retrieved title and URL for diagnosis.
  - `--output PATH`: writes a JSON run record with timestamp, package version, model,
    options, summary, and per-question queries, papers (with relevance when judged),
    metrics, and errors. `print_summary()` and `write_report()` share one
    `summary_data()` computation.
- **Ranking fix (root cause found).** Correct `ti:` hits were being pushed out of the
  top-10 budget by earlier broad queries. `gather_papers()` now places papers from an
  exact-title query at the front when their title actually matches, and promotes a paper
  that a broad query found first instead of skipping it as a duplicate. Title queries
  also fetch 10 results instead of 4 and sort exact-title matches first before
  truncating, because arXiv sometimes ranks a newer phrase-containing paper above the
  exact paper.
- **Planner hygiene.** `generate_queries()` normalizes Unicode dashes (U+2010–U+2015,
  U+2212) to `-` and collapses whitespace. The final dev run planned
  `deep graph neural networks over‑smoothing` with a non-breaking hyphen.
- **Live dev evaluations with `--judge`** (same day, same model, `--delay 15`):
  - Pre-ranking-fix: 18/18 completed, 16/18 hits, mean recall 0.80, recall@10 0.56,
    MRR@10 0.14, nDCG@10 0.24, precision 0.44, precision@10 0.44.
  - Title hits fronted (v1): 18/18, 14/18 hits, 0.72 recall, recall@10 0.61, MRR 0.41,
    nDCG 0.43.
  - Final (fronted + deeper title fetch): 17/18 completed, 13/17 hits, 0.71 recall,
    recall@10 0.69, MRR 0.50, nDCG 0.50, precision 0.44, precision@10 0.47. The last
    question failed on Groq's daily token limit (HTTP 429) before planning.
  - Transformer, RAG, PPO, Graph-attention, and Anderson-localization moved to rank 1;
    RAG judged precision is 1.00.
- **Controlled diagnostic.** The pre-fix queries for six affected questions were rerun
  with `--fixed-queries` (no LLM), isolating the ranking change. Pooled recall stayed
  0.83, while hits@10 rose 1/6 → 4/6, recall@10 0.17 → 0.46, MRR@10 0.02 → 0.67, and
  nDCG@10 0.05 → 0.50. Topology, GNN-architectures, transformer, and RLHF moved to
  rank 1. RAG and diffusion stayed outside the budget because broad queries found them
  first and the later title query was skipped as a duplicate.
- **Duplicate-promotion verification.** Rerunning the same six query sets after the
  promotion fix moved RAG from 11 to 1 and diffusion from 14 to 1. The diagnostic then
  scored 6/6 hits@10, recall@10 0.79, MRR@10 1.00, nDCG@10 0.83, with pooled recall
  still 0.83. Results are in `EVALUATION.md`.
- **Web server** was restarted on `127.0.0.1:8765` with the venv code. `/api/health`
  returned 200 `{"status":"ok","groq_configured":true,"model":"openai/gpt-oss-120b"}`,
  `/` returned 200, and the port was released after the check. No live web ask was made
  this session (Groq daily token limit).
- **Docs.** `EVALUATION.md` has pre-fix and final dev tables, verbatim queries, the
  ranking comparison, and the controlled diagnostic. `CURRENT_STATUS.md`, `CHANGELOG.md`,
  `TODO.md`, `IMPLEMENTATION_PLAN.md`, `README.md`, `TESTING.md`, `ARCHITECTURE.md`,
  `DATA_FLOW.md`, `API_SPEC.md`, `KNOWN_ISSUES.md`, and ADR-0007 were updated.

## 3. Files created or modified in this session

- `researchos/evaluation.py` — relevance judge, JSON run records, `--show-papers`,
  shared summary computation, judge fields in `EvalResult`/`result_data`.
- `researchos/agents/research_agent.py` — exact-title priority, deeper title fetch and
  exact-first sort, Unicode dash normalization.
- `tests/test_evaluation.py` — 12 new tests (37 total).
- `tests/test_research_agent.py` — 6 new tests (44 total).
- `docs/EVALUATION.md`, `docs/CURRENT_STATUS.md`, `docs/CHANGELOG.md`, `docs/TODO.md`,
  `docs/HANDOFF.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/KNOWN_ISSUES.md`,
  `docs/TESTING.md`, `docs/ARCHITECTURE.md`, `docs/DATA_FLOW.md`, `docs/API_SPEC.md`,
  `docs/context.md`, `README.md`, `docs/DECISIONS/ADR-0007-generated-query-evaluation.md`.

No files were deleted. No dependency or public CLI contract was removed; the evaluation
CLI gained flags only. `gather_papers()` ordering changed (documented), but its
signature did not.

## 4. Current implementation state

- CLI, web UI, packaging, and module invocation work as before.
- Evaluation records are durable only when `--output` is passed; otherwise logs still go
  to a temporary directory and are deleted.
- `--judge` needs `GROQ_API_KEY`/`GROQ_MODEL` even with `--fixed-queries`.
- The title-priority ranking behavior is live-verified on dev; the held-out set has not
  been re-run on it. Duplicate promotion is verified in the six-question fixed-query
  diagnostic; Unicode-dash normalization is unit-tested. Neither is yet in a
  generated-query run.
- The multi-paper GNN questions still miss their specific expected papers: 0/6, 0/3,
  2/4, 1/2. Exact-title priority helps when the planner names the right title; it cannot
  help when the planner invents a title or the expected papers are never named.

## 5. Verification executed (actual results)

| Command / check | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **268 passed in 0.15 s**, exit 0 (2026-12-06) |
| Dev eval, pre-fix, `--judge --output` | 18/18, 16/18 hits, recall 0.80, recall@10 0.56, MRR 0.14, nDCG 0.24, precision 0.44 |
| Dev eval, ranking v1 | 18/18, 14/18 hits, recall 0.72, recall@10 0.61, MRR 0.41, nDCG 0.43 |
| Dev eval, title priority + deeper fetch, `--judge --output` | 17/18 (Groq TPD), 13/17 hits, recall 0.71, recall@10 0.69, MRR 0.50, nDCG 0.50, precision 0.44 |
| Controlled fixed-query diagnostic, 6 questions | Pooled recall 0.83 unchanged; hits@10 1/6 → 4/6, recall@10 0.17 → 0.46, MRR 0.02 → 0.67, nDCG 0.05 → 0.50; per-question results in `EVALUATION.md` |
| Duplicate-promotion diagnostic, same 6 queries | 6/6 hits@10, recall@10 0.79, MRR 1.00, nDCG 0.83; RAG 11 → 1, diffusion 14 → 1; pooled recall 0.83 |
| Web server health | 200 `{"status":"ok","groq_configured":true}` and index 200 on `127.0.0.1:8765` (2026-12-06) |

Not run this session: live web question, `--summarize`, end-to-end `--ask --full-text`,
post-fix held-out evaluation (Groq daily token limit).

## 6. Outstanding failures

- **Held-out post-fix run is blocked.** Groq returned HTTP 429 for the daily token limit
  (198,804/200,000 used) on the last dev question. Wait for the quota to reset, then run
  `venv/bin/python -u -m researchos.evaluation --file eval/heldout.json --delay 15
  --judge --output data/evals/heldout-2026-12-07.json`. Do not compare it to the
  2026-12-05 held-out run without noting that generated queries vary.
- `rlhf-alignment` missed in the final dev run because the planner invented
  `ti:"InstructGPT: Improving Language Model Alignment..."`; the real title is
  *Training language models to follow instructions with human feedback*.
- `deep-gnn-limits` planned `over‑smoothing` with U+2011. The normalization fix is
  unit-tested but not exercised by a live generated-query run.
- `generative-adversarial-networks` is a title-variant miss: expected `1406.2661` is
  *Generative Adversarial Networks*, while the planner wrote *Generative Adversarial
  Nets*.
- TD-25 remains unverified live: `--summarize` and end-to-end `--ask --full-text`.

## 7. Known bugs and limitations

1. Web conversations are memory-only, capped at 25, and lost on restart (TD-32).
2. The web server has no auth and must stay on localhost.
3. Generated queries vary at temperature 0.2; pooled recall is a sample, not a
   controlled comparison. Use the same-query diagnostic when isolating ranking changes.
4. arXiv retry/backoff can make an evaluation look hung; the client prints nothing while
   waiting. Check the process and `Searching arXiv for:` lines before restarting.
5. Groq free-tier daily token limits can stop a run mid-set; the run record reports the
   failed question instead of scoring it zero.
6. `--judge` sees only title and abstract (700 chars), so precision is topical, not a
   full-text judgement.
7. Multi-paper golden questions demand specific papers that a generic question does not
   name; exact-title priority cannot recover titles the planner never emits.

## 8. Exact next steps

1. After the Groq quota resets (daily, UTC), run the held-out evaluation with `--judge`
   and `--output`, record it in `EVALUATION.md`, and compare ranking metrics separately
   from pooled recall.
2. Run TD-25 live:
   `venv/bin/python -m researchos.main --ask "<question>" --full-text --show-evidence
   --log`, then `--summarize` on a downloaded paper. Record exit codes and excerpts.
3. Re-check the Unicode dash normalization with a live planner run (it needs Groq).
4. Diagnose the remaining multi-paper misses with `--show-papers`; do not tune on
   `eval/heldout.json`.
5. Commit and push only when asked. All changes remain uncommitted at HEAD `cb9b814`.

## 9. Important decisions

- **No new ADR.** Exact-title priority, duplicate promotion, deeper title fetch, and dash
  normalization are ranking/robustness fixes inside the existing retrieval contract
  (ADR-0007); they do not change architecture, dependencies, or the public CLI.
- Golden-list precision is still not computed by default; `--judge` is the explicit
  opt-in that supplies pool-level labels.
- Exact-title priority only promotes papers whose title coverage meets the existing
  `TITLE_MATCH_THRESHOLD` (0.75); weak/near-miss titles are not promoted.
- A failed question stays an explicit error (exit 1) and is excluded from means; it is
  not silently scored as zero.

## 10. Information to avoid repeating work

- Do not claim a held-out improvement from the 2026-12-06 work; held-out was not rerun.
- Do not compare pooled recall across generated-query runs as if it were controlled;
  the planner output differs. Use recall@10/MRR/nDCG and the fixed-query diagnostic.
- The pre-fix 2026-12-06 run (16/18, 0.80) is not the current code; the latest scored
  run is 13/17, 0.71, with much better ranking metrics. Duplicate promotion is verified
  in the six-question fixed-query diagnostic (RAG and diffusion to rank 1); dash
  normalization is unit-tested. Neither is in a scored generated-query run yet.
- `--delay 15` is the working pace after heavy use; `--delay 5` hit 429 on 2026-12-05.
- The web UI health/index were re-verified on 2026-12-06, but no live question was run;
  the last live question is 2026-12-04.
- Current suite: **268** (37 evaluation, 44 research-agent, 33 web tests).
