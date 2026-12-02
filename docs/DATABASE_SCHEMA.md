# Data and File Schemas

**There is no database.** ResearchOS persists everything as JSON and plain-text
files under `data/` (gitignored) plus the golden set in `eval/questions.json`
(tracked). There are no migrations, indexes, or transactions.

## 1. `Paper` (in memory and in JSON)

Defined in `researchos/models.py` as a frozen dataclass:

| Field | Type | Notes |
|---|---|---|
| `title` | string | Whitespace-collapsed |
| `authors` | list[string] | Order preserved; may be empty |
| `abstract` | string | Whitespace-collapsed |
| `url` | string | arXiv abstract URL, e.g. `http://arxiv.org/abs/1706.03762v7` |

There is no `id`, `published`, `pdf_url`, or `source` field. Version is embedded in
the URL.

### Search result file — `data/searches/<slug>-<YYYYmmdd-HHMMSS>.json`

A JSON array of `Paper` objects:

```json
[
  {
    "title": "Attention Is All You Need",
    "authors": ["Ashish Vaswani", "Noam Shazeer"],
    "abstract": "The dominant sequence transduction models ...",
    "url": "http://arxiv.org/abs/1706.03762v7"
  }
]
```

Written by `save_papers()`, read by `load_papers()`. **Loading requires exactly these
keys**: `Paper(**item)` rejects unknown fields, and `main` reports a load error.
Adding a field is therefore a breaking format change unless loading is updated.

## 2. Run log — `data/runs/<YYYYmmdd-HHMMSS>-<slug>.json`

Written by `save_run()` from a `ResearchRun` record. Present only with `--log`
(and for each follow-up turn in `--follow-up --log` mode).

| Field | Type | Notes |
|---|---|---|
| `question` | string | The question for this run/turn |
| `model` | string | Value of `GROQ_MODEL` used for this run |
| `package_version` | string | `researchos.__version__` at write time |
| `started_at` | string | UTC ISO-8601 seconds |
| `queries` | list[string] | Generated or fixed search phrases |
| `papers` | list[Paper] | All retrieved/loaded papers for the run |
| `excerpts` | object | `{paper url: "passage [...] passage"}` |
| `passage_scores` | list[object] | Per-chunk retrieval scores (see below); empty without `--full-text` |
| `answer` | string | Raw LLM answer before renumbering |
| `final_answer` | string | Annotated answer shown to the user |
| `cited` | list[Paper] | Papers cited, in renumbered order |
| `checker_reply` | string | Raw checker reply (`""` if check skipped) |
| `judgements` | object | `{"1": {"verdict": ..., "quotes": {"1": "..."}}}` |
| `results` | object | `{"1": {"verdict": ..., "reason": ..., "evidence": [[1, "..."]], "rejected": [[1, "..."]]}}` |
| `unchecked_claims` | list[object] | Claims the checker did not judge: `[{"number": 2, "claim": "2. ..."}]` |

Example (abridged):

```json
{
  "question": "What reduces over-smoothing?",
  "model": "model-name-here",
  "package_version": "0.1.0",
  "started_at": "2026-11-30T00:51:26+00:00",
  "queries": ["over-smoothing graph neural", "..."],
  "papers": [{"title": "...", "authors": ["..."], "abstract": "...", "url": "..."}],
  "excerpts": {"http://arxiv.org/abs/2506.22084v1": "text [...] text"},
  "passage_scores": [
    {"paper": "http://arxiv.org/abs/2506.22084v1", "chunk": 12, "section": "method",
     "heading": "3 proposed method", "bm25": 1.0, "dense": 0.49,
     "section_multiplier": 1.3, "score": 0.97, "preview": "first 120 chars..."}
  ],
  "answer": "Intro.\n1. Claim [3].",
  "final_answer": "Intro.\n1. Claim [1].",
  "cited": [{"title": "...", "authors": ["..."], "abstract": "...", "url": "..."}],
  "checker_reply": "1|SUPPORTED|[1] \"exact quote\"",
  "judgements": {"1": {"verdict": "SUPPORTED", "quotes": {"1": "exact quote"}}},
  "results": {"1": {"verdict": "SUPPORTED", "reason": "", "evidence": [[1, "exact quote"]], "rejected": []}},
  "unchecked_claims": [{"number": 2, "claim": "2. A claim the checker skipped [1]."}]
}
```

Notes:

- String keys are used for claim numbers because JSON object keys are strings.
- In follow-up mode, a turn's log intentionally records the session-wide `queries`
  and all session `papers` (no retrieval happens per turn); `cited` and the verdict
  fields are turn-specific. See ADR-0005.
- `unchecked_claims` is empty when every cited claim was judged. It names the claim
  number and the exact claim line, so a partial checker reply is visible after the
  terminal scrolls away.
- `results[*].rejected` holds quotes the checker supplied for a cited source but code
  could not find in that source. `--show-evidence` prints them; the field is additive
  and absent from older logs.
- `passage_scores` holds one row per scored chunk from the top 5 papers (`bm25` and
  `dense` normalized 0..1, `section_multiplier`, and the final `score`), so a retrieval
  decision can be replayed. Each row stores a 120-character `preview`, not the chunk
  text. The field is additive and empty for runs without `--full-text`.
- Logs contain full abstracts and excerpts. Treat them as potentially sensitive
  research content and review before sharing.
- Logs never contain `GROQ_API_KEY`.

## 3. Text caches — `data/text/<paper-id>.txt`

UTF-8 plain text, pages joined by blank lines. Name derives from the PDF stem
(arXiv ID including version). No metadata or page markers. Regenerated by deleting
the file and re-running `--extract`.

## 4. Summary cache — `data/summaries/<paper-id>.txt`

UTF-8 plain text, the model's summary only. No prompt, model name, or timestamp is
stored, so cached summaries cannot be attributed to a model or prompt revision.
Delete to regenerate.

## 5. PDF cache — `data/pdfs/<paper-id>.pdf`

Raw bytes from arXiv. `.part` files are transient writes and are replaced atomically
with `Path.replace`. A crash can leave a `.part` file; it is ignored on later runs.

## 6. Golden sets — `eval/questions.json` and `eval/heldout.json` (tracked)

A JSON array:

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | string | yes | Unique, stable identifier |
| `question` | string | yes | Natural-language question |
| `expected` | list[string] | yes | Bare arXiv IDs without version |
| `notes` | string | no | Why these papers are expected |
| `queries` | list[string] | no | Only for a custom `--fixed-queries` diagnostic; the shipped dev and held-out sets never store queries |

`eval/questions.json` is the 18-question dev set. `eval/heldout.json` is a disjoint
8-question set. Tests assert unique IDs, non-empty `expected`, no stored `queries` in
either shipped set, and that the two sets share no ID or question text. The loader still
accepts `queries` so older custom files remain usable with `--fixed-queries`.

## 7. In-memory only

`ResearchSession`, `AnswerTurn`, `CheckReport`, `Judgement`, `Result`, `Recall`,
`EvalQuestion`, and `EvalResult` are not persisted except as mapped into the run log
fields above. `Judgement.quotes` maps source number → quote; `Result.evidence` is a
tuple of `(source number, verified quote)` and `Result.rejected` is a tuple of
`(source number, quote that failed verification)`.

Web conversations are also in-memory only: `Conversation` holds a `ResearchSession`,
its `AnswerTurn`s, the `full_text` choice, and a lock, inside a bounded
`SessionStore` (25, oldest evicted). Nothing is written to `data/`, and the web layer
does not write run logs. The JSON shape sent to the browser (session, turn, verdicts,
evidence) is an API contract documented in `API_SPEC.md` §2, not a file format.

## 8. Compatibility rules

- Never change the meaning of an existing run-log field; add new fields instead.
- `model`, `package_version`, `unchecked_claims`, and `results[*].rejected` are
  additive fields (2026-12-01); older logs simply lack them.
- If `Paper` gains a field, update `load_papers()` and the search-file format
  together, and keep old files loadable (default missing values).
- Caches are disposable; schemas there need no migration.
- There is no retention policy. `data/` grows until the user deletes files.
