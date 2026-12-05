# ResearchOS — Project Context

Last updated: 2026-12-02. This file is a stable overview. For live status see
`CURRENT_STATUS.md`; for the latest session see `HANDOFF.md`.

## 1. Purpose

ResearchOS is an autonomous academic research assistant that runs locally. It has a
command-line interface and an optional localhost web UI. Given a research question, it
plans arXiv searches, retrieves papers, optionally reads parts of their full text,
writes a short cited answer, and checks each citation's supporting quote against the
source text.

The project exists to make literature triage faster and more honest: every claim in
an answer should be traceable to a retrieved paper, and the system should say
"could not verify" rather than silently trusting an LLM.

## 2. Objectives

- Retrieve relevant arXiv papers for a natural-language research question.
- Produce concise answers grounded only in retrieved sources, with numbered citations.
- Verify that quoted evidence actually appears in the cited paper.
- Make runs inspectable after the fact (JSON run logs).
- Measure retrieval and citation quality on a repeatable golden set.
- Stay small: one CLI, a local web UI, a handful of modules, and no infrastructure.

Non-goals (not implemented, not currently planned as part of the core):

- A hosted service, user accounts, or multi-user operation.
- A relational database.
- Exhaustive literature review or full-paper comprehension.
- Guaranteed factual correctness; the citation checker reduces but does not remove
  the need for human judgment.

## 3. Stack

| Concern | Choice | Notes |
|---|---|---|
| Language | Python 3.10+ | Audited on 3.14.5 |
| Interface | `argparse` CLI plus a localhost web UI | `researchos`, `researchos-eval`, `researchos-web`, `python -m` |
| Web server | Python `ThreadingHTTPServer` + vanilla HTML/CSS/JS | No framework, build step, or Node.js (ADR-0008) |
| Paper source | arXiv Atom API | `requests`, XML parsed with `xml.etree` |
| PDF text | `pypdf` | Scanned PDFs yield no text |
| LLM | Groq chat-completions | Single client module; model named in `.env` |
| Storage | JSON files under `data/`; web conversations in memory | No database, no migrations |
| Tests | `pytest` | 264 tests, no network or API key needed |
| Config | `python-dotenv` | `.env` at repo root, never committed |

Dependencies (`pyproject.toml`): `python-dotenv`, `requests`, `pypdf`, `rank-bm25`,
`sentence-transformers`; `pytest` is the `dev` extra. The last runtime dependency pulls
in `torch` and downloads `all-MiniLM-L6-v2` on first use; retrieval degrades to BM25 if
it is unavailable. `requirements.txt` is a one-line editable-install alias.

## 4. What the user sees

Five CLI capabilities, all in `researchos/main.py`:

1. **Search** arXiv by exact phrase or via the agent's all-words queries; print,
   save, and reload results.
2. **Download** PDFs and **extract** text into local caches.
3. **Summarize** papers with Groq (cached per paper).
4. **Ask** a research question (`--ask`) with optional full-text excerpts,
   verified evidence display, run logging, and interactive follow-ups.
5. **Evaluate** generated-query retrieval and citation quality over `eval/questions.json`
   (dev) and `eval/heldout.json` (held-out).

The optional web UI (`researchos/web.py`, `researchos/webui/`) offers the same ask and
follow-up flow in a browser: a classic editorial layout, numbered citations, per-turn
source lists, a session source rail, evidence lines, and a claim-level citation-check
panel with verdicts, verified/rejected quotes, and unchecked claims. It is
localhost-only and keeps conversations in memory.

## 5. Architecture at a glance

```
CLI (main.py)                    Web UI (web.py + webui/)
 ├── ingestion/arxiv_client.py      arXiv query building, retries, XML parsing
 ├── ingestion/pdf_downloader.py    PDF fetch, filename safety, caching, delay
 ├── processing/pdf_text.py         PDF -> text (pypdf)
 ├── processing/passages.py         section detection/weights, legacy keyword selection
 ├── processing/chunking.py         section-tagged ~1,000-char chunks with overlap
 ├── processing/hybrid.py           BM25 + dense ranking with section multipliers
 ├── processing/summarizer.py       per-paper LLM summary + cache
 ├── agents/research_agent.py       --ask pipeline and follow-up sessions
 ├── agents/citations.py            pure citation parsing/renumbering/verdicts
 ├── llm/groq_client.py             the only code that calls the LLM
 ├── storage/json_store.py          Paper lists as JSON
 ├── storage/run_store.py           ResearchRun logs as JSON
 └── evaluation.py                  golden-set harness
```

Dependency direction is one-way: `main`, `evaluation`, and `web` depend on feature
modules; feature modules depend on `models`, `config`, and `llm`; no feature module
imports an interface module. `agents/citations.py` is pure and has no I/O. The web
frontend is static and talks only to the JSON API.

Details: `ARCHITECTURE.md` and `DATA_FLOW.md`.

## 6. Key concepts and vocabulary

| Term | Meaning |
|---|---|
| **Paper** | Immutable record: title, authors, abstract, arXiv abstract URL. No PDF field. |
| **Query phrase** | A short arXiv search phrase generated for `--ask` (up to five per question); may be a complete-title `ti:` field query for a landmark paper. |
| **Source** | A retrieved paper, numbered in the prompt and in the answer. |
| **Chunk** | A section-tagged ~1,000-character piece of a paper's full text; the unit the hybrid ranker scores. |
| **Claim line** | A line of the answer containing at least one citation marker. |
| **Verdict** | `SUPPORTED`, `PARTIAL`, `UNVERIFIED`, or `UNSUPPORTED` for a claim. |
| **Judgement** | The checker LLM's raw verdict + per-source quotes, before code verification. |
| **Result** | Final verdict after code verifies each quote appears in the cited source. |
| **Session** | A first question plus loaded papers/excerpts, reused by follow-ups. |
| **Run log** | JSON snapshot of one `--ask` run in `data/runs/`. |
| **Golden set** | `eval/questions.json`: question and expected arXiv IDs (no tuned queries). `eval/heldout.json` is the disjoint check set. |

Verdict precedence (implemented in `agents/citations.py`):

1. Checker says `UNSUPPORTED` → `UNSUPPORTED`.
2. No cited source has a code-verified quote → `UNVERIFIED`.
3. Some cited sources lack a verified quote → `PARTIAL`.
4. Otherwise the checker's verdict stands.

## 7. On-disk state (all under `data/`, gitignored)

| Path | Contents |
|---|---|
| `data/searches/` | Saved search results (`Paper` JSON list) |
| `data/pdfs/` | Downloaded PDFs, named by arXiv ID |
| `data/text/` | Extracted text, one `.txt` per PDF |
| `data/summaries/` | Cached LLM summaries, one `.txt` per paper |
| `data/runs/` | JSON run logs from `--ask --log` and follow-up turns |

Caches are keyed by arXiv ID; delete a file to regenerate it. See
`DATABASE_SCHEMA.md` for exact JSON shapes. Web conversations are **not** in this table:
they live in process memory and are lost on restart or eviction.

## 8. Configuration

`researchos/config.py` loads `.env` at import time and exposes paths plus:

- `GROQ_API_KEY` — required for `--ask`, `--summarize`, and evaluation (generated
  queries are the default; `--answers` always uses them).
- `GROQ_MODEL` — required for the same; the project does not pin a default model.

Use `.env.example` as the template. Never commit `.env`.

## 9. Maturity and audience

The project is early-stage but functional: search, download, extract, summarize,
ask, follow-ups, a local browser UI, logs, and evaluation all exist and are tested. It
is a single-user, local tool. There is no CI, linting, or license decision yet.

The documentation assumes a technically competent reader who has never seen this
repository and has no access to prior chat history.

## 10. Document map

All project documentation except `../AGENTS.md` and `../README.md` lives in
`docs/`.

- `../README.md` — user-facing setup and usage.
- `../AGENTS.md` — rules for agents.
- `IMPLEMENTATION_PLAN.md` — phased roadmap and dependencies.
- `CURRENT_STATUS.md` — what is actually implemented now.
- `HANDOFF.md` — last session's state and next steps.
- `CHANGELOG.md` — significant changes over time.
- `TODO.md` — outstanding work and technical debt.
- `ARCHITECTURE.md`, `DATA_FLOW.md`, `DATABASE_SCHEMA.md`, `API_SPEC.md`,
  `TESTING.md`, `EVALUATION.md`, `KNOWN_ISSUES.md`, `SECURITY.md`, `DEPLOYMENT.md` —
  deep reference.
- `DECISIONS/` — architecture decision records.
