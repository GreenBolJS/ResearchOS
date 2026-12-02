# Interface Specification

## 0. No HTTP API

ResearchOS exposes **no REST/GraphQL/HTTP API**, no server, and no SDK. The public
interfaces are:

1. the command-line program `python -m researchos.main`, or `researchos` after an
   editable install;
2. the evaluation command `python -m researchos.evaluation`, or `researchos-eval`;
3. importable Python functions listed in section 5 (used by the CLI and tests).

Any HTTP interface is a proposal only (see `IMPLEMENTATION_PLAN.md`, Phase 5).

## 1. CLI invocation

```bash
python -m researchos.main [QUERY] [options]
```

`QUERY` is a positional search phrase, optional when `--load` or `--ask` is used.
With neither a query nor `--load`/`--ask`, argparse exits with code 2.

### Flags

| Flag | Argument | Default | Behavior |
|---|---|---|---|
| `QUERY` | string | — | Exact-phrase arXiv search over title/abstract |
| `--max-results` | int | 5 | Results to request (ignored by `--load`) |
| `--sort` | `relevance` \| `newest` | `relevance` | arXiv sort order |
| `--save` | — | off | Write results to `data/searches/` (ignored with `--load`) |
| `--load` | FILE | — | Read a saved JSON paper list instead of searching |
| `--download` | — | off | Download PDFs to `data/pdfs/` |
| `--extract` | — | off | Download if needed, extract text to `data/text/` |
| `--summarize` | — | off | Summarize each paper; needs Groq settings |
| `--ask` | QUESTION | — | Run the research agent |
| `--show-evidence` | — | off | With `--ask`: print verified and rejected checker quotes under cited lines |
| `--full-text` | — | off | With `--ask`: hybrid-ranked excerpts from the top 5 papers |
| `--log` | — | off | With `--ask`: write a run log to `data/runs/` |
| `--follow-up` | — | off | With `--ask`: interactive follow-up loop |

Flag interactions:

- `--ask` takes precedence over the positional query; other non-ask flags are ignored.
- `--follow-up` without `--ask` is a usage error (exit 2).
- `--show-evidence`, `--full-text`, and `--log` without `--ask` are accepted but
  have no effect.
- `--max-results` and `--save` do not apply to `--load`.
- `--extract` downloads the PDF when needed and prints both the PDF and text paths;
  `--download` stops after the PDF.
- `--summarize` can be combined with search, `--load`, `--download`, and `--extract`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, including "no papers found" and "no citations" |
| 1 | Missing Groq credentials; arXiv/network error; failed load; one or more download/extract/summary failures |
| 2 | Argument error (argparse), including `--follow-up` without `--ask` |

A citation-check failure does **not** change the exit code; the answer is printed
with a warning.

### Output streams

- **stdout**: paper listings, answers, source lists, summaries, saved-file notices.
- **stderr**: progress ("Searching arXiv for...", "Reading full text..."), rate-limit
  notices, warnings, errors, run-log paths, follow-up prompt help text.

The interactive follow-up prompt (`Follow-up: `) is read from stdin; an empty line,
`exit`, `quit`, EOF, or Ctrl-C ends the loop. An `LLMError` on one turn prints the
error and keeps the session open.

### Examples

```bash
python -m researchos.main "graph neural networks" --max-results 5 --save
python -m researchos.main "graph neural networks" --sort newest
python -m researchos.main --load data/searches/graph-neural-networks-20261129-180645.json
python -m researchos.main "graph neural networks" --extract --summarize
python -m researchos.main --ask "What approaches reduce over-smoothing in GNNs?" --full-text --show-evidence --log
python -m researchos.main --ask "What approaches reduce over-smoothing in GNNs?" --follow-up
```

## 2. Evaluation CLI

```bash
python -m researchos.evaluation [options]
```

| Flag | Default | Behavior |
|---|---|---|
| `--file` | `eval/questions.json` | Golden-set path |
| `--per-query` | 4 | Results per search phrase |
| `--delay` | 5.0 | Seconds between arXiv searches |
| `--limit` | 0 (all) | Evaluate only the first N questions |
| `--top-k` | 10 | Retrieval budget for recall@k/MRR/nDCG; 0 means all |
| `--answers` | off | Run the full answer pipeline and read verdicts and answer coverage from logs |
| `--fixed-queries` | off | Use `queries` stored in a custom question file (offline diagnostic only) |
| `--generated-queries` | off | Deprecated no-op; generated queries are now the default |
| `--full-text` | off | With `--answers`: include excerpts |

Exit codes: 0 if every question completed, 1 if credentials are missing, the file is
invalid, there are no questions, or any question errored, 2 if `--fixed-queries` and
`--generated-queries` are both passed.

Generated queries are the default because they are the path `--ask` uses. Credentials
are therefore required unless `--fixed-queries` is used with a file that stores a query
list for every selected question.

## 3. Environment contract

| Variable | Required for | Notes |
|---|---|---|
| `GROQ_API_KEY` | `--ask`, `--summarize`, and evaluation (generated queries are the default; `--answers` always uses them) | Read from `.env` at import time |
| `GROQ_MODEL` | same | Free-text model identifier; no default |

A missing value produces exit 1 with a message naming both variables when the selected
mode needs the LLM. The explicit `--fixed-queries` diagnostic does not read either
variable.

## 4. On-disk interface

File formats are part of the contract; see `DATABASE_SCHEMA.md`. In particular,
`load_papers()` accepts only the exact `Paper` keys.

## 5. Python API

Stable enough for tests and internal reuse; signatures are contracts. Preserve
backward compatibility unless an ADR says otherwise.

```python
# researchos.ingestion.arxiv_client
build_query(query: str, match: str = "phrase") -> str
search_arxiv(query: str, max_results: int = 5, sort: str = "relevance",
             match: str = "phrase") -> list[Paper]
parse_arxiv_response(xml_text: str) -> list[Paper]

# researchos.ingestion.pdf_downloader
paper_id(paper: Paper) -> str
pdf_url(paper: Paper) -> str
download_pdf(paper: Paper, directory: Path = PDFS_DIR, delay: float = 3.0) -> Path

# researchos.processing.pdf_text
extract_text(pdf_path: Path) -> str                      # raises ValueError
extract_text_to_file(pdf_path: Path, text_dir: Path = TEXT_DIR) -> Path

# researchos.processing.passages
keywords(text: str) -> set[str]
section_weight(heading: str) -> int
split_sections(text: str) -> list[tuple[str, str]]
best_passages(text: str, question: str, count: int, size: int) -> list[str]  # legacy

# researchos.processing.chunking
section_tag(heading: str) -> str
split_chunks(text: str, size: int = 1000, overlap: int = 150) -> list[str]
parse_chunks(text: str, size: int = 1000, overlap: int = 150) -> list[Chunk]

# researchos.processing.hybrid
tokenize(text: str) -> list[str]
lexical_scores(corpus, query) -> list[float]          # BM25, normalized 0..1
dense_scores(chunks, question, embedder) -> list[float]
hybrid_passages(texts: dict[str, str], question: str, count: int,
                size: int = 1000, overlap: int = 150,
                embedder: Embedder | None = None,
                include_abstract: bool = False)
    -> tuple[dict[str, list[Chunk]], list[ScoredChunk]]

# researchos.processing.summarizer
summarize_paper(paper: Paper, api_key: str, model: str,
                text_dir: Path = TEXT_DIR,
                summaries_dir: Path = SUMMARIES_DIR) -> str

# researchos.llm.groq_client
complete(system: str, user: str, api_key: str, model: str) -> str   # raises LLMError

# researchos.agents.research_agent
generate_queries(question, api_key, model) -> list[str]
gather_papers(queries, results_per_query, delay) -> list[Paper]
answer_from_sources(question, papers, excerpts, api_key, model,
                    show_evidence=False, history=None) -> AnswerTurn
answer_question(session, question, api_key, model, show_evidence=False) -> AnswerTurn
research_session(question, api_key, model, results_per_query=4, delay=3.0,
                 show_evidence=False, full_text=False, log_path=None)
                 -> tuple[AnswerTurn, ResearchSession]
research(question, api_key, model, results_per_query=4, delay=3.0,
         show_evidence=False, full_text=False, log_path=None)
         -> tuple[str, list[Paper]]

# researchos.agents.citations  (pure functions)
cited_numbers(text) -> list[int]
renumber_citations(answer, papers) -> tuple[str, list[Paper]]
extract_claims(answer) -> list[str]
strip_citations(text) -> str
quote_in_text(quote, text) -> bool
apply_evidence(claims, sources, judgements, extra_text=None) -> dict[int, Result]

# researchos.storage.json_store
save_papers(papers, path) -> None
load_papers(path) -> list[Paper]
default_save_path(query, directory=SEARCHES_DIR) -> Path

# researchos.storage.run_store
save_run(run: ResearchRun, path: Path) -> None
default_run_path(question, directory=RUNS_DIR) -> Path
```

`build_query` accepts explicit arXiv fields in the query: `au:` (author), `ti:`
(title), and `abs:` (abstract). Quote multi-word values, for example
`au:"Yoshua Bengio"` or `ti:"attention is all you need"`. Field clauses are ANDed
with any plain words; plain-only queries keep the original wrapping behavior. A quoted
field value is kept as one exact phrase, so a complete title keeps its stopwords
(`ti:"retrieval-augmented generation for knowledge-intensive nlp tasks"`); hyphenated
values also try the unhyphenated spelling.

## 6. Versioning

There are no released versions or tags. CLI flags, exit codes, JSON field names, and
the signatures above should be treated as the compatibility surface.
