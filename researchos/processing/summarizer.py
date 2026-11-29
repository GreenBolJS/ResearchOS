from pathlib import Path

from researchos.config import SUMMARIES_DIR, TEXT_DIR
from researchos.ingestion.pdf_downloader import paper_id
from researchos.llm.groq_client import complete
from researchos.models import Paper

MAX_SOURCE_CHARS = 12000

SYSTEM_PROMPT = (
    "You are a research assistant. Summarize the given academic paper for a "
    "technically literate reader in 4-6 sentences: the problem, the method, "
    "the main result, and one limitation if stated. Use only the provided "
    "text. Do not invent details."
)


def build_source(paper: Paper, text_dir: Path) -> str:
    """Use the extracted full text if available (truncated), else the abstract."""
    text_path = text_dir / f"{paper_id(paper)}.txt"
    if text_path.exists():
        label = "Paper text (may be truncated)"
        body = text_path.read_text(encoding="utf-8")[:MAX_SOURCE_CHARS]
    else:
        label = "Abstract"
        body = paper.abstract
    return f"Title: {paper.title}\n\n{label}:\n{body}"


def summarize_paper(
    paper: Paper,
    api_key: str,
    model: str,
    text_dir: Path = TEXT_DIR,
    summaries_dir: Path = SUMMARIES_DIR,
) -> str:
    """Return a summary of the paper, reusing a saved one if it exists."""
    path = summaries_dir / f"{paper_id(paper)}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")

    summary = complete(SYSTEM_PROMPT, build_source(paper, text_dir), api_key, model)
    summaries_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(summary, encoding="utf-8")
    return summary
