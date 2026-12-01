import argparse
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import requests

from researchos.agents.research_agent import gather_papers, generate_queries, research
from researchos.config import GROQ_API_KEY, GROQ_MODEL
from researchos.llm.groq_client import LLMError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUESTIONS = PROJECT_ROOT / "eval" / "questions.json"


class Recall(NamedTuple):
    found: int
    total: int
    fraction: float


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    question: str
    expected: tuple[str, ...]
    notes: str = ""
    queries: tuple[str, ...] = ()


@dataclass
class EvalResult:
    question: EvalQuestion
    queries: list[str] = field(default_factory=list)
    retrieved: int = 0
    found: int = 0
    missing: list[str] = field(default_factory=list)
    covered: int = 0
    uncited: list[str] = field(default_factory=list)
    claims: int = 0
    supported: int = 0
    partial: int = 0
    unverified: int = 0
    unsupported: int = 0
    unchecked: int = 0
    error: str = ""

    @property
    def recall(self) -> float:
        if not self.question.expected:
            return 0.0
        return self.found / len(self.question.expected)

    @property
    def coverage(self) -> float:
        if not self.question.expected:
            return 0.0
        return self.covered / len(self.question.expected)

    @property
    def support_rate(self) -> float:
        if not self.claims:
            return 0.0
        return self.supported / self.claims


def paper_key(url: str) -> str:
    """Return the bare arXiv id: .../abs/2202.12508v1 -> 2202.12508."""
    raw = url.rsplit("/abs/", 1)[-1].strip("/")
    return re.sub(r"v\d+$", "", raw)


def load_questions(path: Path) -> list[EvalQuestion]:
    """Read the golden set and validate its required fields."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("questions file must contain a JSON list")
    questions = []
    for item in data:
        questions.append(
            EvalQuestion(
                id=str(item["id"]),
                question=str(item["question"]),
                expected=tuple(str(key) for key in item["expected"]),
                notes=str(item.get("notes", "")),
                queries=tuple(str(query) for query in item.get("queries", [])),
            )
        )
    return questions


def requires_llm(
    questions: list[EvalQuestion], answers: bool, generated_queries: bool
) -> bool:
    """True when the selected evaluation mode can call the LLM."""
    if answers or generated_queries:
        return True
    return any(not question.queries for question in questions)


def measure_recall(
    expected: tuple[str, ...], urls: list[str]
) -> tuple[Recall, list[str]]:
    """Compare expected arXiv ids with the URLs the agent retrieved."""
    retrieved = {paper_key(url) for url in urls}
    missing = [key for key in expected if key not in retrieved]
    found = len(expected) - len(missing)
    fraction = found / len(expected) if expected else 0.0
    return Recall(found, len(expected), fraction), missing


def count_verdicts(results: dict) -> dict[str, int]:
    """Count SUPPORTED/PARTIAL/UNVERIFIED/UNSUPPORTED entries in a run log."""
    counts = {"SUPPORTED": 0, "PARTIAL": 0, "UNVERIFIED": 0, "UNSUPPORTED": 0}
    for result in results.values():
        verdict = result.get("verdict", "")
        if verdict in counts:
            counts[verdict] += 1
    return counts


def evaluate_question(
    item: EvalQuestion,
    api_key: str,
    model: str,
    per_query: int,
    delay: float,
    answers: bool,
    full_text: bool,
    log_dir: Path,
    generated_queries: bool = False,
) -> EvalResult:
    """Evaluate one question, either retrieval-only or the full answer pipeline."""
    result = EvalResult(question=item)
    try:
        if answers:
            log_path = log_dir / f"{item.id}.json"
            research(
                item.question,
                api_key,
                model,
                results_per_query=per_query,
                delay=delay,
                full_text=full_text,
                log_path=log_path,
            )
            data = json.loads(log_path.read_text(encoding="utf-8"))
            result.queries = data.get("queries", [])
            urls = [paper["url"] for paper in data.get("papers", [])]
            cited_urls = [paper["url"] for paper in data.get("cited", [])]
            coverage, uncited = measure_recall(item.expected, cited_urls)
            result.covered = coverage.found
            result.uncited = uncited
            results = data.get("results", {})
            unchecked_claims = data.get("unchecked_claims", [])
            verdicts = count_verdicts(results)
            result.claims = len(results) + len(unchecked_claims)
            result.supported = verdicts["SUPPORTED"]
            result.partial = verdicts["PARTIAL"]
            result.unverified = verdicts["UNVERIFIED"]
            result.unsupported = verdicts["UNSUPPORTED"]
            result.unchecked = len(unchecked_claims)
        else:
            if item.queries and not generated_queries:
                result.queries = list(item.queries)
            else:
                result.queries = generate_queries(item.question, api_key, model)
            papers = gather_papers(result.queries, per_query, delay)
            urls = [paper.url for paper in papers]
    except (LLMError, requests.RequestException, OSError, ValueError, KeyError) as error:
        result.error = str(error)
        return result

    recall, missing = measure_recall(item.expected, urls)
    result.retrieved = len(urls)
    result.found = recall.found
    result.missing = missing
    return result


def print_result(index: int, total: int, result: EvalResult, show_claims: bool) -> None:
    print(f"[{index}/{total}] {result.question.id}")
    print(f"  question: {result.question.question}")
    if result.queries:
        print(f"  queries: {' | '.join(result.queries)}")
    if result.error:
        print(f"  ERROR: {result.error}")
        return
    print(f"  retrieved: {result.retrieved} papers")
    print(
        f"  expected: {len(result.question.expected)}, found: {result.found}, "
        f"recall: {result.recall:.2f}"
    )
    if result.missing:
        print(f"  missing: {', '.join(result.missing)}")
    if show_claims:
        print(
            f"  answer coverage: {result.covered}/{len(result.question.expected)} "
            f"({result.coverage:.2f})"
        )
        if result.uncited:
            print(f"  not cited: {', '.join(result.uncited)}")
        print(
            f"  claims: {result.claims} ({result.supported} supported, "
            f"{result.partial} partial, {result.unverified} unverified, "
            f"{result.unsupported} unsupported, {result.unchecked} unchecked)"
        )
        print(f"  support rate: {result.support_rate:.2f}")


def print_summary(results: list[EvalResult], answers: bool) -> None:
    completed = [result for result in results if not result.error]
    failures = len(results) - len(completed)
    hits = sum(1 for result in completed if result.found > 0)
    mean_recall = (
        sum(result.recall for result in completed) / len(completed) if completed else 0.0
    )
    print("\nSummary")
    print(f"  questions: {len(results)} ({failures} failed)")
    print(f"  retrieval hits: {hits}/{len(completed)}")
    print(f"  mean recall: {mean_recall:.2f}")
    if answers:
        covered = sum(result.covered for result in completed)
        expected = sum(len(result.question.expected) for result in completed)
        coverage_rate = covered / expected if expected else 0.0
        coverage_hits = sum(1 for result in completed if result.covered > 0)
        claims = sum(result.claims for result in completed)
        supported = sum(result.supported for result in completed)
        rate = supported / claims if claims else 0.0
        print(f"  answer coverage: {covered}/{expected} ({coverage_rate:.2f})")
        print(f"  coverage hits: {coverage_hits}/{len(completed)}")
        print(f"  claims: {claims}, supported: {supported} ({rate:.2f})")
        print(
            f"  verdicts: {supported} supported, "
            f"{sum(result.partial for result in completed)} partial, "
            f"{sum(result.unverified for result in completed)} unverified, "
            f"{sum(result.unsupported for result in completed)} unsupported, "
            f"{sum(result.unchecked for result in completed)} unchecked"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="researchos.evaluate",
        description="Measure retrieval and citation quality on a golden question set.",
    )
    parser.add_argument(
        "--file",
        default=str(DEFAULT_QUESTIONS),
        help="JSON question file (default: eval/questions.json)",
    )
    parser.add_argument(
        "--per-query",
        type=int,
        default=4,
        help="papers to retrieve per search phrase (default: 4)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=5.0,
        help="seconds between arXiv searches (default: 5)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="evaluate only the first N questions (default: all)",
    )
    parser.add_argument(
        "--answers",
        action="store_true",
        help="run the full answer and citation check (slow)",
    )
    parser.add_argument(
        "--generated-queries",
        action="store_true",
        help="use the LLM's queries even when the question file has fixed ones",
    )
    parser.add_argument(
        "--full-text",
        action="store_true",
        help="with --answers: also read full-text excerpts",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        questions = load_questions(Path(args.file))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Error: could not load questions ({error})", file=sys.stderr)
        return 1
    if args.limit > 0:
        questions = questions[: args.limit]
    if not questions:
        print("No questions to evaluate.", file=sys.stderr)
        return 1
    if requires_llm(questions, args.answers, args.generated_queries) and not (
        GROQ_API_KEY and GROQ_MODEL
    ):
        print(
            "Error: set GROQ_API_KEY and GROQ_MODEL in your .env file to evaluate "
            "with --answers, --generated-queries, or questions without fixed queries",
            file=sys.stderr,
        )
        return 1

    results = []
    with tempfile.TemporaryDirectory() as temp_dir:
        log_dir = Path(temp_dir)
        for index, item in enumerate(questions, start=1):
            result = evaluate_question(
                item,
                GROQ_API_KEY,
                GROQ_MODEL,
                per_query=args.per_query,
                delay=args.delay,
                answers=args.answers,
                full_text=args.full_text,
                log_dir=log_dir,
                generated_queries=args.generated_queries,
            )
            results.append(result)
            print_result(index, len(questions), result, show_claims=args.answers)
    print_summary(results, answers=args.answers)
    return 0 if all(not result.error for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
