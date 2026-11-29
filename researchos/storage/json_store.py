import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from researchos.config import SEARCHES_DIR
from researchos.models import Paper


def default_save_path(query: str, directory: Path = SEARCHES_DIR) -> Path:
    """Build a filename like graph-neural-networks-20261129-181500.json."""
    slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:50] or "search"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return directory / f"{slug}-{stamp}.json"


def save_papers(papers: list[Paper], path: Path) -> None:
    """Write papers to a JSON file, creating parent folders if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [asdict(paper) for paper in papers]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_papers(path: Path) -> list[Paper]:
    """Read papers back from a JSON file written by save_papers."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Paper(**item) for item in data]
