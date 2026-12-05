# ResearchOS — Implementation Plan

Status: **proposed roadmap**, reviewed 2026-11-30. It describes intended work, not
shipped features. For what exists today see `CURRENT_STATUS.md`. Update this file
when priorities change; record structural choices as ADRs.

## Planning principles

- Ship small, testable milestones; each one should leave the repository green.
- Prefer improving answer trustworthiness over adding surface area.
- No hosted infrastructure (auth, database, deployment) until the local tool is boring.
  Local interfaces stay thin adapters over the same pipeline.
- Every milestone needs an explicit acceptance check that can be verified locally.

## Phase 0 — Documentation baseline (complete)

**Goal:** any competent agent can resume work from the repository alone.

**Deliverables:** `../AGENTS.md`, `context.md`, `IMPLEMENTATION_PLAN.md`,
`CURRENT_STATUS.md`, `HANDOFF.md`, `CHANGELOG.md`, `TODO.md`, and the deep-reference
set in `docs/`, including `DECISIONS/` ADRs.

**Acceptance:** files exist, facts match the code, no secrets, commands in
`TESTING.md` work. **Status: done (this audit).**

## Phase 1 — Stabilize the follow-up feature (complete)

Follow-up sessions are committed, covered by tests, live-verified, and their log
semantics are decided and locked by a test.

| ID | Work | Depends on | Acceptance | Status |
|---|---|---|---|---|
| P1.1 | Commit the follow-up implementation and tests | — | Clean tree; suite green | **Done** (172 tests today) |
| P1.2 | Live smoke test of `--ask ... --follow-up` with a real key | P1.1 | Two turns answer from the same sources; no re-search; sources printed per turn | **Done** (2026-12-01) |
| P1.3 | Test follow-up error paths (`LLMError` continues loop, EOF/Ctrl-C exits, `--follow-up` without `--ask`) | P1.1 | Tests cover each path; suite green | **Done** |
| P1.4 | Decide log semantics for follow-up turns (session-wide vs turn-specific papers) | P1.1 | ADR or note; behavior documented in `DATABASE_SCHEMA.md` | **Done** (ADR-0005) |

The live run exposed partial checker parsing (3 of 6 claims unchecked). That gap is
now visible in the CLI and run logs (TD-09 closed), and `--answers` evaluation keeps
unchecked claims in the support-rate denominator. A first answer baseline is recorded;
answer coverage is now measured too.

## Phase 2 — Retrieval quality (in progress)

The headline evaluation now uses LLM-generated queries, because that is the path
`--ask` runs. The old fixed-query baseline (18/18 hits, mean recall 0.88) measured
human-tuned strings and is diagnostic history only. The 2026-12-06 dev run with the
title-priority ranking records **13/17 hits, mean recall 0.71, recall@10 0.69, MRR@10 0.50,
nDCG@10 0.50** (one question failed on Groq's daily token limit); the same-day pre-fix
run scored recall@10 0.56, MRR 0.14, nDCG 0.24. A later duplicate-promotion fix moved
RAG and diffusion to rank 1 in a six-question fixed-query diagnostic; it is not yet in
a generated-query run. Held-out remains 2026-12-05 (7/8, 0.88) until it is re-run.
Multi-paper questions still miss their specific expected papers, so TD-27/TD-28 stay
open.

| ID | Work | Depends on | Acceptance |
|---|---|---|---|
| P2.1 | Author/title-aware arXiv search (`au:`, `ti:` variants) | Phase 1 | **Done 2026-12-01:** `build_query` supports `au:`/`ti:`/`abs:` with quoted values and hyphen variants; tests added; live checks returned the original Transformer and GAN papers first. |
| P2.2 | Re-run `--per-query 8` experiment and record results | P2.1 optional | **Done 2026-12-01:** depth 8 added no recall over 4 on the cross-domain subset (both 4/4, mean recall 1.00) and nearly doubled papers; default stays 4. |
| P2.3 | Improve query generation prompt with the failure cases from `context.md` history | — | **Done 2026-12-01:** prompt demands specific technical phrasing and complete-title `ti:` queries; generated-query retrieval on the cross-domain subset went from 1/4 to 4/4 (mean recall 1.00). TD-13 closed; TD-26 extends the measurement to all 18 questions. |
| P2.4 | Add a retrieval regression check that does not require network (fixture-based) | P2.1 | Test fails if query building regresses |
| P2.5 | Measure query recovery and multi-title planning on live arXiv | P2.1, P2.3 | **Measured 2026-12-06:** dev 13/17 (title priority + deeper fetch), held-out 7/8 (2026-12-05). Exact-title prioritization lifted recall@10 0.56 → 0.69, MRR 0.14 → 0.50, nDCG 0.24 → 0.50. Duplicate promotion moved RAG and diffusion to rank 1 in the six-question diagnostic (recall@10 0.79, MRR 1.00). Multi-paper questions remain 0/6, 0/3, 2/4, 1/2, so TD-27/TD-28 stay open. |

**Risk:** arXiv relevance ranking is external and unstable; treat changes as
experiments with recorded numbers, not guarantees.

## Phase 3 — Answer and citation quality (in progress)

| ID | Work | Depends on | Acceptance |
|---|---|---|---|
| P3.1 | Answer-coverage metric: did the answer use the expected papers? | Phase 2 | **Done 2026-12-01:** `evaluation.py` reports per-question and aggregate coverage, names uncited papers, and is unit-tested; live coverage baselines 2/8 on GNN and 1/4 cross-domain. |
| P3.2 | Record an `--answers` baseline (support rate, verdict counts) | P3.1 | **Done 2026-12-01:** four runs recorded (two GNN, one cross-domain, plus the pre-coverage run); details and model/date in `EVALUATION.md`. |
| P3.3 | Improve full-text passage selection (section-aware, not only keyword overlap) | — | **Done 2026-12-01:** method/results weights, numbered method inference, abstract skipped; real-PDF sample moved to method/evaluation/conclusion excerpts. |
| P3.4 | Checker robustness: handle partial parses, print rejected quotes optionally | — | **Mostly done:** unchecked claims are named/logged; rejected quotes shown with `--show-evidence` and logged; empty replies retried (TD-08 closed, 2026-12-01). Parser still accepts only well-formed verdict lines. |

**Constraint:** the checker is an LLM; improvements must be measured, not asserted.

## Phase 4 — Engineering hygiene (in progress)

| ID | Work | Depends on | Acceptance |
|---|---|---|---|
| P4.1 | Choose and add a license | — | `LICENSE` file; README updated |
| P4.2 | Add `pyproject.toml` with project metadata and pytest config | Phase 1 | **Done 2026-12-02:** metadata, runtime deps, `dev` extra, pytest config, and console scripts added; editable install verified; `python -m` unchanged. |
| P4.3 | Add CI (install, `pytest`) on the default branch | P4.2 | CI runs green on a pull request |
| P4.4 | Add lint/format tooling only if the project wants it | P4.2 | One command, documented, green |
| P4.5 | Pin/record the model used for reported evaluations | — | Evaluation docs state model and date |

## Phase 5 — Product expansion (in progress)

The local web UI shipped on 2026-12-02 (ADR-0008): a stdlib `ThreadingHTTPServer`, a
JSON session API, and a vanilla HTML/CSS/JS frontend that reuses `ResearchSession` and
`answer_question()`. A live first question and follow-up were verified in Chromium on
2026-12-04; the remaining web gap is conversation persistence (TD-32).

| ID | Work | Depends on | Acceptance |
|---|---|---|---|
| P5.1 | Local browser UI for ask + multi-turn follow-ups | Phase 1 | **Done 2026-12-02:** `researchos-web`, in-memory sessions, sources/evidence rendering, tests, manual static/API check |
| P5.2 | Persist conversations across server restarts | P5.1 | Conversation survives restart; storage format and cleanup defined in an ADR |
| P5.3 | Additional paper sources (Semantic Scholar, OpenAlex, PubMed) | Phase 2 | New ingestion module returns `Paper`; dedupe handles non-arXiv IDs; ADR |
| P5.4 | Structured extraction (methods, datasets, results) instead of prose summaries | Phase 3 | Schema, tests, and recorded quality check |
| P5.5 | Hosted/multi-user deployment | P5.1, P5.2 | Auth, TLS, isolation, secret management, cost controls, and a deployment ADR |

Do not implement P5.5 by exposing the current server: it has no authentication.

## Dependency summary

```
Phase 0 (done) ── Phase 1 ── Phase 2 ── Phase 3
                      └────── Phase 4 (partly independent)
                      └────── Phase 5 (web UI done; persistence/hosting open)
```

## How to update this plan

1. Change status here only when the acceptance check has actually been run.
2. Move completed work into `CHANGELOG.md`; remove it from `TODO.md`.
3. If a milestone is dropped, say why in `CHANGELOG.md` or an ADR.
