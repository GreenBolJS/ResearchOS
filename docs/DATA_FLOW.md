# Data Flow

All flows are synchronous and run in one process. The CLI uses the main thread; the
optional web server handles each request in a worker thread. No data leaves the machine
except arXiv search/PDF requests and Groq chat-completions calls.

## 1. Search flow

```
user phrase
  → build_query(match="phrase")           ti:"..." OR abs:"...";
                                          au:/ti:/abs: fields ANDed explicitly
  → GET export.arxiv.org/api/query        params: start=0, max_results, sortBy, sortOrder
  → parse_arxiv_response(xml)             Atom entries → Paper(title, authors, abstract, url)
  → main.format_paper()                   truncated terminal view
  → optional save_papers()                data/searches/<slug>-<timestamp>.json
```

- `--sort relevance` maps to `sortBy=relevance`; `newest` to `submittedDate`.
- Plain quotes in the user's phrase are stripped before building the query. Explicit
  field values such as `ti:"attention is all you need"` and `au:goodfellow` are kept
  and combined with AND.
- `--load` bypasses search and reads a saved JSON list.
- No pagination: `start` is always 0.

## 2. Download and extract flow

```
Paper.url (/abs/ID)
  → pdf_url()            https://arxiv.org/pdf/ID
  → download_pdf()
       path = data/pdfs/<safe-id>.pdf
       if exists: return (no request)
       GET → write <name>.pdf.part → replace with <name>.pdf → sleep 3 s
  → extract_text()       pypdf pages → join with blank lines
  → extract_text_to_file()  data/text/<same-stem>.txt
```

- `paper_id()` takes the substring after `/abs/` and replaces unsafe characters;
  old-style IDs (`hep-th/9901001v1`) become `hep-th_9901001v1`.
- PDFs are cached by ID; there is no freshness check or re-download flag.
- Empty or unreadable PDFs raise `ValueError`; scanned PDFs have no extractable text.
- Failures are per-paper: the batch continues and reports a failure count.

## 3. Summarize flow

```
Paper + optional data/text/<id>.txt
  → build_source(): full text truncated to 12,000 chars, else abstract
  → complete(SYSTEM_PROMPT, source, key, model)      1 LLM call
  → data/summaries/<id>.txt                          cached
```

- Cache hit returns the file without an LLM call; delete the file to regenerate.
- The prompt asks for 4–6 sentences: problem, method, result, one limitation.

## 4. Ask flow (one-shot and session)

```
question
  → generate_queries()             LLM: 3–5 phrases (list markers/quotes cleaned,
                                   near-duplicates deduplicated, max 5; chat-shaped
                                   replies, questions, and overlong plain phrases
                                   rejected; fallback: question); may include up to
                                   three complete-title ti: queries plus one broad
                                   phrase for multi-paper questions, or an au: query
                                   for a known author
  → for each phrase: search_arxiv(match="all_words"), every request paced by 3 s
      query form: (ti:"w" OR abs:"w") AND ... ; hyphen variants tried;
      stopwords dropped; oversmoothing/over-squashing normalized;
      au:/ti:/abs: fields ANDed as explicit clauses
      if a query returns nothing, or a ti: query has no strong title match:
        search_arxiv(relaxed content words, match="any_words"); rank the OR
        candidates by exact query/title/abstract coverage; keep the best per_query
      a timeout/connection error on one query is logged and skipped; the run
      raises only if every query failed
  → dedupe by Paper.url
  → [--full-text] rank papers by keyword overlap of title+abstract with question;
      top 5: download → extract_text → strip references → split at section
      headings (numbers kept) → tag each chunk abstract/method/experiments/
      conclusion/other → cut into 1,000-char chunks with 150-char overlap
      → score EVERY chunk of all 5 papers together:
          0.5·BM25_norm + 0.5·dense cosine, × section multiplier
          (method 1.30, experiments 1.25, conclusion 1.05, other 1.00)
      → abstract chunks skipped (already in the prompt); 3 best per paper,
        joined with " [...] " → excerpts[url]; every scored chunk becomes a
        passage_scores row {paper, chunk, section, bm25, dense,
        section_multiplier, score, preview}
  → format_sources(): [n] title (authors)\nAbstract: ...\nFull-text excerpts: ...
  → answer_from_sources():
        + last two turns of history (follow-ups only)
        1 LLM call, temperature 0.2
        plain_text() strips **bold** / *italic*
  → renumber_citations(): renumber by first appearance; drop invalid/uncited sources
  → if no citations: stop (no checker call)
  → check_claims(): one LLM call with numbered claims + cited sources
        parse lines "n|VERDICT|[src] \"quote\" ; [src] \"quote\""
  → apply_evidence(): for every cited source, require a quote that appears in
        title + abstract + excerpts (normalized, ≥4 words, "..." fragments allowed)
  → annotate_claims(): append "check: ..." notes; --show-evidence prints verified
        and rejected quotes
  → [--log] save_run() to data/runs/
```

The run record is written in a `finally` block, so partial runs (search failure,
LLM failure) still leave a log when `--log` is set.

## 5. Follow-up flow

```
research_session(question) → (first AnswerTurn, session)
  print answer + sources
  loop:
    read line from stdin            empty / exit / quit → stop; EOF/Ctrl-C → stop
    answer_question(session, q):
        same papers and excerpts (no arXiv search, no new full text)
        last 2 (question, citation-stripped answer) pairs as context
        answer → renumber → check → annotate
    print answer + numbered sources
    [--log] save one run log per turn
```

- Citation numbers are per-answer, so the same paper can change numbers between turns.
- `session.history` stores answers after stripping citation markers, capped to the
  last two turns when building the prompt.

## 6. Web conversation flow

```
browser GET /                         → static index.html
browser GET /api/health               → {status, groq_configured, model, sessions}
browser POST /api/sessions            → WebApp.create_session()
       {question, full_text, show_evidence}
     → research_session(question, key, model, ...)      same ask pipeline as §4
     → SessionStore.create()                            in-memory Conversation
     → 201 {session: ...}                               full serialized turns
browser POST /api/sessions/<id>/messages
       {message, show_evidence}
     → per-conversation lock
     → answer_question(session, message, ...)           same follow-up path as §5
     → append turn; 200 {session, turn}
browser GET /api/sessions/<id>        → 200 session, or 404 if evicted/expired
browser DELETE /api/sessions/<id>     → remove from the in-memory store
```

- The browser stores only the session ID in `sessionStorage`. A page reload re-fetches
  the conversation; a server restart or 25-session eviction produces 404, and the
  frontend clears the stale ID.
- Conversations are never written to `data/`; `full_text` excerpts are still cached as
  normal under `data/pdfs/` and `data/text/`.
- Citation numbers are per-turn. The session payload's `papers` list is only the rail;
  a turn's `cited` list defines its own numbers.
- Static files are read from `researchos/webui/`; the handler resolves paths and
  rejects anything outside that directory.

## 7. Evaluation flow

```
eval/questions.json (dev) or eval/heldout.json (held-out)
  → load_questions()             validate id/question/expected; optional notes/queries
  → per question:
      retrieval-only: generate_queries() by default, or --fixed-queries for a
                      custom file; gather_papers(); compare
      --answers: research() with a temp log file; read log; measure answer
                 coverage from cited papers; count verdicts plus unchecked_claims
  → measure_recall(): expected arXiv IDs vs retrieved URLs
  → measure_ranking(): recall@k, MRR@k, nDCG@k over the first --top-k URLs
  → judge_relevance() (--judge): LLM grades every retrieved paper; precision and
    precision@k over the graded pool
  → print per-question pooled recall, budgeted ranking, missing IDs; summary hits,
    mean recall, hits@k, recall@k/MRR/nDCG, judged precision, and with --answers:
    answer coverage, coverage hits, claims, support rate, verdicts
  → write_report() (--output): JSON record with metadata, options, summary, results
```

- `paper_key()` strips the `/abs/` prefix and trailing `vN`.
- Default spacing is 5 s between searches; `--delay 0` is possible but may trigger 429s.
  A rate-limited run should raise `--delay` (15 s completed on 2026-12-05).
- Evaluation logs are written to a temporary directory and deleted afterwards;
  `--output` keeps a durable JSON record.

## 8. Identity and caching

| Artifact | Key | Location |
|---|---|---|
| PDF | arXiv ID with version | `data/pdfs/<id>.pdf` |
| Extracted text | Same stem as PDF | `data/text/<id>.txt` |
| Summary | arXiv ID with version | `data/summaries/<id>.txt` |
| Search results | slug + local timestamp | `data/searches/*.json` |
| Run log | timestamp + slug | `data/runs/*.json` |

Because IDs include the version (`2506.22084v1`), a new version is a new cache entry.

## 9. Timing and external limits

| Operation | Delay / retry |
|---|---|
| arXiv search | 3 s between agent queries; 5 s default in evaluation |
| arXiv transient errors | 4 attempts, 5/10/20 s backoff or `Retry-After` |
| PDF download | 3 s after each successful download |
| Groq 429 | 25 s wait, 2 retries |
| HTTP timeouts | arXiv 10 s; PDF 30 s; Groq 60 s |

## 10. Data volume in prompts

- Each source: title, up to 3 authors, abstract, optional up to ~3,000 characters of
  excerpts (3 × 1,000 from up to 5 papers).
- Up to 3 queries × 4 results = at most 12 unique papers by default.
- Answer prompt asks for 120–220 words, 3–6 items, ≤2 citations per item.
- Summaries read at most 12,000 characters of paper text.
