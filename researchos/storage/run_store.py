import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from researchos import __version__
from researchos.agents.citations import Judgement, Result
from researchos.config import RUNS_DIR
from researchos.models import Paper


@dataclass
class ResearchRun:
    """Everything one --ask run did, ready to save as JSON."""

    question: str
    model: str = ""
    package_version: str = __version__
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    queries: list[str] = field(default_factory=list)
    papers: list[Paper] = field(default_factory=list)
    excerpts: dict[str, str] = field(default_factory=dict)
    passage_scores: list[dict] = field(default_factory=list)
    answer: str = ""
    final_answer: str = ""
    cited: list[Paper] = field(default_factory=list)
    checker_reply: str = ""
    judgements: dict[int, Judgement] = field(default_factory=dict)
    results: dict[int, Result] = field(default_factory=dict)
    unchecked_claims: list[tuple[int, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert nested Paper/Judgement/Result objects into JSON-ready values."""
        return {
            "question": self.question,
            "model": self.model,
            "package_version": self.package_version,
            "started_at": self.started_at,
            "queries": self.queries,
            "papers": [asdict(paper) for paper in self.papers],
            "excerpts": self.excerpts,
            "passage_scores": self.passage_scores,
            "answer": self.answer,
            "final_answer": self.final_answer,
            "cited": [asdict(paper) for paper in self.cited],
            "checker_reply": self.checker_reply,
            "judgements": {
                str(number): {
                    "verdict": judgement.verdict,
                    "quotes": {str(n): quote for n, quote in judgement.quotes.items()},
                }
                for number, judgement in self.judgements.items()
            },
            "results": {
                str(number): {
                    "verdict": result.verdict,
                    "reason": result.reason,
                    "evidence": [[n, quote] for n, quote in result.evidence],
                    "rejected": [[n, quote] for n, quote in result.rejected],
                }
                for number, result in self.results.items()
            },
            "unchecked_claims": [
                {"number": number, "claim": claim}
                for number, claim in self.unchecked_claims
            ],
        }


def default_run_path(question: str, directory: Path = RUNS_DIR) -> Path:
    """Build a filename like 20261130-143000-what-approaches-reduce.json."""
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:50] or "run"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return directory / f"{stamp}-{slug}.json"


def save_run(run: ResearchRun, path: Path) -> None:
    """Write one run record to JSON, creating parent folders if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
