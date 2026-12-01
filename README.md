# ResearchOS

ResearchOS is an autonomous academic research assistant. It searches arXiv, downloads and reads papers, summarizes them with an LLM, and answers research questions with cited sources.

**Status:** early development. Everything runs from the command line.

## Features

- Search arXiv by exact phrase in titles and abstracts, sorted by relevance or date
- Save search results as JSON and reload them later
- Download paper PDFs and extract their text
- Summarize papers with an LLM (Groq)
- Ask a research question: the agent plans searches, gathers papers, and writes an answer citing numbered sources
- Ask follow-up questions in the same session with `--follow-up`, reusing the loaded sources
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

       pip install -r requirements.txt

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

Read the top papers' full text as well, and show the verified quotes:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?" --full-text --show-evidence

Save a JSON record of the run for debugging:

    python -m researchos.main --ask "What approaches reduce over-smoothing in graph neural networks?" --full-text --show-evidence --log

Run `python -m researchos.main --help` for all options.

## Project structure

- `researchos/main.py` - command-line interface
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

1. The LLM turns your question into three short arXiv search phrases: one broad topic, one naming a specific task or mechanism, and, for a landmark paper it recognizes, a `ti:` query with the complete title. A partial title matches too many newer papers, so the full title is required. `ti:` searches titles and `au:` searches authors directly instead of only title/abstract keywords.
2. Each phrase is searched and the papers are deduplicated.
3. With `--full-text`, the five papers whose titles and abstracts best match the question are downloaded and their text extracted. Each paper is split at section headings into ~1,000-character chunks with 150-character overlap, tagged abstract/method/experiments/conclusion. Every chunk of all five papers is then scored with a blend of BM25 and dense sentence embeddings (`all-MiniLM-L6-v2`), multiplied by a section weight that favors method and experiments. The three best chunks per paper are used, and the abstract is not re-selected because it is already in the source text. Every chunk's BM25, dense, and final score is written to the run log.
4. The LLM answers using only the retrieved abstracts and full-text excerpts, as a short numbered list with citations like [1].
5. Citations are renumbered in order of appearance. A second LLM call checks each cited line, must quote the supporting phrase, and flags claims whose source is limited to a narrower setting. Code verifies the quote really appears in the cited paper's title, abstract, or excerpts.
6. With `--show-evidence`, verified quotes are printed under each cited line; quotes the checker supplied but code could not find in the source are printed as `rejected`.
7. With `--log`, the whole run is saved to `data/runs/` as JSON: search phrases, retrieved papers, full-text excerpts, raw answer, checker reply, parsed judgements, verified and rejected quotes, and final verdicts.
8. With `--follow-up`, the papers stay loaded. Each follow-up is answered from the same source set, with the last two question/answer turns as context. Each turn is citation-checked and its sources are printed. Press Enter on an empty line (or type `exit`) to leave. Follow-ups do not search arXiv again, so they stay fast and grounded in the original papers.

## Evaluation

`eval/questions.json` holds a small golden set: a question, the arXiv IDs of papers that should be relevant, optional fixed search queries, and an optional note. Fixed queries make retrieval runs reproducible; pass `--generated-queries` to test the LLM's query generation instead. In `--answers` mode the agent still generates its own queries, because fixed queries apply only to retrieval-only runs.

Retrieval-only mode is fast and needs no LLM call or Groq credentials when every selected question has fixed queries. Searches are spaced 5 seconds apart, and arXiv rate limits (HTTP 429) are retried with exponential backoff, so a full run takes a few minutes:

    python -m researchos.evaluation

Run the full answer and citation check (slower, more API calls):

    python -m researchos.evaluation --answers --limit 3

The report shows, per question, how many expected papers were retrieved (recall) and which are missing. With `--answers`, it also shows whether the answer cited those expected papers (answer coverage), plus the checker's supported/partial/unverified/unsupported counts from the run log. Claims the checker skipped are reported as unchecked and stay in the support-rate denominator, so the rate is not inflated by missing checks.

Baseline on 2026-11-30 (18 questions, retrieval only, fixed queries): 18/18 questions hit at least one expected paper, mean recall 0.88, no failed questions. The set now spans graph neural networks, transformers/LLMs, retrieval, reinforcement learning, and computer vision. The earlier 10-question GNN-only set scored 10/10 hits and mean recall 0.78; before fixed queries and retry handling, it scored 6/9 hits with mean recall 0.52. Generated queries on the 4-question cross-domain subset (2026-12-01, after the query-planning rewrite): 4/4 hits, mean recall 1.00, up from 1/4. On all 18 questions, generated queries score 13/18 hits and mean recall 0.65 against 18/18 and 0.88 for fixed queries, because a single exact-title query cannot cover questions that expect several papers and a misremembered title retrieves nothing.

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
- Citation numbers are renumbered for each answer, so the same paper can have a different number between turns. The sources are printed after every answer.
- The evaluation set is small but now spans graph neural networks, transformers/LLMs, retrieval, reinforcement learning, and computer vision. Its fixed queries are tuned to that set, so recall on other topics will differ; `--generated-queries` shows the more variable end-to-end query path.
- arXiv relevance search can still bury canonical papers whose titles are reused by many newer papers when a query has no field hint. Use `ti:` for an exact title or `au:` for an author; live checks on 2026-12-01 returned the original Transformer and GAN papers first with those fields. Generated queries now add those hints for landmark papers (4/4 retrieval hits on the cross-domain subset), but a title the model does not know exactly still falls back to plain phrases.
- arXiv asks for at most one request every 3 seconds. Long evaluations can still hit temporary HTTP 429 rate limits; the client retries with backoff, which makes a full run slower but more reliable.

## Running tests

    python -m pytest

## License

To be decided.
