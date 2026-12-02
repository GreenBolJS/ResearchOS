# ADR-0008 — Local web UI and in-memory conversation API

- Status: Accepted
- Date: 2026-12-02

## Context

The project is a CLI-first, local tool (ADR-0001). Follow-up conversations already
exist through `ResearchSession`, `AnswerTurn`, and `answer_question()` (ADR-0005), but
they are only reachable from an interactive terminal loop. The requested next step is a
clean, classic browser frontend that keeps a multi-turn conversation with the same
backend behavior.

Adding any browser surface changes the architecture: it introduces a listener, request
parsing, browser state, and a public HTTP shape. The project still has no database, no
user accounts, and no deployment target, and it should not grow infrastructure it does
not need.

## Decision

1. **Use one small local server built on the standard library.** `researchos/web.py`
   uses `ThreadingHTTPServer` and `BaseHTTPRequestHandler`. No web framework, ASGI
   server, or new runtime dependency is added.
2. **Serve a vanilla HTML/CSS/JS frontend.** The assets live in
   `researchos/webui/` and are packaged with the Python distribution. There is no
   Node.js build step, bundler, or client framework. The visual design is a classic,
   paper-like editorial layout: serif body text, restrained rules, and a single accent
   color.
3. **Reuse the existing research pipeline unchanged.** The web layer calls
   `research_session()` for the first question and `answer_question()` for follow-ups,
   exactly like the CLI. `show_evidence`, `full_text`, citation checking, and
   source-number semantics are identical.
4. **Expose a small JSON API under `/api/`.**
   `GET /api/health`, `POST /api/sessions`, `GET /api/sessions/<id>`,
   `POST /api/sessions/<id>/messages`, and `DELETE /api/sessions/<id>`.
   Each response carries the full serialized conversation, so the browser never needs
   to reconstruct citation state itself.
5. **Keep conversations in memory, bounded, and single-process.** `SessionStore` keeps
   at most 25 conversations in insertion order and evicts the oldest. There is no disk
   persistence; restarting the server ends conversations. A process-wide work lock
   runs one research pipeline at a time so arXiv/Groq pacing stays predictable; a
   separate per-conversation lock protects each turn list.
6. **Bind to localhost by default and do not implement authentication.** The server is
   a single-user local tool. `--host` exists for explicit overrides, but exposing it
   without adding authentication is out of scope and documented as unsafe.
7. **Add a `researchos-web` console script** while keeping
   `python -m researchos.web` supported.

## Consequences

Positive:

- The browser UI is optional; the CLI remains fully functional and unchanged.
- No new dependency, build toolchain, database, or deployment target.
- Multi-turn behavior, citation checking, and source display are shared with the CLI,
  so fixes apply to both.
- Package data is small (one HTML file, one CSS file, one JS file, one icon).

Negative:

- Conversations disappear on restart or when the 25-session bound evicts them. The
  frontend handles an expired session by clearing the stale identifier and asking the
  user to start again.
- The server is not safe to expose to untrusted networks: no auth, no TLS, no CSRF
  tokens, and an unvalidated `Host` header. It is documented as localhost-only.
- `ThreadingHTTPServer` keeps static/health requests responsive, but a process-wide
  work lock serializes research jobs. A second conversation waits for the current
  first question or follow-up to finish, which avoids firing overlapping arXiv/Groq
  requests. There is still no queue, timeout budget, streaming, or cancellation.
- The JSON API is a new compatibility surface. It is intentionally minimal and
  versionless; changes must keep the frontend and tests in sync.

## Alternatives considered

- **Server-rendered HTML with form posts.** Simpler in some ways, but every turn would
  reload the page and citation/evidence rendering would move to Python templates. A
  small JSON layer keeps rendering in one place and makes unit testing the transport
  layer easy.
- **React/Vite or another client framework.** Rejected: a build toolchain and Node.js
  dependency are disproportionate for a local single-user tool.
- **Flask/FastAPI.** Rejected: a new runtime dependency and a framework surface for five
  routes. The standard library is sufficient here.
- **Persist conversations to JSON or SQLite.** Plausible later, but it adds lifecycle
  and schema questions without a current requirement. Would need a superseding ADR.
- **Reuse the CLI process through a subprocess per request.** Rejected: it would lose
  the loaded papers between turns and re-run retrieval, defeating follow-ups.
