# Deployment and Operation

## 1. There is no deployment target

ResearchOS is not a service. It has no Dockerfile, no server entry point, no
platform configuration, and no CI/CD. "Deployment" means installing it locally in a
virtual environment and running the CLI. Do not describe it as deployed or hosted.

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
pip install -r requirements.txt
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

Always invoke modules from the repository root (or install the package first; there
is no packaging metadata yet):

```bash
python -m researchos.main --help
python -m researchos.main "graph neural networks" --max-results 5
python -m researchos.main --ask "What reduces over-smoothing in GNNs?" --show-evidence
python -m researchos.evaluation --limit 3
```

Data directories are created on demand. Paths are anchored to the repository root in
`researchos/config.py`, so data does not depend on the current working directory, but
the package must be importable.

## 5. Upgrade

```bash
git pull
source venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

No migrations are needed: caches are disposable files and JSON formats are stable.
If `Paper` or run-log fields change, follow the compatibility rules in
`docs/DATABASE_SCHEMA.md`.

## 6. Operational limits

- Searches and PDF downloads are rate-limited by polite delays; do not remove them.
- Groq free-tier token limits cause 429s; the client waits 25 s and retries twice.
- A full 18-question evaluation takes several minutes at the default 5 s spacing.
- Long runs print progress to stderr, so redirect stdout for clean answer capture:

  ```bash
  python -m researchos.main --ask "..." > answer.txt
  ```

## 7. Backups and retention

Only `data/` and `.env` are machine-local state. `data/` can be regenerated except
for run logs, which are the only record of past answers. There is no automatic
cleanup. Back up `data/runs/` if runs matter; do not back up `.env` into a repository.

## 8. Reproducibility caveats

- `requirements.txt` uses minimum versions and there is no lockfile. `--full-text`
  additionally depends on `torch` (via `sentence-transformers`) and downloads the
  `all-MiniLM-L6-v2` weights on first use; offline runs fall back to BM25.
- `GROQ_MODEL` is a free-text string; answers and generated queries vary by model.
- arXiv content and relevance ranking change over time.
- Run logs written before 2026-12-01 lack a model name and package version; current
  logs record both but not the prompt version or full prompts, so old runs cannot be
  fully reproduced.

## 9. Future hosting (not implemented)

A web UI, hosted API, or scheduled service would require a new architecture: a server,
authentication, a database, secret management, and cost controls. That is a Phase 5
proposal requiring an ADR. Nothing in the current code is designed for multi-user or
untrusted deployment.
