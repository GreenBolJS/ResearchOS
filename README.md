# ResearchOS

**Ask a research question. Get a short answer grounded in arXiv papers, with citations you can inspect.**

ResearchOS is a local Python research assistant for arXiv. Give it a question and it
plans searches, retrieves papers, optionally reads relevant full-text passages, writes a
short answer with numbered citations, and checks each cited claim against the source. It
has a command-line interface and an optional localhost browser UI.

It is built for literature triage: fast enough to orient you, and honest enough to show
what it found, what it cited, and what it could not verify.

**Status:** early development (`0.1.0`). The CLI, web UI, and evaluation harness are
implemented; **268 offline tests pass**. There is no database, hosted service, or
ResearchOS account. Runtime files stay under `data/`; network requests go to arXiv and
Groq, plus the one-time sentence-transformer model download used by `--full-text`.

**Contents:** [What it does](#what-it-does) · [How it works](#how-it-works) ·
[Install](#install) · [Quick start](#quick-start) · [CLI](#cli-reference) ·
[Web UI](#web-ui) · [Data](#data-and-storage) · [Evaluation](#evaluation) ·
[Tests](#tests) · [Project layout](#project-layout) ·
[Limitations](#limitations-and-safety) · [Troubleshooting](#troubleshooting) ·
[Documentation](#documentation)

## What it does

- **Search arXiv.** Search titles and abstracts by exact phrase, use `ti:`, `au:`, and
  `abs:` fields, sort by relevance or date, and save or reload results as JSON.
- **Download and read papers.** Fetch PDFs, extract their text, and detect empty or
  scanned PDFs.
- **Summarize papers.** Generate a 4–6 sentence summary with Groq, using extracted full
  text when available and the abstract otherwise. Summaries are cached on disk.
- **Answer research questions.** The agent writes 3–5 search queries, gathers and
  deduplicates papers, and produces a short numbered answer that cites its sources.
- **Read beyond abstracts.** With `--full-text`, hybrid BM25 + dense retrieval selects
  the most relevant passages from the top five papers.
- **Check citations.** A second LLM call supplies a supporting quote for each cited
  claim; code verifies that the quote actually appears in the paper. Verdicts are
  `SUPPORTED`, `PARTIAL`, `UNVERIFIED`, or `UNSUPPORTED`.
- **Follow up in the same session.** Follow-ups reuse the papers already loaded, with
  the last two turns as context, and do not search arXiv again.
- **Use a browser UI.** The localhost UI runs the same pipeline, links citations to
  sources, and shows a claim-level citation panel with verified and rejected quotes.
- **Inspect every run.** `--log` writes queries, papers, excerpts, answers, checker
  output, and verdicts to JSON.
- **Measure quality.** The evaluation command scores generated-query retrieval with
  pooled recall, recall@k, MRR, nDCG, optional LLM-judged precision, and optional answer
  coverage/citation support.

## How it works

```text
Research question
      │
      ▼
1. Plan        LLM → 3–5 arXiv queries (broad, specific, and known-title fields)
      │
      ▼
2. Retrieve    search → recover weak/empty queries → deduplicate → rank
      │
      ▼
3. Read        optional: top 5 PDFs → section-aware chunks → hybrid passage ranking
      │
      ▼
4. Answer      short numbered list, using only the retrieved sources
      │
      ▼
5. Verify      renumber citations → checker quotes evidence → code verifies quotes
      │
      ▼
6. Show        answer, sources, verdicts, and optional JSON run log
```

### Planning

The LLM turns the question into three to five short arXiv phrases. It is asked for a
broad topic phrase, a specific task or mechanism, and up to three complete-title `ti:`
queries for landmark papers it recognizes. A partial title can match too many newer
papers, so complete titles are preferred. Planner lines that are chat replies,
questions, empty, or overlong are filtered out; if nothing usable remains, the original
question is used as a fallback. Unicode dashes are normalized to `-`.

### Retrieval

Plain phrases are searched in title/abstract with **AND** semantics; `ti:` and `au:`
target titles and authors directly. Results are deduplicated across queries. If a
phrase returns nothing, or a title query returns only weak title matches, the client
retries with OR semantics and reranks candidates by title/abstract coverage.

Exact-title hits are prioritized. A paper found by a broad query is promoted when a
later title query confirms it, so a strong title hit is not stranded behind newer
papers. All requests, including recovery searches, share the same pacing delay. A
single timed-out query does not abort the whole search; the agent keeps the papers it
already found and only fails if every query fails.

### Full-text reading

With `--full-text`, the five papers whose titles and abstracts best match the question
are downloaded and extracted. Text is split at section headings into roughly
1,000-character chunks with 150-character overlap and tagged as abstract, method,
experiments, or conclusion. Every chunk is scored with a blend of BM25 and dense
sentence embeddings (`all-MiniLM-L6-v2`), multiplied by a section weight that favors
methods and experiments. The three best chunks per paper are used. If the dense model
is unavailable, the system warns and falls back to BM25 plus section weights.

### Answering and citation checking

The answer prompt asks for 120–220 words: a short opening sentence followed by 3–6
numbered items, each with at most two citations. The model is told to use only the
provided sources and to say when the sources do not address part of the question.

Citations are renumbered in order of appearance. A second LLM call checks each cited
line and must quote the supporting phrase. Code then verifies that the quote actually
appears in the cited paper's title, abstract, or excerpts. Quotes the checker supplied
but code could not find are marked `rejected`. Claims the checker skipped are reported
as `unchecked` instead of being silently treated as supported.

A verified quote proves the text exists in the cited paper, not that the paper proves
the claim. Read the evidence for anything important.

### Follow-ups and the web UI

`--follow-up` keeps the first question's papers loaded. Each follow-up is answered from
the same source set with the last two question/answer turns as context; no new arXiv
search is made. The browser UI runs the same first-question and follow-up pipeline,
adds citation links, a session source rail, and a claim-level panel with each verdict,
verified quote, rejected quote, and skipped claim.

## Install

### Requirements

| Requirement | Notes |
|---|---|
| Python | **3.10+**; the audited machine runs 3.14.5 |
| Groq API key | Required for summaries, `--ask`, and generated-query evaluation |
| Network | HTTPS to `export.arxiv.org`, `arxiv.org` (PDFs), and `api.groq.com` |
| Disk | PDFs, text, summaries, and run logs under `data/`; `--full-text` also downloads a sentence-transformer model |

A free Groq key is available at [console.groq.com](https://console.groq.com). The only
secret is `GROQ_API_KEY`; it is read from `.env` and never written to run logs.

### Setup

```bash
git clone https://github.com/GreenBolJS/ResearchOS.git
cd ResearchOS

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

pip install -e ".[dev]"
cp .env.example .env
```

Edit `.env` and fill in both values:

```dotenv
GROQ_API_KEY=your-key-here
GROQ_MODEL=openai/gpt-oss-120b
```

`GROQ_MODEL` can be any Groq chat-completion model; the recorded evaluation runs used
`openai/gpt-oss-120b`. Never commit `.env`.

The editable install registers three commands: `researchos`, `researchos-eval`, and
`researchos-web`. `python -m researchos.main`, `python -m researchos.evaluation`, and
`python -m researchos.web` remain equivalent. `requirements.txt` is a one-line alias
for the same editable install.

`--full-text` depends on `sentence-transformers`, so the install pulls in `torch`
(hundreds of MB) and the first full-text run downloads a roughly 90 MB MiniLM model.
Search, PDF extraction, and the web UI's abstract-only mode do not need that model.

Verify the installation:

```bash
python -m pytest -q
python -m researchos.main --help
python -m researchos.web --help
```

## Quick start

```bash
# Search and save the results as JSON.
python -m researchos.main "graph neural networks" --max-results 5 --save

# Search a known title or author with arXiv fields.
python -m researchos.main 'ti:"Attention Is All You Need"'
python -m researchos.main 'au:goodfellow ti:"Generative Adversarial Networks"'

# Download a PDF, extract its text, and summarize it.
python -m researchos.main 'ti:"Attention Is All You Need"' --extract --summarize

# Ask a research question and print verified/rejected evidence quotes.
python -m researchos.main --ask \
  "What approaches reduce over-smoothing in graph neural networks?" \
  --show-evidence

# Read full-text passages and save the complete run log.
python -m researchos.main --ask \
  "What approaches reduce over-smoothing in graph neural networks?" \
  --full-text --show-evidence --log

# Start the browser UI.
python -m researchos.web --open

# Score retrieval on the development set.
python -m researchos.evaluation
```

## CLI reference

```bash
python -m researchos.main [QUERY] [options]
```

`QUERY` is optional when `--load` or `--ask` is used. With neither a query nor
`--load`/`--ask`, argparse exits with code 2.

| Flag | Default | Behavior |
|---|---|---|
| `QUERY` | — | Exact-phrase arXiv search over title/abstract |
| `--max-results N` | `5` | Number of papers to request; ignored by `--load` |
| `--sort {relevance,newest}` | `relevance` | arXiv result order |
| `--save` | off | Save results to `data/searches/`; ignored by `--load` |
| `--load FILE` | — | Show papers from a saved JSON file instead of searching |
| `--download` | off | Download each paper's PDF to `data/pdfs/` |
| `--extract` | off | Download if needed and extract text to `data/text/` |
| `--summarize` | off | Summarize each paper with Groq; needs credentials |
| `--ask QUESTION` | — | Run the research agent on a question |
| `--show-evidence` | off | With `--ask`: print verified and rejected quotes under cited lines |
| `--full-text` | off | With `--ask`: read hybrid-ranked passages from the top five papers |
| `--log` | off | With `--ask`: write a JSON run log to `data/runs/` |
| `--follow-up` | off | With `--ask`: keep sources loaded and answer follow-ups interactively |

**Flag interactions**

- `--ask` takes precedence over the positional query; other non-ask flags are ignored.
- `--follow-up` without `--ask` is a usage error (exit 2).
- `--show-evidence`, `--full-text`, and `--log` without `--ask` are accepted but have no
  effect.
- `--max-results` and `--save` do not apply to `--load`.
- `--extract` downloads the PDF when needed and prints both the PDF and text paths;
  `--download` stops after the PDF.
- `--summarize` can be combined with search, `--load`, `--download`, and `--extract`.

**Exit codes**

| Code | Meaning |
|---|---|
| `0` | Success, including “no papers found” and “no citations” |
| `1` | Missing Groq credentials, arXiv/network error, failed load, or one or more download/extract/summary failures |
| `2` | Argument error, including `--follow-up` without `--ask` |

A citation-check failure does not change the exit code; the answer is printed with a
warning. Paper listings, answers, source lists, and summaries go to **stdout**.
Progress, warnings, errors, and log paths go to **stderr**, so shell pipelines stay
clean.

The follow-up prompt reads from stdin. An empty line, `exit`, `quit`, EOF, or Ctrl-C
ends the loop. An LLM error on one turn prints the error and keeps the session open.

## Web UI

```bash
python -m researchos.web                 # http://127.0.0.1:8000/
python -m researchos.web --open          # open a browser
python -m researchos.web --port 8765     # choose another port
researchos-web --host 127.0.0.1          # console script after install
```

The server is single-user, localhost-only, and has **no authentication**. It is a
convenience interface for one person on one machine, not a service to expose.

The frontend is plain HTML/CSS/JS with no build step. It shows:

- the search plan and retrieved papers for the session;
- answers with numbered citations linked to their sources;
- a source rail for the session;
- verified and rejected evidence quotes;
- a collapsible claim-level citation panel with verdicts and skipped claims;
- a stale-session recovery path after a server restart.

Conversations live in memory in a bounded store of 25, evicted oldest first. The
browser keeps the session ID in `sessionStorage`; restarting the server loses every
conversation. The threaded HTTP server serializes research work so arXiv and Groq
pacing stays predictable. Request bodies are limited to 64 KiB.

### JSON API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Status, whether Groq is configured, model, session count |
| `POST` | `/api/sessions` | Start a conversation with `{question, full_text?, show_evidence?}` |
| `GET` | `/api/sessions/<id>` | Fetch a conversation |
| `POST` | `/api/sessions/<id>/messages` | Ask a follow-up with `{message, show_evidence?}` |
| `DELETE` | `/api/sessions/<id>` | Delete a conversation |
| `GET` | `/` or `/index.html` | Browser UI |
| `GET` | `/static/<file>` | CSS, JS, or SVG asset |

`POST /api/sessions` runs the same pipeline as `--ask`. Follow-up messages reuse the
papers loaded by the first question and never search arXiv again. `full_text` applies
only when the session is created; `show_evidence` can change per turn. Unknown sessions
return `404`; invalid input returns `400`; missing credentials or an arXiv block returns
`503`; transport and LLM failures return `502`. See
[`docs/API_SPEC.md`](docs/API_SPEC.md) for payloads and full error semantics.

## Data and storage

There is no database. Runtime data is written as files under `data/`, which is
gitignored; the question sets live in the tracked `eval/` directory.

| Path | Created by | Contents |
|---|---|---|
| `data/searches/` | `--save` | Saved paper lists as JSON |
| `data/pdfs/` | `--download`, `--extract` | Downloaded PDFs named by arXiv ID |
| `data/text/` | `--extract` | Extracted paper text |
| `data/summaries/` | `--summarize` | Cached summaries, reused on later runs |
| `data/runs/` | `--log` | Complete `--ask` run records |
| `data/evals/` | `--output` (example path) | Evaluation run records; any path is allowed |
| `eval/` | repository | Golden question sets, tracked by Git |

Run logs and evaluation records are plain JSON. Run logs include abstracts, excerpts,
raw answers, checker replies, and verdicts; evaluation records include queries, papers,
metrics, and judgements. Review them before sharing. Saved summaries are keyed by arXiv
ID and are reused without another LLM call.

## Evaluation

The evaluation harness measures the path a user actually runs, not a hand-tuned
retrieval script.

### Question sets

- `eval/questions.json` — 18 development questions across GNNs, transformers,
  retrieval, reinforcement learning, diffusion, and GANs.
- `eval/heldout.json` — 8 disjoint questions (LoRA, chain-of-thought, CLIP, batch
  normalization, dropout, Whisper, BERT, GPT-3) for a separate generalization check.

**LLM-generated queries are the default.** The development set no longer stores
human-tuned queries, and the planner prompt does not name evaluation papers. Do not
tune on the held-out set; report it separately.

### Metrics

| Metric | Meaning |
|---|---|
| Pooled recall | Fraction of expected arXiv IDs found anywhere in the retrieved pool |
| Hits@k | Fraction of questions with at least one expected paper in the top `k` |
| Recall@k | Fraction of expected IDs found in the top `k` |
| MRR@k | Reciprocal rank of the first expected paper |
| nDCG@k | Rank quality with binary relevance and ideal ordering |
| Judged precision | Fraction of graded retrieved papers an LLM marks relevant (`--judge`) |
| Answer coverage | Fraction of expected papers actually cited by the answer (`--answers`) |
| Citation support | Supported/partial/unverified/unsupported claim counts (`--answers`) |

Pooled recall alone hides ranking: a paper at rank 1 and a paper at rank 20 both count.
Use recall@k, MRR, and nDCG to compare ranking changes. Expected-ID lists are a sample,
not exhaustive relevance labels, so precision is deliberately not computed by default.
`--judge` supplies opt-in precision over the retrieved pool, using title plus the first
700 characters of abstract only.

### Commands

```bash
# Development set with generated queries (requires Groq).
python -m researchos.evaluation

# Held-out generalization check; report separately.
python -m researchos.evaluation --file eval/heldout.json

# Grade retrieved-paper relevance and save a durable JSON record.
python -m researchos.evaluation --judge --output data/evals/dev.json

# Run the full answer and citation check (slower, more API calls).
python -m researchos.evaluation --answers --limit 3

# Print every retrieved title and URL for a diagnosis run.
python -m researchos.evaluation --limit 1 --show-papers

# No-LLM diagnostic for a custom file that stores its own queries.
python -m researchos.evaluation --file custom.json --fixed-queries
```

Defaults: generated queries, `--per-query 4`, `--delay 5`, `--top-k 10`, all questions,
and `eval/questions.json`. The exit code is 0 only if every question completed without
error. `--fixed-queries` and `--generated-queries` are mutually exclusive;
`--generated-queries` is a deprecated no-op because generated queries are now the
default.

`--fixed-queries` is a no-LLM diagnostic (it still calls arXiv), not a score for the
generated-query system. It is useful for holding queries constant while changing ranking
code.

### Recorded results

These are real recorded runs, not estimates. The two dev rows used generated queries on
the same day and model; their pooled recall differs because the planner wrote different
queries. The held-out row predates the 2026-12-06 ranking changes.

| Date | Run | Completed | Hits | Mean recall | Recall@10 | MRR@10 | nDCG@10 | Precision (all/@10) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2026-12-06 | Dev, pre-ranking-fix, judged | 18/18 | 16/18 | 0.80 | 0.56 | 0.14 | 0.24 | 0.44 / 0.44 |
| 2026-12-06 | Dev, title priority + deeper fetch, judged | 17/18 | 13/17 | 0.71 | 0.69 | 0.50 | 0.50 | 0.44 / 0.47 |
| 2026-12-05 | Held-out, generated queries | 8/8 | 7/8 | 0.88 | 0.63 | 0.23 | 0.32 | — |

The one failed development question hit Groq's daily token limit before planning; it is
excluded from the means, not scored as zero. Exact-title prioritization and deeper title
fetching raised recall@10, MRR, and nDCG on the same day. Pooled recall moved the other
way because the planner's queries changed.

A controlled diagnostic held one run's six affected query sets constant and reran them
with `--fixed-queries`:

| Diagnostic run | Hits@10 | Recall@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| Pre-fix code, same six queries | 1/6 | 0.17 | 0.02 | 0.05 |
| Title priority + deeper fetch | 4/6 | 0.46 | 0.67 | 0.50 |
| + duplicate promotion | 6/6 | 0.79 | 1.00 | 0.83 |

RAG moved from rank 11 to 1 and diffusion from 14 to 1 after duplicate promotion. This
is a diagnostic, not a generated-query headline. The latest generated-query dev score
still predates duplicate promotion; held-out has not been rerun on the new ranking code.

The last `--answers` baselines are from 2026-12-01: GNN coverage 2/8 with 8/12 claims
supported, and cross-domain coverage 1/4 with 12/20 supported. They predate the current
generated-query default and should be treated as historical.

## Tests

```bash
python -m pytest -q
```

Current result: **268 passed in 0.15 s**, exit 0, on Python 3.14.5 (2026-12-06). The
suite is offline: it makes no arXiv or Groq calls, needs no API key, and does not
download embedding weights. It covers CLI wiring, arXiv parsing and retries, PDF
download/extraction, chunking, hybrid ranking, summarization, citation parsing and quote
verification, the research agent, storage formats, the web API, and evaluation metrics.
See [`docs/TESTING.md`](docs/TESTING.md) for the per-file inventory and test strategy.

## Project layout

| Path | Role |
|---|---|
| `researchos/main.py` | Command-line interface, output, and follow-up loop |
| `researchos/evaluation.py` | Golden-set evaluation, metrics, judge, run records |
| `researchos/web.py` | Localhost JSON API and static server |
| `researchos/webui/` | Vanilla HTML/CSS/JS conversation UI |
| `researchos/config.py` | Project paths and `.env` settings |
| `researchos/models.py` | `Paper` data model |
| `researchos/agents/research_agent.py` | Query planning, retrieval, answer pipeline, sessions |
| `researchos/agents/citations.py` | Citation parsing, renumbering, quote verification, verdicts |
| `researchos/ingestion/arxiv_client.py` | arXiv query building, HTTP, retries, parsing |
| `researchos/ingestion/pdf_downloader.py` | PDF download and caching |
| `researchos/processing/pdf_text.py` | PDF text extraction and scanned/empty detection |
| `researchos/processing/chunking.py` | Section-aware text chunking |
| `researchos/processing/hybrid.py` | BM25 + dense passage ranking with section weights |
| `researchos/processing/passages.py` | Legacy keyword passage selector |
| `researchos/processing/summarizer.py` | Cached per-paper LLM summaries |
| `researchos/llm/groq_client.py` | The only module that calls Groq; typed errors and retries |
| `researchos/storage/json_store.py` | Save/load paper lists |
| `researchos/storage/run_store.py` | `--ask` run records |
| `eval/` | Development and held-out question sets |
| `tests/` | Offline test suite |
| `data/` | Local downloads, logs, and evaluation records (gitignored) |
| `docs/` | Architecture, API, testing, evaluation, status, and decision records |

## Limitations and safety

### Retrieval

- By default `--ask` reads abstracts only. `--full-text` adds three roughly
  1,000-character excerpts from each of the top five papers, not whole papers.
- Heading detection is heuristic; bold list items in some PDFs are read as headings,
  and a section may be tagged `other`.
- If `sentence-transformers` or its weights are unavailable, full-text ranking falls
  back to BM25 plus section weights and prints a warning.
- Plain searches use exact phrases. Unusual wording can miss relevant papers; use `ti:`
  or `au:` for a known title or author.
- arXiv relevance search can bury canonical papers when many newer papers reuse a
  title. Complete-title `ti:` queries and exact-title prioritization help, but a title
  the planner does not know can still fall back to plain phrases.
- Multi-paper questions remain the weak spot. The 2026-12-06 dev run still missed
  specific expected papers for over-smoothing approaches (0/6), deep-GNN limits (0/3),
  GNN architectures (2/4), and topology (1/2).
- arXiv asks for at most one request every 3 seconds. Temporary HTTP 429 responses are
  retried with exponential backoff; a 403 is an IP-level robot block, reported as an
  error and not bypassed.
- The client can wait silently during backoff, so a long run may look hung. Check the
  process and the `Searching arXiv for:` lines before assuming a stall.

### Answers and evidence

- An LLM can attach a real citation to a claim the paper does not support. Always check
  important claims against the abstract or paper.
- The citation checker is itself an LLM and can be wrong. It reduces, but does not
  remove, the need to verify claims.
- A verified quote proves the text exists in the cited paper, not that the quote proves
  the claim. Read the evidence for anything important.
- Claims the checker skipped are reported as unchecked; they are not silently counted
  as supported.
- Summaries use only the first 12,000 characters of extracted text, so conclusions may
  be missed.
- PDF extraction is imperfect, and scanned PDFs have no extractable text.
- Follow-ups reuse the papers found for the first question. If those papers do not cover
  a new topic, the answer says so instead of searching again.
- Citation numbers are renumbered per answer, so the same paper can have a different
  number between turns.

### Runtime and data

- The web UI is single-user, localhost-only, and has no login. Do not expose it to an
  untrusted network.
- Web conversations are in memory, bounded to 25 sessions, and lost on restart.
- There is no database, background worker, queue, streaming, or cancellation.
- Run logs contain full abstracts and excerpts. Review them before sharing.
- `.env` is gitignored and must never be committed.
- There is no CI, linter, type checker, or license decision yet.

### Evaluation

- The sets are small: 18 development questions and 8 held-out questions. Treat changes
  as directional, not statistically meaningful.
- Generated queries vary between runs, so pooled recall is not a controlled comparison.
  Use recall@k, MRR, and nDCG, and hold queries fixed for ranking diagnostics.
- Expected IDs are a sample of relevant papers, not exhaustive qrels. Recall is a lower
  bound; `--judge` precision is topical and abstract-only.
- The latest generated-query dev run predates duplicate promotion, and held-out has not
  been rerun since the 2026-12-06 ranking changes. Do not claim held-out improvement.
- The `--answers` coverage and support baselines are from 2026-12-01 and predate the
  current generated-query default.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `GROQ_API_KEY` or `GROQ_MODEL` missing | Fill both values in `.env`, then restart the CLI or web server |
| arXiv returns HTTP 403 | This is an IP-level robot block, not a rate limit. Wait or switch networks; do not scrape alternate endpoints or rotate user agents |
| arXiv returns HTTP 429 or a run pauses for a long time | The client is retrying with backoff. Raise `--delay`; 15 seconds completed runs when 5 hit 429. Check `Searching arXiv for:` lines before assuming a stall |
| `--full-text` is slow or fails | It downloads PDFs and the MiniLM model. If embeddings are unavailable, ranking falls back to BM25; scanned PDFs have no text |
| No papers found for a phrase | Plain search is exact-phrase. Use `ti:` or `au:` for a known paper, or broaden the wording |
| The browser cannot connect | Start `python -m researchos.web`; check the host/port. The server binds to localhost by default and sessions are lost on restart |
| A run stops on Groq's daily token limit | The free tier can run out mid-set. Wait for the reset and rerun; failed questions are excluded from means, not scored as zero |
| A saved session returns 404 | The server restarted or evicted the oldest session. Start a new conversation |

## Documentation

All project documentation lives in [`docs/`](docs/), with agent rules in
[`AGENTS.md`](AGENTS.md).

**Start here**

- [`docs/context.md`](docs/context.md) — stable project overview and objectives
- [`docs/CURRENT_STATUS.md`](docs/CURRENT_STATUS.md) — what works right now, with verified evidence
- [`docs/HANDOFF.md`](docs/HANDOFF.md) — latest session state and exact next steps

**Reference**

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — layers, modules, and design boundaries
- [`docs/DATA_FLOW.md`](docs/DATA_FLOW.md) — how searches, answers, citations, and logs move
- [`docs/API_SPEC.md`](docs/API_SPEC.md) — CLI, web routes, payloads, errors, and exit codes
- [`docs/TESTING.md`](docs/TESTING.md) — test inventory and strategy
- [`docs/EVALUATION.md`](docs/EVALUATION.md) — metrics, verbatim queries, and every recorded run
- [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) — known bugs and risks
- [`docs/SECURITY.md`](docs/SECURITY.md) — threat model, secrets, and localhost guidance
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — local installation and operation

**Planning and history**

- [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) — phased roadmap
- [`docs/TODO.md`](docs/TODO.md) — outstanding work and technical debt
- [`docs/CHANGELOG.md`](docs/CHANGELOG.md) — significant changes over time
- [`docs/DECISIONS/`](docs/DECISIONS/) — architecture decision records

## License

To be decided.
