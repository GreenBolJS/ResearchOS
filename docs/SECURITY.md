# Security

## 1. Scope and threat model

ResearchOS is a single-user local CLI. It has no authentication, authorization,
sessions, or network listeners, so classic web threats (XSS, CSRF, IDOR, session
fixation) do not apply. The relevant risks are:

1. Leaking the Groq API key.
2. Sending private research interests to third parties (arXiv, Groq).
3. Storing paper text and run logs that the user may later share inadvertently.
4. Processing untrusted inputs: arXiv XML, PDFs, and LLM output.
5. Supply-chain risk from unpinned dependencies.

## 2. Secrets

- The only secret is `GROQ_API_KEY`, read from `.env` at the repo root.
- `.env` is gitignored; `.env.example` contains placeholders only.
- The key is passed as a function argument to `groq_client.complete()` and sent only
  in the `Authorization: Bearer` header to `https://api.groq.com`.
- Run logs do **not** include the key, prompt headers, or environment. Verified by
  inspecting `ResearchRun.to_dict()`; there is no environment dumping anywhere.
- Do not print the key, paste it into chat, commit it, or put it in a shell command
  that is recorded in history. Prefer editing `.env` directly.

If a key leaks: revoke it at the provider immediately, create a new one, and update
`.env`. Nothing in the repository needs to change.

## 3. Data at rest

| Data | Location | Sensitivity |
|---|---|---|
| API key | `.env` | Secret |
| Search results | `data/searches/` | Research interests |
| PDFs | `data/pdfs/` | Third-party copyrighted content |
| Extracted text | `data/text/` | Same |
| Summaries | `data/summaries/` | Derived content |
| Run logs | `data/runs/` | Questions, abstracts, excerpts, model output |

`data/*` is gitignored except `data/.gitkeep`. Run logs and extracted text are the
most likely accidental disclosure: they contain full abstracts and excerpts. Review
before sharing, and delete files that are no longer needed. There is no encryption
and no retention policy.

## 4. Network behavior

- arXiv: `https://export.arxiv.org/api/query` and PDF URLs converted to `https://`.
- Groq: `https://api.groq.com/openai/v1/chat/completions`.
- No telemetry, analytics, or other outbound calls.
- Research questions, generated queries, abstracts, and excerpts are sent to Groq.
  Do not use the tool with material that may not be shared with that provider.

## 5. Untrusted input

- **arXiv XML** is parsed with `xml.etree.ElementTree`. No custom entity resolution
  or external DTD handling is enabled; `defusedxml` is not used. The parser expects
  well-formed Atom; malformed XML raises and is reported by the caller.
- **PDFs** are parsed by `pypdf`. A malicious PDF could exploit a parser bug; only
  download papers you would open in a PDF viewer. PDFs are written to disk before
  parsing.
- **LLM output** is treated as text: markdown emphasis is stripped, citations are
  parsed with regexes, and nothing is executed. There is no `eval`, `exec`, or shell
  invocation anywhere in the package.
- **Prompt injection** is a real but limited risk: abstracts and excerpts are
  untrusted text placed in prompts and could contain instructions. The model is
  instructed to use sources only, but it can still be influenced. The code-level
  quote check limits fabricated citations, not misleading prose. Treat answers as
  leads, not conclusions.

## 6. Filesystem behavior

- Filenames are derived from arXiv IDs and sanitized by replacing anything outside
  `[A-Za-z0-9._-]`; path traversal via an ID is not possible because `/` is replaced.
- Download paths are joined under `data/pdfs/`; there is no user-supplied output path
  for downloads.
- `--load` reads any path the user supplies; this is intentional local behavior.
- Writes create parent directories. PDF writes use a `.part` file followed by
  `replace()`; there is no fsync.

## 7. Dependencies

`requests`, `pypdf`, `python-dotenv`, `rank-bm25`, and `sentence-transformers` with
`>=` minimums and no lockfile; `pytest` is a `dev` extra. Dependencies are declared in
`pyproject.toml`. There is no automated vulnerability scanning or dependency pinning.
If this becomes a shared tool, add a lockfile and a scanning step (see `TODO.md`).

## 8. Security checklist for changes

- [ ] No secret added to a tracked file, fixture, log, or error message.
- [ ] New network destinations documented here and in `DATA_FLOW.md`.
- [ ] New file paths sanitized and confined to intended directories.
- [ ] No `eval`/`exec`/`subprocess` with untrusted input.
- [ ] LLM and remote content still treated as data, not instructions.
- [ ] Run-log fields reviewed for sensitive content.
- [ ] Dependency additions justified and recorded.

## 9. Reporting

This is a personal project with no security contact. If it is published, add a
contact address here and a private disclosure process before accepting outside use.
