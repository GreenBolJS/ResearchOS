# ResearchOS — Session Handoff

Handoff date: **2026-12-02 (continuation)**. This is the latest handoff. Read
`CURRENT_STATUS.md` for the broad picture and `TODO.md` for remaining work.

## 1. Current objective

Finish the frontend/backend integration of the localhost web UI that the previous
session started. That session had already added `researchos/web.py`, the vanilla
`researchos/webui/` frontend, the in-memory session store, packaging, and 19 API tests.
This session made the citation-check data visible per claim, hardened the HTTP adapter,
and covered the handler with tests.

## 2. Work completed

- **Turn payload now includes `claims`.** `turn_payload()` serializes the cited lines of
  `raw_answer` in checker order, so `verdicts["n"]` describes `claims[n-1]`. The raw
  answer is used because verdict notes are appended to the rendered answer.
- **Claim-level citation panel in the browser.** Each answer has a collapsible
  "Claim-level citation check": one row per cited claim with a verdict badge
  (Supported / Partly supported / Could not verify / Not supported / Not checked), the
  checker's reason, the claim with linked citation numbers, verified quotes, and
  rejected quotes. Claims the checker skipped are listed separately when their text is
  not already among the cited lines. Rendering uses `textContent` only; links are
  limited to `http(s)` and use `noopener noreferrer`.
- **Handler hardening.** An invalid or oversized `Content-Length` now sets
  `close_connection = True`; the oversized body is deliberately unread, so leftover
  bytes cannot be parsed as the next keep-alive request.
- **Handler tests (TD-33 closed).** A harness calls `do_GET`/`do_POST`/`do_DELETE` with
  in-memory `rfile`/`wfile`. It covers API routing and JSON error shapes, static MIME
  types, traversal rejection, malformed/non-object/oversized bodies, invalid
  `Content-Length`, and the create/get/follow-up/delete lifecycle. No socket is opened.
- **Tests.** `tests/test_web.py` grew from 19 to 33 tests; the suite is now 244 passed
  (241 test functions in 16 files; three parametrized cases add three collected tests).
- **Docs.** Updated `API_SPEC.md`, `ARCHITECTURE.md`, `TESTING.md`, `CURRENT_STATUS.md`,
  `CHANGELOG.md`, `TODO.md`, `docs/context.md`, `README.md`, and this handoff.

## 3. Files created or modified in this session

- `researchos/web.py` — `claims` in the turn payload; connection close on bad framing.
- `researchos/webui/static/app.js` — claim-level check panel and quote rows.
- `researchos/webui/static/app.css` — panel, verdict-badge, and quote styles.
- `tests/test_web.py` — 3 payload tests and 11 handler tests plus the in-process harness.
- `docs/API_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`,
  `docs/CURRENT_STATUS.md`, `docs/CHANGELOG.md`, `docs/TODO.md`, `docs/context.md`,
  `README.md`, `docs/HANDOFF.md`.

No files were deleted. No dependency, CLI flag, or `ResearchSession`/`AnswerTurn`
signature changed.

## 4. Current implementation state

- CLI behavior is unchanged; `researchos`, `researchos-eval`, `researchos-web`, and
  module invocation still work.
- `researchos-web` / `python -m researchos.web` serves the frontend and JSON API on
  `127.0.0.1` (default port 8000).
- First questions run the real pipeline; follow-ups reuse the session's papers and never
  search arXiv again. `full_text` is fixed at session creation; `show_evidence` can
  change per turn.
- The claim panel is driven entirely by the API payload; the frontend does not
  re-derive verdicts or re-verify quotes.
- Conversations remain memory-only, bounded to 25, and lost on restart.
- No auth, TLS, CSRF token, or `Host` validation. Localhost only.
- Live web answers are still unverified because the first question needs arXiv, and
  `export.arxiv.org/api/query` returns HTTP 403 from this network.

## 5. Verification executed (actual results)

| Command / check | Result |
|---|---|
| `venv/bin/python -m pytest -q` | **244 passed in 0.23 s**, exit 0 (2026-12-02) |
| `venv/bin/python -m pytest tests/test_web.py -q` | **33 passed in 0.06 s**, exit 0 (2026-12-02) |
| `node --check researchos/webui/static/app.js` | exit 0 (2026-12-02) |
| `curl /api/health` on port 8766 | 200; `groq_configured: true`, model `openai/gpt-oss-120b` |
| `curl /` and `/static/app.js` | 200 `text/html` and 200 `text/javascript; charset=utf-8` |
| Synthetic claim panel in Chromium | 1 panel, verdicts "Supported"/"Partly supported", 3 quotes (1 rejected), unchecked fallback rendered, 2 rail sources |
| Manual page use | A typed question reached `POST /api/sessions`; server returned the expected 503 for the arXiv 403 block |

The synthetic panel check set `state.session` in the page and called `render()`, so it
exercised the real render path without arXiv or Groq. It does not prove live answer
quality, and no live web answer completed.

## 6. Outstanding failures

- No live web answer or CLI retrieval run can complete while
  `export.arxiv.org/api/query` returns HTTP 403. The 503 in the server log was the
  expected block mapping, not a regression.
- TD-25 (`--summarize`, end-to-end `--ask --full-text`) remains unverified live.
- TD-27, TD-28, and TD-31 remain open because their acceptance needs a recorded live
  retrieval run.

## 7. Known limitations

1. Web conversations are memory-only, capped at 25, and lost on restart (TD-32).
2. Browser JavaScript has no unit tests; the claim panel was checked with synthetic
   state in Chromium (TD-33 covered the Python handler only).
3. The server has no auth and must not be exposed beyond localhost.
4. No streaming: a first question can take a while and the browser waits for the full
   response. A process-wide work lock serializes research jobs.
5. The claim panel repeats quote lines that the answer also contains when "Show
   evidence" is checked; it is collapsed by default.
6. Generated queries vary at temperature 0.2; retrieval scores are samples.
7. The citation checker is an LLM; code verifies quotes, not claim entailment.
8. `--full-text` imports `torch` and downloads a ~90 MB model on first use.

## 8. Exact next steps

1. **When arXiv API access returns**, run a live web question and a follow-up in
   Chromium. Compare citations, per-turn sources, and the claim panel with the CLI for
   the same question; confirm the follow-up reuses the same papers.
2. Then run and record:
   ```bash
   venv/bin/python -m researchos.evaluation --delay 5
   venv/bin/python -m researchos.evaluation --file eval/heldout.json --delay 5
   ```
   Record model, date, queries, pooled recall, recall@k, MRR@k, nDCG@k, and missing IDs
   in `EVALUATION.md`, `CURRENT_STATUS.md`, and `CHANGELOG.md`. Close TD-27/TD-28 only
   after a recorded run.
3. TD-25: run `python -m researchos.main --ask "<question>" --full-text
   --show-evidence --log` with real credentials; confirm exit 0 and `passage_scores`.
4. Optional next engineering item: TD-32 (persist conversations; needs an ADR) or
   browser-JS checks for the claim panel.
5. Commit and push when asked; do not push unasked.

## 9. Important decisions

- **No new ADR.** Adding `claims` to the turn payload and rendering it is an additive
  change inside ADR-0008; the architecture, dependencies, and session lifecycle are
  unchanged.
- The claim panel reads the API's `claims`/`verdicts`/`unchecked_claims`; it does not
  re-check quotes or duplicate citation logic in JavaScript.
- Handler tests call the handler methods in-process (fake `rfile`/`wfile`) rather than
  opening a socket, keeping the suite offline and fast.
- Bad request framing closes the connection instead of leaving unread bytes on a
  keep-alive socket.
- The frontend stays vanilla HTML/CSS/JS with no build step; no `innerHTML` for paper
  or model text.

## 10. Information to avoid repeating work

- TD-33 is done; do not re-add it. The previous verified count was 230 tests; the
  current count is **244** (33 web tests).
- Do not claim a live web answer, a live retrieval score, or a `--full-text` run was
  verified. The last real generated-query score remains 13/18 hits, mean recall 0.65
  (2026-12-01, pre-recovery).
- Do not bypass the arXiv 403 by scraping another endpoint or rotating user agents.
- Do not expose the server with `--host 0.0.0.0` as if it were safe; it has no auth.
- Do not re-add tuned `queries` to `eval/questions.json` or paper titles to the planner
  prompt; tests fail if you do.
- Do not describe the web UI as deployed, hosted, multi-user, or persistent.
- Do not use `innerHTML` for paper or model text.
- `data/` is gitignored; `eval/` is tracked. Web conversations never touch disk.
