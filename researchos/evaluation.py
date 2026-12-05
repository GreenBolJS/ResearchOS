import argparse
import json
import math
import re
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import requests

from researchos import __version__
from researchos.agents.research_agent import gather_papers, generate_queries, research
from researchos.config import GROQ_API_KEY, GROQ_MODEL
from researchos.llm.groq_client import LLMError, complete

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUESTIONS = PROJECT_ROOT / "eval" / "questions.json"

RELEVANCE_SYSTEM_PROMPT = """You grade a literature search for a research question.
A paper is RELEVANT only if it directly helps answer the question: it studies the
same problem, proposes or evaluates a method the question asks about, or provides
evidence about it. A survey is relevant when it covers the question's topic. Do not
mark a paper relevant just because it shares generic words with the question.

Return exactly one line per paper, in order, with no commentary:
<number>|RELEVANT
or
<number>|NOT_RELEVANT"""

RELEVANCE_LINE = re.compile(
    r"^\s*(\d+)\s*\|\s*(RELEVANT|NOT_RELEVANT)\s*$", re.IGNORECASE
)


class Recall(NamedTuple):
    found: int
    total: int
    fraction: float


class Ranking(NamedTuple):
    """Pooled and budgeted retrieval metrics for one question."""

    found: int
    total: int
    recall: float
    found_at_k: int
    recall_at_k: float
    mrr_at_k: float
    ndcg_at_k: float
    first_rank: int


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
    in_budget: int = 0
    top_k: int = 10
    found: int = 0
    found_at_k: int = 0
    first_rank: int = 0
    mrr_at_k: float = 0.0
    ndcg_at_k: float = 0.0
    judged: int = 0
    relevant: int = 0
    relevant_at_k: int = 0
    precision: float = 0.0
    precision_at_k: float = 0.0
    judge_error: str = ""
    missing: list[str] = field(default_factory=list)
    papers: list[dict] = field(default_factory=list)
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
    def recall_at_k(self) -> float:
        if not self.question.expected:
            return 0.0
        return self.found_at_k / len(self.question.expected)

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
    questions: list[EvalQuestion],
    answers: bool,
    generated_queries: bool = False,
    fixed_queries: bool = False,
    judge: bool = False,
) -> bool:
    """True when the selected evaluation mode can call the LLM.

    Generated queries are the default because that is the path `--ask` uses.
    Fixed queries are an explicit offline diagnostic mode.
    """
    if answers or generated_queries or judge:
        return True
    if fixed_queries:
        return any(not question.queries for question in questions)
    return True


def measure_recall(
    expected: tuple[str, ...], urls: list[str]
) -> tuple[Recall, list[str]]:
    """Compare expected arXiv ids with the URLs the agent retrieved."""
    retrieved = {paper_key(url) for url in urls}
    missing = [key for key in expected if key not in retrieved]
    found = len(expected) - len(missing)
    fraction = found / len(expected) if expected else 0.0
    return Recall(found, len(expected), fraction), missing


def measure_ranking(
    expected: tuple[str, ...], urls: list[str], top_k: int
) -> tuple[Ranking, list[str]]:
    """Measure pooled recall plus recall/MRR/nDCG inside a retrieval budget.

    Relevance is binary: an expected arXiv id is relevant, everything else is
    unjudged (not assumed irrelevant). That is why precision is not reported —
    the golden set does not label every relevant paper in arXiv.
    """
    recall, missing = measure_recall(expected, urls)
    keys = [paper_key(url) for url in urls]
    budget = keys[:top_k] if top_k > 0 else keys
    expected_set = set(expected)
    budget_set = set(budget)
    found_at_k = sum(1 for key in expected if key in budget_set)
    first_rank = next(
        (rank for rank, key in enumerate(budget, start=1) if key in expected_set),
        0,
    )
    mrr = 1.0 / first_rank if first_rank else 0.0
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, key in enumerate(budget, start=1)
        if key in expected_set
    )
    ideal_hits = min(len(expected), len(budget))
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / idcg if idcg else 0.0
    ranking = Ranking(
        found=recall.found,
        total=recall.total,
        recall=recall.fraction,
        found_at_k=found_at_k,
        recall_at_k=found_at_k / recall.total if recall.total else 0.0,
        mrr_at_k=mrr,
        ndcg_at_k=ndcg,
        first_rank=first_rank,
    )
    return ranking, missing


def count_verdicts(results: dict) -> dict[str, int]:
    """Count SUPPORTED/PARTIAL/UNVERIFIED/UNSUPPORTED entries in a run log."""
    counts = {"SUPPORTED": 0, "PARTIAL": 0, "UNVERIFIED": 0, "UNSUPPORTED": 0}
    for result in results.values():
        verdict = result.get("verdict", "")
        if verdict in counts:
            counts[verdict] += 1
    return counts


def parse_relevance(reply: str, count: int) -> dict[int, bool]:
    """Parse '<n>|RELEVANT' lines into {n: True/False}, ignoring bad indices."""
    verdicts: dict[int, bool] = {}
    for line in reply.splitlines():
        match = RELEVANCE_LINE.match(line)
        if not match:
            continue
        index = int(match.group(1))
        if 1 <= index <= count:
            verdicts[index] = match.group(2).upper() == "RELEVANT"
    return verdicts


def judge_relevance(
    question: str, papers: list[dict], api_key: str, model: str
) -> dict[int, bool]:
    """Ask the LLM which retrieved papers directly help answer the question.

    Returns a 1-based index -> relevance map. Indices the judge skipped are
    absent; callers report the judged count rather than assume every paper was
    graded.
    """
    lines = [f"Question: {question}", "", "Papers:"]
    for index, paper in enumerate(papers, start=1):
        title = " ".join(str(paper.get("title", "")).split())[:300]
        abstract = " ".join(str(paper.get("abstract", "")).split())[:700]
        lines.append(f"{index}. {title}")
        if abstract:
            lines.append(f"Abstract: {abstract}")
    reply = complete(RELEVANCE_SYSTEM_PROMPT, "\n".join(lines), api_key, model)
    verdicts = parse_relevance(reply, len(papers))
    if not verdicts:
        raise LLMError("relevance judge returned no parsable verdicts")
    return verdicts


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
    fixed_queries: bool = False,
    top_k: int = 10,
    judge: bool = False,
) -> EvalResult:
    """Evaluate one question, either retrieval-only or the full answer pipeline."""
    result = EvalResult(question=item, top_k=top_k)
    judge_papers: list[dict] = []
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
            judge_papers = data.get("papers", [])
            result.papers = [
                {"title": paper.get("title", ""), "url": paper.get("url", "")}
                for paper in judge_papers
            ]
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
            use_fixed = fixed_queries and not generated_queries and item.queries
            if use_fixed:
                result.queries = list(item.queries)
            else:
                result.queries = generate_queries(item.question, api_key, model)
            papers = gather_papers(result.queries, per_query, delay)
            urls = [paper.url for paper in papers]
            result.papers = [
                {"title": paper.title, "url": paper.url} for paper in papers
            ]
            judge_papers = [
                {
                    "title": paper.title,
                    "abstract": paper.abstract,
                    "url": paper.url,
                }
                for paper in papers
            ]
    except (LLMError, requests.RequestException, OSError, ValueError, KeyError) as error:
        result.error = str(error)
        return result

    ranking, missing = measure_ranking(item.expected, urls, top_k)
    result.retrieved = len(urls)
    result.in_budget = min(len(urls), top_k) if top_k > 0 else len(urls)
    result.found = ranking.found
    result.found_at_k = ranking.found_at_k
    result.first_rank = ranking.first_rank
    result.mrr_at_k = ranking.mrr_at_k
    result.ndcg_at_k = ranking.ndcg_at_k
    result.missing = missing
    if judge and judge_papers:
        try:
            verdicts = judge_relevance(item.question, judge_papers, api_key, model)
        except LLMError as error:
            result.judge_error = str(error)
        else:
            result.judged = len(verdicts)
            result.relevant = sum(1 for value in verdicts.values() if value)
            budget = top_k if top_k > 0 else len(judge_papers)
            in_budget = min(budget, len(judge_papers))
            result.relevant_at_k = sum(
                1 for index in range(1, in_budget + 1) if verdicts.get(index)
            )
            result.precision = (
                result.relevant / result.judged if result.judged else 0.0
            )
            result.precision_at_k = (
                result.relevant_at_k / in_budget if in_budget else 0.0
            )
            for index, paper in enumerate(result.papers, start=1):
                paper["relevant"] = verdicts.get(index)
    return result


def print_result(
    index: int,
    total: int,
    result: EvalResult,
    show_claims: bool,
    show_papers: bool = False,
) -> None:
    print(f"[{index}/{total}] {result.question.id}")
    print(f"  question: {result.question.question}")
    if result.queries:
        print(f"  queries: {' | '.join(result.queries)}")
    if result.error:
        print(f"  ERROR: {result.error}")
        return
    budget = result.top_k if result.top_k > 0 else result.retrieved
    print(
        f"  retrieved: {result.retrieved} papers "
        f"({result.in_budget} in top {budget})"
    )
    if show_papers:
        for paper in result.papers:
            print(f"    - {paper.get('title', '')} ({paper.get('url', '')})")
    print(
        f"  expected: {len(result.question.expected)}, found: {result.found}, "
        f"recall: {result.recall:.2f}"
    )
    print(
        f"  recall@{budget}: {result.recall_at_k:.2f}, "
        f"mrr@{budget}: {result.mrr_at_k:.2f}, "
        f"ndcg@{budget}: {result.ndcg_at_k:.2f}"
    )
    if result.first_rank:
        print(f"  first expected paper at rank {result.first_rank}")
    if result.missing:
        print(f"  missing: {', '.join(result.missing)}")
    if result.judged:
        print(
            f"  judged relevant: {result.relevant}/{result.judged} "
            f"(precision {result.precision:.2f})"
        )
        print(
            f"  judged relevant@{budget}: {result.relevant_at_k}/"
            f"{min(budget, result.retrieved)} "
            f"(precision@{budget} {result.precision_at_k:.2f})"
        )
    if result.judge_error:
        print(f"  judge error: {result.judge_error}")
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


def summary_data(
    results: list[EvalResult], answers: bool, top_k: int = 10
) -> dict:
    """Compute the console summary once, for both printing and JSON records."""
    completed = [result for result in results if not result.error]
    count = len(completed)
    budget = top_k if top_k > 0 else max(
        (result.retrieved for result in completed), default=0
    )
    data = {
        "questions": len(results),
        "failed": len(results) - count,
        "completed": count,
        "retrieval_hits": sum(1 for result in completed if result.found > 0),
        "mean_recall": (
            sum(result.recall for result in completed) / count if count else 0.0
        ),
        "top_k": budget,
        "retrieval_hits_at_k": sum(
            1 for result in completed if result.found_at_k > 0
        ),
        "mean_recall_at_k": (
            sum(result.recall_at_k for result in completed) / count if count else 0.0
        ),
        "mrr_at_k": (
            sum(result.mrr_at_k for result in completed) / count if count else 0.0
        ),
        "ndcg_at_k": (
            sum(result.ndcg_at_k for result in completed) / count if count else 0.0
        ),
    }
    if answers:
        covered = sum(result.covered for result in completed)
        expected = sum(len(result.question.expected) for result in completed)
        claims = sum(result.claims for result in completed)
        supported = sum(result.supported for result in completed)
        data.update(
            {
                "answer_covered": covered,
                "answer_expected": expected,
                "answer_coverage": covered / expected if expected else 0.0,
                "coverage_hits": sum(
                    1 for result in completed if result.covered > 0
                ),
                "claims": claims,
                "supported": supported,
                "support_rate": supported / claims if claims else 0.0,
                "partial": sum(result.partial for result in completed),
                "unverified": sum(result.unverified for result in completed),
                "unsupported": sum(result.unsupported for result in completed),
                "unchecked": sum(result.unchecked for result in completed),
            }
        )
    judged = [result for result in completed if result.judged]
    if judged:
        data.update(
            {
                "judged_questions": len(judged),
                "mean_precision": sum(
                    result.precision for result in judged
                )
                / len(judged),
                "mean_precision_at_k": sum(
                    result.precision_at_k for result in judged
                )
                / len(judged),
                "judge_errors": sum(
                    1 for result in completed if result.judge_error
                ),
            }
        )
    return data


def print_summary(
    results: list[EvalResult], answers: bool, top_k: int = 10
) -> None:
    data = summary_data(results, answers, top_k)
    budget = data["top_k"]
    completed = data["completed"]
    print("\nSummary")
    print(f"  questions: {data['questions']} ({data['failed']} failed)")
    print(f"  retrieval hits: {data['retrieval_hits']}/{completed}")
    print(f"  mean recall: {data['mean_recall']:.2f}")
    print(f"  retrieval hits@{budget}: {data['retrieval_hits_at_k']}/{completed}")
    print(f"  mean recall@{budget}: {data['mean_recall_at_k']:.2f}")
    print(f"  mrr@{budget}: {data['mrr_at_k']:.2f}")
    print(f"  ndcg@{budget}: {data['ndcg_at_k']:.2f}")
    if answers:
        print(
            f"  answer coverage: {data['answer_covered']}/{data['answer_expected']} "
            f"({data['answer_coverage']:.2f})"
        )
        print(f"  coverage hits: {data['coverage_hits']}/{completed}")
        print(
            f"  claims: {data['claims']}, supported: {data['supported']} "
            f"({data['support_rate']:.2f})"
        )
        print(
            f"  verdicts: {data['supported']} supported, "
            f"{data['partial']} partial, {data['unverified']} unverified, "
            f"{data['unsupported']} unsupported, {data['unchecked']} unchecked"
        )
    if data.get("judged_questions"):
        print(f"  relevance-judged questions: {data['judged_questions']}")
        print(f"  mean precision: {data['mean_precision']:.2f}")
        print(
            f"  mean precision@{budget}: {data['mean_precision_at_k']:.2f}"
        )
        if data.get("judge_errors"):
            print(f"  judge errors: {data['judge_errors']}")


def result_data(result: EvalResult, include_answers: bool = False) -> dict:
    """Serialize one result for a JSON run record."""
    data = {
        "id": result.question.id,
        "question": result.question.question,
        "queries": list(result.queries),
        "expected": list(result.question.expected),
        "retrieved": result.retrieved,
        "in_budget": result.in_budget,
        "top_k": result.top_k,
        "found": result.found,
        "found_at_k": result.found_at_k,
        "recall": result.recall,
        "recall_at_k": result.recall_at_k,
        "first_rank": result.first_rank,
        "mrr_at_k": result.mrr_at_k,
        "ndcg_at_k": result.ndcg_at_k,
        "missing": list(result.missing),
        "papers": list(result.papers),
        "judged": result.judged,
        "relevant": result.relevant,
        "relevant_at_k": result.relevant_at_k,
        "precision": result.precision,
        "precision_at_k": result.precision_at_k,
        "judge_error": result.judge_error,
        "error": result.error,
    }
    if include_answers:
        data.update(
            {
                "covered": result.covered,
                "coverage": result.coverage,
                "uncited": list(result.uncited),
                "claims": result.claims,
                "supported": result.supported,
                "partial": result.partial,
                "unverified": result.unverified,
                "unsupported": result.unsupported,
                "unchecked": result.unchecked,
                "support_rate": result.support_rate,
            }
        )
    return data


def write_report(
    path: Path,
    results: list[EvalResult],
    args: argparse.Namespace,
    questions_file: str,
) -> None:
    """Write a machine-readable record of a completed evaluation run."""
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "package_version": __version__,
        "model": GROQ_MODEL,
        "questions_file": str(Path(questions_file).resolve()),
        "options": {
            "per_query": args.per_query,
            "delay": args.delay,
            "limit": args.limit,
            "top_k": args.top_k,
            "answers": args.answers,
            "full_text": args.full_text,
            "fixed_queries": args.fixed_queries,
            "judge": args.judge,
        },
        "summary": summary_data(results, args.answers, args.top_k),
        "results": [
            result_data(result, include_answers=args.answers)
            for result in results
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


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
        "--top-k",
        type=int,
        default=10,
        help="retrieval budget for recall@k/MRR/nDCG (default: 10, 0 = all)",
    )
    parser.add_argument(
        "--answers",
        action="store_true",
        help="run the full answer and citation check (slow)",
    )
    parser.add_argument(
        "--fixed-queries",
        action="store_true",
        help="use queries stored in the question file (offline diagnostic only; "
        "not a score for the generated-query system)",
    )
    parser.add_argument(
        "--generated-queries",
        action="store_true",
        help="deprecated: generated queries are now the default",
    )
    parser.add_argument(
        "--full-text",
        action="store_true",
        help="with --answers: also read full-text excerpts",
    )
    parser.add_argument(
        "--show-papers",
        action="store_true",
        help="print every retrieved paper title and URL (diagnosis)",
    )
    parser.add_argument(
        "--judge",
        action="store_true",
        help="ask the LLM to grade each retrieved paper's relevance "
        "(precision, not just golden recall)",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        help="write a JSON run record with metadata, summary, and per-question results",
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
    if args.fixed_queries and args.generated_queries:
        print(
            "Error: --fixed-queries and --generated-queries are mutually exclusive",
            file=sys.stderr,
        )
        return 2
    if args.fixed_queries and any(not question.queries for question in questions):
        print(
            "Error: --fixed-queries requires a query list for every selected question",
            file=sys.stderr,
        )
        return 1
    if requires_llm(
        questions,
        args.answers,
        args.generated_queries,
        args.fixed_queries,
        args.judge,
    ) and not (GROQ_API_KEY and GROQ_MODEL):
        print(
            "Error: set GROQ_API_KEY and GROQ_MODEL in your .env file to evaluate "
            "with --answers or generated queries (the default), or pass "
            "--fixed-queries to run only stored diagnostic queries",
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
                fixed_queries=args.fixed_queries,
                top_k=args.top_k,
                judge=args.judge,
            )
            results.append(result)
            print_result(
                index,
                len(questions),
                result,
                show_claims=args.answers,
                show_papers=args.show_papers,
            )
    print_summary(results, answers=args.answers, top_k=args.top_k)
    if args.output:
        try:
            write_report(Path(args.output), results, args, args.file)
        except OSError as error:
            print(f"Error: could not write run record ({error})", file=sys.stderr)
            return 1
        print(f"Wrote run record to {args.output}", file=sys.stderr)
    return 0 if all(not result.error for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
