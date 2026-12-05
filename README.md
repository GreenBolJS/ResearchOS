# ResearchOS

ResearchOS is an autonomous academic research assistant. It searches arXiv, downloads and reads papers, summarizes them with an LLM, and answers research questions with cited sources.

**Status:** early development. Runs locally from the command line or an optional
localhost browser UI.

## Features

- Search arXiv by exact phrase in titles and abstracts, sorted by relevance or date
- Save search results as JSON and reload them later
- Download paper PDFs and extract their text
- Summarize papers with an LLM (Groq)
- Ask a research question: the agent plans searches, gathers papers, and writes an answer citing numbered sources
- Ask follow-up questions in the same session with `--follow-up`, reusing the loaded sources
- Use the same multi-turn conversation in a clean, classic browser UI (`researchos-web`)
- Read hybrid-ranked passages from the top five papers with `--full-text`
- Save a JSON record of each `--ask` run with `--log`
- Measure retrieval and citation quality on a small golden question set

## Setup

Requires Python 3.10 or newer and a free Groq API key (console.groq.com) for the AI features.

1. Clone the repository and enter it:

       git clone <your-repo-url>
       cd ResearchOS

2. Create and activate a virtual environment:

       python3 -m venv venv
       source venv/bin/activate

3. Install dependencies:

       pip install -e ".[dev]"

   This installs the project in editable mode, registers the `researchos`,
   `researchos-eval`, and `researchos-web` commands, and installs the test
   dependencies. `requirements.txt` is a one-line alias for the same command.

   `--full-text` uses `sentence-transformers`, so this install pulls in `torch`
   (hundreds of MB) and the first `--full-text` run downloads a ~90 MB model.

4. Create your local settings file and fill in your values:

       cp .env.example .env

   The file needs two lines (never commit this file):

       GROQ_API_KEY=your-key-here
       GROQ_MODEL=model-name-here

## Usage

Search and save results:

    python -m researchos.main "graph neural networks" --max-results 5 --save

Newest papers first:

    python -m researchos.main "graph neural networks" --sort newest

Search a known paper title or author with arXiv fields:

    python -m researchos.main 'ti:"attention is all you need"'
    python -m researchos.main 'au:goodfellow ti:"generative adversarial networks"'

Quote multi-word field values; plain search phrases are unchanged.

Reload a saved search:

    python -m researchos.main --load data/searches/FILE.json

Download PDFs and extract text:

    python -m researchos.main "graph neural networks" --extract

Summarize each paper:

    python -m researchos.main "graph neural networks" --max-results 2 --extract --summarize

Ask a research question:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?"

Keep the papers loaded and ask follow-up questions:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?" --follow-up

Use the browser UI for the same multi-turn conversation:

    python -m researchos.web
    # or, after an editable install:
    researchos-web --open

It serves `http://127.0.0.1:8000/` by default. The first question searches arXiv;
follow-ups reuse the loaded papers. Conversations live in memory and end when the
server stops. There is no authentication, so keep it on localhost.

Read the top papers' full text as well, and show the verified quotes:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?" --full-text --show-evidence

Save a JSON record of the run for debugging:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?" --full-text --show-evidence --log

Run `python -m researchos.main --help` for all options. After an editable install,
`researchos --help`, `researchos-eval --help`, and `researchos-web --help` are
equivalent.

## Project structure

- `researchos/main.py` - command-line interface
- `researchos/web.py` - localhost JSON API and static server
- `researchos/webui/` - vanilla HTML/CSS/JS conversation UI
- `researchos/config.py` - paths and settings loaded from `.env`
- `researchos/models.py` - the `Paper` data model
- `researchos/ingestion/` - arXiv search and PDF downloading
- `researchos/processing/` - PDF text extraction, passage selection, and summarization
- `researchos/llm/` - the Groq API client (the only code that talks to the LLM)
- `researchos/agents/` - the research agent behind `--ask`
- `researchos/evaluation.py` - golden-set evaluation command
- `researchos/storage/` - saving papers and run records as JSON
- `eval/` - golden questions with expected arXiv papers
- `tests/` - automated tests (no internet or API key needed)
- `data/` - local downloads and outputs (not tracked by Git)

## How `--ask` works

1. The LLM turns your question into three to five short arXiv search phrases: one broad topic, one naming a specific task or mechanism, and, for landmark papers it recognizes, up to three `ti:` queries with complete titles. A partial title matches too many newer papers, so the full title is required. `ti:` searches titles and `au:` searches authors directly instead of only title/abstract keywords.
2. Each phrase is searched and the papers are deduplicated. If a phrase returns nothing, or a title query returns only weak title matches, the client retries its content words with OR semantics, ranks those candidates by title/abstract coverage, and uses the best ones. Every request is paced by the same arXiv delay.
3. With `--full-text`, the five papers whose titles and abstracts best match the question are downloaded and their text extracted. Each paper is split at section headings into ~1,000-character chunks with 150-character overlap, tagged abstract/method/experiments/conclusion. Every chunk of all five papers is then scored with a blend of BM25 and dense sentence embeddings (`all-MiniLM-L6-v2`), multiplied by a section weight that favors method and experiments. The three best chunks per paper are used, and the abstract is not re-selected because it is already in the source text. Every chunk's BM25, dense, and final score is written to the run log.
4. The LLM answers using only the retrieved abstracts and full-text excerpts, as a short numbered list with citations like [1].
5. Citations are renumbered in order of appearance. A second LLM call checks each cited line, must quote the supporting phrase, and flags claims whose source is limited to a narrower setting. Code verifies the quote really appears in the cited paper's title, abstract, or excerpts.
6. With `--show-evidence`, verified quotes are printed under each cited line; quotes the checker supplied but code could not find in the source are printed as `rejected`.
7. With `--log`, the whole run is saved to `data/runs/` as JSON: search phrases, retrieved papers, full-text excerpts, raw answer, checker reply, parsed judgements, verified and rejected quotes, and final verdicts.
8. With `--follow-up`, the papers stay loaded. Each follow-up is answered from the same source set, with the last two question/answer turns as context. Each turn is citation-checked and its sources are printed. Press Enter on an empty line (or type `exit`) to leave. Follow-ups do not search arXiv again, so they stay fast and grounded in the original papers.
9. The browser UI runs the same first-question and follow-up pipeline. It renders citations as links to the cited papers, shows a source rail for the session, and can display verified and rejected quotes. Each answer also has a claim-level citation-check panel: every cited line with its verdict, verified quotations, rejected quotations, and any claim the checker skipped, so weak support is visible without turning evidence lines on. The session ID lives in `sessionStorage`; the server keeps conversations in memory (at most 25) and clears them on restart.

## Evaluation

`eval/questions.json` holds the 18-question development set: a question, the arXiv IDs of papers that should be relevant, and an optional note. The published evaluation uses **LLM-generated queries**, because that is the path `--ask` runs. The golden set no longer stores human-tuned queries, and the planner prompt does not name evaluation papers, so the score is not doped by authored query strings or prompt hints.

`eval/heldout.json` is a disjoint eight-question set (LoRA, chain-of-thought, CLIP, batch normalization, dropout, Whisper, BERT, GPT-3) for a final generalization check. Report it separately; do not tune on it.

Retrieval evaluation needs `GROQ_API_KEY` and `GROQ_MODEL` because it calls the planner. Searches are spaced 5 seconds apart, and arXiv rate limits (HTTP 429) are retried with exponential backoff:

    python -m researchos.evaluation
    python -m researchos.evaluation --file eval/heldout.json
    python -m researchos.evaluation --answers --limit 3
    python -m researchos.evaluation --judge --output data/evals/dev.json

For a credential-free offline diagnostic of a custom file that stores its own `queries`, pass `--fixed-queries`. This is not a score for the generated-query system.

The report shows, per question, how many expected papers were retrieved (pooled recall), which are missing, and budgeted ranking metrics: recall@k, MRR@k, and nDCG@k for `--top-k` (default 10). With `--answers`, it also shows whether the answer cited those expected papers (answer coverage), plus the checker's supported/partial/unverified/unsupported counts from the run log. Claims the checker skipped are reported as unchecked and stay in the support-rate denominator.

With `--judge`, an LLM grades every retrieved paper as relevant or not to the question, and the report adds precision and precision@k over the graded pool. Golden-list precision is not computed by default because the expected IDs are not exhaustive relevance labels. `--show-papers` prints every retrieved title and URL for diagnosis, and `--output PATH` writes a JSON run record (timestamp, package version, model, options, summary, and per-question queries, papers, metrics, and judgements).

The latest recorded generated-query run (2026-12-06, title-priority ranking) completed 17 of 18 development questions and scored 13/17 hits, mean recall 0.71, recall@10 0.69, MRR@10 0.50, and nDCG@10 0.50; the LLM relevance judge measured precision 0.44 and precision@10 0.47. The same day's pre-fix run scored recall@10 0.56, MRR@10 0.14, and nDCG@10 0.24, so exact-title prioritization produced a measured ranking gain. Pooled recall varies between runs because the planner's queries vary. A later duplicate-promotion fix (a broad query finding the exact paper before the title query does) moved RAG and diffusion to rank 1 in the same six-question fixed-query diagnostic; it is not yet in a generated-query run. The last held-out run (2026-12-05) scored 7/8 hits and mean recall 0.88; it has not been re-run on the title-priority ranking because the Groq daily token limit was reached. If arXiv rate-limits, raise `--delay`; 15 seconds completed when 5 hit HTTP 429 on 2026-12-05. The evaluator reports a block as an error instead of a zero score.

## Limitations

- By default `--ask` reads abstracts only. `--full-text` adds three ~1,000-character excerpts from each of the top five papers, not the whole paper.
- Full-text passages are ranked by BM25 plus dense embeddings with a section multiplier. Heading detection is still heuristic, so bold list items in some PDFs are read as headings, and a section may be tagged `other`.
- The dense side needs a local model. If `sentence-transformers` or its weights are unavailable, `--full-text` warns and ranks with BM25 plus section weights only.
- LLMs can attach a real citation to a claim the paper does not support. Always check important claims against the cited abstract.
- Summaries use only the first 12,000 characters of a paper, so conclusions may be missed.
- Plain searches match exact phrases, so unusual wording can miss relevant papers. Use `ti:` or `au:` fields for a known title or author.
- PDF text extraction is imperfect, and scanned PDFs have no extractable text.
- The citation check is itself an LLM, so it can be wrong. It reduces, but does not remove, the need to verify claims yourself.
- A verified quote proves the text exists in the cited paper, not that it proves the claim. Read the evidence (`--show-evidence`) for anything important. Rejected quotes are shown only with `--show-evidence` and recorded in run logs.
- Run logs contain full abstracts and excerpts; review them before sharing.
- Follow-ups reuse the papers found for the first question. If those papers do not cover a new topic, the answer says so instead of searching again.
- The browser UI is single-user and localhost-only. It has no login, and conversations are lost when the server restarts or after 25 sessions. Do not expose it to an untrusted network.
- Citation numbers are renumbered for each answer, so the same paper can have a different number between turns. The sources are printed after every answer.
- The evaluation sets are small: 18 development questions and 8 held-out questions. Generated-query scores vary with the model and are directional, not statistically meaningful. The expected-ID lists are not exhaustive, so a valid paper outside the list is not counted; precision is deliberately not reported.
- arXiv relevance search can still bury canonical papers whose titles are reused by many newer papers when a query has no field hint. Use `ti:` for an exact title or `au:` for an author. Query recovery handles a near-miss title or a zero-result phrase, but a title the model does not know at all can still fall back to plain phrases.
- arXiv asks for at most one request every 3 seconds. Long evaluations can still hit temporary HTTP 429 rate limits; the client retries with backoff. A 403 is an IP-level robot block, not a rate limit: the evaluator reports it as an error and does not increase the request rate.

## Documentation

All project documentation is in [`docs/`](docs/):

- [`AGENTS.md`](AGENTS.md) — rules and workflow for coding agents
- [`docs/context.md`](docs/context.md) — stable project overview
- [`docs/CURRENT_STATUS.md`](docs/CURRENT_STATUS.md) — what works right now
- [`docs/HANDOFF.md`](docs/HANDOFF.md) — latest session state and next steps
- [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) — phased roadmap
- [`docs/TODO.md`](docs/TODO.md) — outstanding work and technical debt
- [`docs/CHANGELOG.md`](docs/CHANGELOG.md) — significant changes over time
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DATA_FLOW.md`](docs/DATA_FLOW.md), [`docs/API_SPEC.md`](docs/API_SPEC.md), [`docs/TESTING.md`](docs/TESTING.md), [`docs/EVALUATION.md`](docs/EVALUATION.md), and [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) — deep reference

## Running tests

    python -m pytest

## License

To be decided.
