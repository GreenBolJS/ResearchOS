import re
import time
from pathlib import Path

import requests

from researchos.config import PDFS_DIR
from researchos.models import Paper

DOWNLOAD_TIMEOUT_SECONDS = 30


def paper_id(paper: Paper) -> str:
    """Turn 'http://arxiv.org/abs/2506.22084v1' into a safe name: '2506.22084v1'."""
    raw_id = paper.url.rsplit("/abs/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw_id)


def pdf_url(paper: Paper) -> str:
    """Convert an arXiv abstract URL into the matching PDF URL."""
    return paper.url.replace("/abs/", "/pdf/").replace("http://", "https://")


def download_pdf(
    paper: Paper, directory: Path = PDFS_DIR, delay: float = 3.0
) -> Path:
    """Download a paper's PDF and return its path. Skips files already saved."""
    path = directory / f"{paper_id(paper)}.pdf"
    if path.exists():
        return path

    response = requests.get(pdf_url(paper), timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()

    directory.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(response.content)
    partial.replace(path)

    time.sleep(delay)  # be polite to arXiv
    return path
