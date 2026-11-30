# ResearchOS: Project Context

Last updated: 2026-11-30 (after Step 18). Use this file to resume work or to brief a new chat.

## 1. About the project and the developer

- **ResearchOS** is an autonomous academic research assistant, built from the command line.
- The developer is a beginner in software engineering who knows basic Python and is learning professional practices.
- **Working agreements:**
  - Small steps, exact macOS terminal commands, a short explanation of each concept as it appears.
  - Wait for the developer to run commands and report results before continuing.
  - No unnecessary dependencies or abstractions.
  - The developer wants to move faster now. Steps may combine two features.
  - Prefer full-file replacements (`cat > file << 'EOF'`) over hand edits. Stale hand edits caused failing tests in Step 8.
- **LLM provider:** Groq (free tier). The model name is chosen by the developer and lives only in `.env`.

## 2. Environment

- macOS, Python 3.14.5, VS Code, zsh, virtual environment in `venv/`.
- Project path: `~/ResearchOS`. Remote: GitHub, branch `main`.
- Activate with `cd ~/ResearchOS && source venv/bin/activate`.
- `.env` (never committed) holds `GROQ_API_KEY` and `GROQ_MODEL`. `.env.example` is the template.
- `requirements.txt`: `python-dotenv`, `pytest`, `requests`, `pypdf`.

## 3. Directory structure and responsibilities

```
ResearchOS/
├── researchos/
│   ├── main.py                  # CLI (argparse), output formatting, wiring
│   ├── config.py                # paths + env settings (GROQ_API_KEY, GROQ_MODEL)
│   ├── models.py                # Paper (frozen dataclass: title, authors, abstract, url)
│   ├── ingestion/
│   │   ├── arxiv_client.py      # arXiv search, query building, alias/retry handling
│   │   └── pdf_downloader.py    # PDF download with cache, atomic write, polite delay
│   ├── processing/
│   │   ├── pdf_text.py          # PDF -> text via pypdf
│   │   ├── passages.py          # keyword-ranked full-text passages for --full-text
│   │   └── summarizer.py        # LLM summary of one paper, cached
│   ├── llm/
│   │   └── groq_client.py       # the only code that talks to Groq: complete(), LLMError
│   ├── agents/
│   │   ├── research_agent.py    # --ask pipeline: plan, search, read, answer, check
│   │   └── citations.py         # pure functions: renumber, quotes, verdicts
│   ├── evaluation.py            # golden-set retrieval/citation evaluation + fixed queries
│   └── storage/
│       ├── json_store.py        # save/load papers as JSON
│       └── run_store.py         # ResearchRun record + JSON run logs
├── eval/
│   └── questions.json           # 18 golden questions + expected ids + fixed queries
├── tests/                       # no internet or API key needed; fixtures in tests/fixtures/
├── data/                        # gitignored: searches/, pdfs/, text/, summaries/, runs/
├── README.md, requirements.txt, .gitignore, .env.example
```

## 4. Features and CLI usage

Run as `python -m researchos.main ...`

| Command | What it does |
|---|---|
| `"graph neural networks"` | Exact-phrase search over arXiv titles and abstracts |
| `--max-results N`, `--sort relevance\|newest` | Control result count and order |
| `--save` / `--load FILE` | Save results to `data/searches/` as JSON, or reload them |
| `--download` | Save PDFs to `data/pdfs/` |
| `--extract` | Download if needed, then extract text to `data/text/` |
| `--summarize` | Groq summary per paper (full text truncated to 12,000 chars, else abstract), cached in `data/summaries/` |
| `--ask "question"` | The research agent (see below) |
| `--show-evidence` | With `--ask`: print verified quotes under each cited line |
| `--full-text` | With `--ask`: read keyword-selected passages from the top 2 papers |
| `--log` | With `--ask`: save the run record to `data/runs/` as JSON |
| `python -m researchos.evaluation` | Golden-set retrieval recall; `--answers` adds citation-support metrics |

### How `--ask` works

1. **Plan:** the LLM turns the question into 3 short search phrases, each including the core topic.
2. **Gather:** each phrase is searched on arXiv with `match="all_words"` (every word must appear in title or abstract, any order). Results are deduplicated. A 3-second delay between searches.
3. **Read (optional):** with `--full-text`, rank papers by keyword overlap with the question, download the top 2, extract their text, and keep 3 passages of ~800 characters each. Passages are ranked by keyword overlap and returned in document order; references are stripped first.
4. **Answer:** the LLM answers from the retrieved abstracts and excerpts only: one intro sentence, 3-6 one-line numbered items, at most two citations per line, plain text, no concluding summary.
5. **Renumber:** citations are renumbered 1, 2, 3... by first appearance, and only cited papers are kept.
6. **Check:** a second LLM call gives, for each claim, a verdict and one exact quote per cited source. Code then verifies each quote appears in that source's title, abstract, or full-text excerpts (case, dash and curly-quote normalization; minimum 4 words; `...` fragments allowed).
7. **Annotate:** weak lines get a note. Progress and the check summary go to stderr.
8. **Log (optional):** with `--log`, save a `ResearchRun` JSON record to `data/runs/`: search phrases, retrieved papers, excerpts, raw answer, checker reply, parsed judgements, and final verdicts. The record is written even if the check fails.

### Verdict rules (in `citations.py`, applied in order)

1. Checker says UNSUPPORTED -> UNSUPPORTED.
2. No cited source has a verified quote -> UNVERIFIED ("could not verify").
3. Some cited sources lack a verified quote -> PARTIAL ("no verified quote for [n]").
4. Otherwise the checker's verdict stands.

Graceful degradation: if the check call fails, the answer is still shown with a warning.

## 5. Design principles used so far

- **Separate pure logic from I/O.** Parsers, formatters and `citations.py` do no network work, so they are easy to test.
- **One module owns each external dependency.** `groq_client.py` for the LLM, `json_store.py` for the storage format, `pdf_text.py` for pypdf.
- **Tests never touch the network.** They use `monkeypatch` fakes, `tmp_path`, `capsys`, and a small XML fixture. A tiny valid PDF is built in memory.
- **Cache expensive work:** PDFs, extracted text and summaries are reused. Delete a file to regenerate it.
- **Verify, don't trust, LLM output:** `plain_text()` strips markdown, `cited_numbers()` inspects citations, quotes are string-matched in code.
- **Failures should be diagnosable:** "could not verify" (the evidence check failed) is separate from "not supported" (the checker found no support).
- **Read selectively:** full text is split into passages and ranked before it reaches the LLM, so prompts stay small.
- **Log the run:** save the queries, retrieved papers, checker reply, and verdicts so a bad result can be inspected after the terminal scrolls away.
- **Measure, don't guess:** `eval/questions.json` plus `researchos.evaluation` gives a repeatable retrieval/citation baseline before changing prompts or retrieval.

## 6. Progress history

| Step | What was done | Tests after |
|---|---|---|
| Setup | Structure, venv, requirements, .gitignore, README, Git and GitHub | 1 |
| 1 | `Paper` model | 3 |
| 2 | arXiv client with parse/fetch split | 7 |
| 3 | CLI with argparse | 11 |
| 4 | Phrase queries, `--sort`, JSON storage, `--save/--load` | 21 |
| 5 | PDF download and text extraction | 33 |
| 6 | Groq client and `--summarize` | 43 |
| 7 | `--ask` agent | 49 |
| 8 | `ti:`/`abs:` search, cited-only sources, plain text, README rewrite | 55 |
| 9 | `all_words` matching for the agent, citation-at-end-of-sentence rule | 59 |
| 10 | `citations.py`, renumbering, structured answers, LLM claim check | 69 |
| 11 | Quote verification and scope question | 78 |
| 12 | Per-citation quotes, UNVERIFIED verdict, 2-citation cap, `--show-evidence` | 83 |
| 13 | Dropped SCOPE field, tolerant checker parsing, retry on Groq 429 | 88 |
| 14 | Full-text excerpts for the top 2 papers, passage ranking, docs | 100 |
| 15 | Per-run JSON logs (`--log`), checker reply/judgements, run store | 105 |
| 16 | Golden-set evaluation, retrieval recall, optional citation metrics | 114 |
| 17 | Fixed retrieval queries, hyphen aliases, arXiv 429/timeout retries, docs | 123 |
| 18 | Cross-domain golden set (LLMs, retrieval, RL, vision), data regression test | 124 |

## 7. Known issues and lessons learned

- **Test counts:** the assistant miscounted several times. Always verify with `python -m pytest --collect-only -q | tail -3`.
- **Citation failures observed:** a real paper attached to a claim it does not support (graph attention paper cited for over-smoothing); an AGNN citation attached to a residual-connections claim; claims stretched beyond a paper's domain.
- **The checker is an LLM**, so it is not independent of the writer. Errors went both ways: too lenient (multi-citation lines) and too harsh (non-verbatim quotes).
- **Scope flag removed in Step 13.** The model-judged NARROW label was noisy (4 of 6 lines flagged in Step 12) and inconsistent. The answer prompt now names the domain in the item itself instead.
- **Quote check limits:** code proves a quote exists, not that it proves the claim. In the Step 13 run, 3 of 5 "supported" lines had a quote covering only part of the claim.
- **Fake LLM replies in tests were too polite.** The real checker's format differed, and the check silently did nothing while 83 tests passed. `check_claims` now warns and prints the raw reply when nothing parses.
- **Groq free tier caps tokens per minute (8,000 on the current model).** `complete()` waits 25s and retries twice on HTTP 429.
- **Summaries** use only the first 12,000 characters, so conclusions may be missed.
- **Abstracts only** by default in `--ask`, so answers are shallow; `--full-text` adds 3 excerpts from 2 papers.
- **Full-text selection is keyword-based.** In the Step 14 run it read an analysis paper the answer never cited, and all displayed evidence quotes still came from abstracts. The heuristic does not distinguish method papers from analysis papers.
- **The checker can be too harsh.** In Step 14 a supported claim was marked UNVERIFIED because the checker's quote was not verbatim. The rejected quote is not printed in the terminal, but it is saved in the `--log` JSON.
- **Step 15 logged run:** claim 1 cited [1][2], but the checker supplied a quote only for [2], and that quote was a paraphrase. The run log made both facts visible; the claim stayed UNVERIFIED.
- **Scope leak in Step 14.** The answer presented Grug (a heterogeneous-GNN method) as general. The prompt's scope rule did not catch it.
- **Wording overreach in Step 14.** The answer said DropNode discards "edges or nodes"; the abstract only says "part of a graph".
- **Golden set (Step 18).** `eval/questions.json` now has 18 questions across graph neural networks, transformers/LLMs, retrieval, reinforcement learning, and computer vision. It is still small, so treat the aggregate as a regression check, not a benchmark.
- **Step 16 baseline (retrieval only, LLM-generated queries, 10 questions):** 6/9 questions hit at least one expected paper, mean recall 0.52; one question failed on an arXiv read timeout. The same over-smoothing question scored 1.00 in a 3-question run and 0.17 in the full run because the LLM generated different queries. DropNode and broad architecture questions scored 0.00.
- **Step 17 baseline (retrieval only, fixed queries, 10 questions):** 10/10 questions hit at least one expected paper, mean recall 0.78, no failures. Weak spots are the broad "main approaches" question (0.50: found 3 of 6 expected methods) and the GNN-architectures question (0.50: missed GCN and GIN at top-4 depth). Fixed queries make retrieval scores repeatable; `--answers` still uses generated queries.
- **Step 18 baseline (retrieval only, fixed queries, 18 questions):** 18/18 questions hit at least one expected paper, mean recall 0.88, no failures. The new cross-domain questions all scored 1.00. The remaining misses are in the original GNN set at top-4 depth: broad approaches 0.50, topology 0.50, architectures 0.50, deep-GNN limits 0.33.
- **Exact titles are not always enough.** arXiv relevance search buried the original Transformer and GAN papers even for their exact titles because many newer papers reuse those phrases. More specific topic queries ("sequence transduction attention mechanisms transformer", "framework estimating generative models adversarial process") retrieved them. An author-field search (`au:`) would be a better long-term fix.
- **arXiv rate limits are temporary but real.** A 1-second evaluation delay triggered 429s after roughly 20 requests; the block lasted over a minute and outlived 3s/6s retries. Evaluation now spaces requests 5 seconds apart, and the client retries 429/5xx with 5/10/20-second backoff (or `Retry-After`). A full 18-question run then completed cleanly.
- **Hyphen variants:** arXiv indexes "oversmoothing" and "over-smoothing" separately. `_word_clause` emits both spellings so `all_words` search is not defeated by punctuation.
- **`--answers` is expensive:** one plan, one answer, and one check call per question, plus PDFs with `--full-text`. Use `--limit` on the free tier. Evaluation logs are temporary; use `--log` on a normal run to keep one.
- **Exact-phrase search** (direct CLI) can miss differently worded papers.
- **Not yet confirmed:** the quality of PDF text extraction (Step 5 output was never reported), and the Step 12 mHC-GNN "could not verify" line (abstract not yet checked).

## 8. Open items

1. Choose Step 19:
   - **Interactive follow-up mode (recommended):** keep the current sources and answer follow-up questions in one session. Biggest UX improvement now that retrieval is repeatable.
   - **Smarter summaries:** abstract + intro + conclusion instead of the first 12,000 characters.
   - **Deeper retrieval experiment:** re-run `python -m researchos.evaluation --per-query 8` to see whether the four GNN misses improve; only change the default if it clearly helps.
   - **Add an answer-coverage metric:** check whether the generated answer mentions the expected papers, not just whether retrieval found them.
   - **License** for the README.
2. Other candidates: a web UI, author/title-aware search (`au:`), more sources (Semantic Scholar, OpenAlex, PubMed), structured paper extraction.

## 9. Quick verification commands

```bash
python -m pytest
python -m pytest --collect-only -q | tail -3
python -m researchos.main --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" --show-evidence
python -m researchos.main --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" --full-text --show-evidence
python -m researchos.main --ask "What are the main approaches to reducing over-smoothing in graph neural networks?" --full-text --show-evidence --log
python -m researchos.evaluation
python -m researchos.evaluation --generated-queries --limit 3
python -m researchos.evaluation --answers --limit 3
git status
```
