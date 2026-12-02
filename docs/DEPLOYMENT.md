# Deployment and Operation

## 1. Local installation, not hosted deployment

ResearchOS runs locally. It has a command-line interface and an optional
localhost-only web UI, both backed by the same pipeline. It has no Dockerfile, no
hosted server configuration, and no CI/CD. "Deployment" means installing it in a virtual
environment and running a local command. Do not describe it as deployed or hosted.

The web server is a single-user convenience, not a service: conversations are in
memory, there is no authentication, and it binds to `127.0.0.1` by default.

## 2. Requirements

- Python 3.10 or newer (audited on 3.14.5).
- A Groq API key for `--ask`, `--summarize`, and evaluation (generated queries are the
  default; `--answers` always uses them). Only the explicit `--fixed-queries`
  diagnostic on a custom file avoids the LLM.
- Outbound HTTPS to `export.arxiv.org`, `arxiv.org` (PDFs), and `api.groq.com`.
  `export.arxiv.org` can return HTTP 403 for an IP-level robot block; that is reported
  as a failed question and is not retried.
- Disk space for PDFs and text under `data/` (grows without limit).

## 3. Install

```bash
git clone <repository-url>
cd ResearchOS
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

Edit `.env`:

```
GROQ_API_KEY=<your key>
GROQ_MODEL=<a model your Groq account can use>
```

Never commit `.env`. The file is gitignored. `.env.example` contains placeholders and
a `[TEMPLATE]` comment line that `python-dotenv` ignores.

## 4. Run

Always invoke modules from the repository root, or use the console scripts installed by
`pip install -e ".[dev]"`:

```bash
python -m researchos.main --help
researchos --help
researchos "graph neural networks" --max-results 5
researchos --ask "What reduces over-smoothing in GNNs?" --show-evidence
python -m researchos.evaluation --limit 3
researchos-eval --limit 3
```

Start the local browser UI:

```bash
python -m researchos.web
researchos-web --port 8000 --open
```

It serves `http://127.0.0.1:8000/` by default. Use `--host` only on a trusted machine;
there is no authentication. Stop it with Ctrl-C. Conversations and their loaded papers
live in memory and are lost on restart (or after the 25-session bound evicts them).

Data directories are created on demand. Paths are anchored to the repository root in
`researchos/config.py`, so data does not depend on the current working directory, but
the package must be importable.

## 5. Upgrade

```bash
git pull
source venv/bin/activate
pip install -e ".[dev]"
python -m pytest
```

No migrations are needed: caches are disposable files and JSON formats are stable.
If `Paper` or run-log fields change, follow the compatibility rules in
`DATABASE_SCHEMA.md`.

## 6. Operational limits

- Searches and PDF downloads are rate-limited by polite delays; do not remove them.
- Groq free-tier token limits cause 429s; the client waits 25 s and retries twice.
- A full 18-question evaluation takes several minutes at the default 5 s spacing.
- The web UI answers one request per worker thread. Two follow-ups to the same
  conversation are serialized; different conversations can run concurrently and can
  therefore hit Groq/arXiv limits at the same time.
- A first question can take a while (query planning, several arXiv searches, optional
  full-text downloads, answer, and checker). Keep the browser tab open; there is no
  background job or notification when it finishes.
- Long runs print progress to stderr, so redirect stdout for clean answer capture:

  ```bash
  python -m researchos.main --ask "..." > answer.txt
  ```

## 7. Backups and retention

Only `data/` and `.env` are machine-local state. `data/` can be regenerated except
for run logs, which are the only record of past answers. There is no automatic
cleanup. Back up `data/runs/` if runs matter; do not back up `.env` into a repository.

## 8. Reproducibility caveats

- `pyproject.toml` uses minimum versions and there is no lockfile. `--full-text`
  additionally depends on `torch` (via `sentence-transformers`) and downloads the
  `all-MiniLM-L6-v2` weights on first use; offline runs fall back to BM25.
- `GROQ_MODEL` is a free-text string; answers and generated queries vary by model.
- arXiv content and relevance ranking change over time.
- Run logs written before 2026-12-01 lack a model name and package version; current
  logs record both but not the prompt version or full prompts, so old runs cannot be
  fully reproduced.

## 9. Future hosting (not implemented)

The local web UI is not a hosted service. Making it reachable by other people would
require authentication, TLS, CSRF/proxy protections, durable conversation storage,
secret management, per-user isolation, and cost controls. That is a future architecture
change requiring an ADR. Nothing in the current code is designed for multi-user or
untrusted deployment.
