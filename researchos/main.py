import argparse
import sys
import textwrap
from pathlib import Path

import requests

from researchos.config import GROQ_API_KEY, GROQ_MODEL
from researchos.ingestion.arxiv_client import SORT_OPTIONS, search_arxiv
from researchos.ingestion.pdf_downloader import download_pdf
from researchos.llm.groq_client import LLMError
from researchos.models import Paper
from researchos.processing.pdf_text import extract_text_to_file
from researchos.processing.summarizer import summarize_paper
from researchos.storage.json_store import default_save_path, load_papers, save_papers
from researchos.storage.run_store import ResearchRun, default_run_path, save_run
from researchos.agents.research_agent import (
    AnswerTurn,
    ResearchSession,
    answer_question,
    research,
    research_session,
)

ABSTRACT_PREVIEW_CHARS = 300
MAX_AUTHORS_SHOWN = 3
TITLE_PREVIEW_CHARS = 60


def short_title(paper: Paper) -> str:
    return textwrap.shorten(paper.title, width=TITLE_PREVIEW_CHARS, placeholder="...")


def format_paper(index: int, paper: Paper) -> str:
    """Build a human-readable text block for one paper."""
    authors = ", ".join(paper.authors[:MAX_AUTHORS_SHOWN])
    if len(paper.authors) > MAX_AUTHORS_SHOWN:
        authors += " et al."
    abstract = textwrap.shorten(
        paper.abstract, width=ABSTRACT_PREVIEW_CHARS, placeholder="..."
    )
    return (
        f"{index}. {paper.title}\n"
        f"   Authors:  {authors}\n"
        f"   URL:      {paper.url}\n"
        f"   Abstract: {abstract}\n"
    )


def fetch_papers(papers: list[Paper], extract: bool) -> int:
    """Download each paper's PDF (and optionally extract text). Return failure count."""
    failures = 0
    for index, paper in enumerate(papers, start=1):
        print(f"[{index}/{len(papers)}] {short_title(paper)}")
        try:
            pdf_path = download_pdf(paper)
            print(f"    PDF:  {pdf_path}")
            if extract:
                text_path = extract_text_to_file(pdf_path)
                print(f"    Text: {text_path}")
        except (requests.RequestException, ValueError, OSError) as error:
            print(f"    Error: {error}", file=sys.stderr)
            failures += 1
    return failures


def summarize_papers(papers: list[Paper]) -> int:
    """Print an AI summary for each paper. Return failure count."""
    failures = 0
    for index, paper in enumerate(papers, start=1):
        print(f"[{index}/{len(papers)}] Summary: {short_title(paper)}")
        try:
            summary = summarize_paper(paper, GROQ_API_KEY, GROQ_MODEL)
            print(textwrap.indent(summary, "    "))
            print()
        except (LLMError, OSError) as error:
            print(f"    Error: {error}", file=sys.stderr)
            failures += 1
    return failures


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="researchos",
        description="Search arXiv for academic papers.",
    )
    parser.add_argument(
        "query",
        nargs="?",
        help="search phrase, e.g. 'graph neural networks'",
    )
    parser.add_argument(
        "--max-results",
        type=int,
        default=5,
        help="maximum number of papers to show (default: 5)",
    )
    parser.add_argument(
        "--sort",
        choices=list(SORT_OPTIONS),
        default="relevance",
        help="result order (default: relevance)",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="save the results as JSON in data/searches/",
    )
    parser.add_argument(
        "--load",
        metavar="FILE",
        help="show papers from a saved JSON file instead of searching",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="download each paper's PDF into data/pdfs/",
    )
    parser.add_argument(
        "--extract",
        action="store_true",
        help="extract each paper's text into data/text/ (downloads PDFs if needed)",
    )
    parser.add_argument(
        "--summarize",
        action="store_true",
        help="summarize each paper with Groq (needs GROQ_API_KEY and GROQ_MODEL in .env)",
    )
    parser.add_argument(
        "--ask",
        metavar="QUESTION",
        help="answer a research question using arXiv papers (needs Groq settings)",
    )

    parser.add_argument(
        "--show-evidence",
        action="store_true",
        help="with --ask: print the verified supporting quote under each cited line",
    )
    parser.add_argument(
        "--full-text",
        action="store_true",
        help="with --ask: also read relevant passages from the top papers' full text",
    )
    parser.add_argument(
        "--log",
        action="store_true",
        help="with --ask: save the run details to data/runs/",
    )
    parser.add_argument(
        "--follow-up",
        action="store_true",
        help="with --ask: keep sources loaded and answer follow-up questions",
    )
    return parser


def print_sources(papers: list[Paper]) -> None:
    """Print the numbered sources for one answer."""
    if not papers:
        return
    print("\nSources:")
    for number, paper in enumerate(papers, start=1):
        print(f"[{number}] {paper.title}\n    {paper.url}")


def save_turn_log(session: ResearchSession, turn: AnswerTurn, path: Path) -> None:
    """Save one follow-up turn as a normal run log."""
    run = ResearchRun(
        question=turn.question,
        model=GROQ_MODEL,
        queries=session.queries,
        papers=session.papers,
        excerpts=session.excerpts,
        answer=turn.answer,
        final_answer=turn.final_answer,
        cited=turn.cited,
        checker_reply=turn.checker_reply,
        judgements=turn.judgements,
        results=turn.results,
        unchecked_claims=turn.unchecked_claims,
    )
    save_run(run, path)


def follow_up_loop(
    session: ResearchSession, show_evidence: bool = False, log: bool = False
) -> int:
    """Read follow-up questions until the user enters an empty line or quits."""
    print(
        "\nFollow-up mode: sources stay loaded. Press Enter on an empty line to exit.",
        file=sys.stderr,
    )
    while True:
        try:
            question = input("Follow-up: ").strip()
        except (EOFError, KeyboardInterrupt):
            print(file=sys.stderr)
            break
        if not question or question.lower() in {"exit", "quit"}:
            break

        try:
            turn = answer_question(
                session,
                question,
                GROQ_API_KEY,
                GROQ_MODEL,
                show_evidence=show_evidence,
            )
        except LLMError as error:
            print(f"Error: {error}", file=sys.stderr)
            continue
        except KeyboardInterrupt:
            print(file=sys.stderr)
            break

        print()
        print(turn.final_answer)
        print_sources(turn.cited)
        if log:
            path = default_run_path(question)
            try:
                save_turn_log(session, turn, path)
                print(f"Run log: {path}", file=sys.stderr)
            except (OSError, TypeError, ValueError) as error:
                print(f"Warning: could not write run log ({error})", file=sys.stderr)
    return 0


def ask_command(
    question: str,
    show_evidence: bool = False,
    full_text: bool = False,
    log: bool = False,
    follow_up: bool = False,
) -> int:
    """Answer a research question with a cited synthesis of arXiv papers."""
    if not (GROQ_API_KEY and GROQ_MODEL):
        print(
            "Error: set GROQ_API_KEY and GROQ_MODEL in your .env file to use --ask",
            file=sys.stderr,
        )
        return 1

    if follow_up:
        research_kwargs = {}
        if log:
            log_path = default_run_path(question)
            print(f"Run log: {log_path}", file=sys.stderr)
            research_kwargs["log_path"] = log_path
        try:
            turn, session = research_session(
                question,
                GROQ_API_KEY,
                GROQ_MODEL,
                show_evidence=show_evidence,
                full_text=full_text,
                **research_kwargs,
            )
        except (LLMError, requests.RequestException) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1

        print(turn.final_answer)
        print_sources(turn.cited)
        if not session.papers:
            return 0
        return follow_up_loop(session, show_evidence, log)

    research_kwargs = {}
    if log:
        log_path = default_run_path(question)
        print(f"Run log: {log_path}", file=sys.stderr)
        research_kwargs["log_path"] = log_path
    try:
        answer, papers = research(
            question, GROQ_API_KEY, GROQ_MODEL,
            show_evidence=show_evidence, full_text=full_text, **research_kwargs,
        )
    except (LLMError, requests.RequestException) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(answer)
    print_sources(papers)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.follow_up and not args.ask:
        parser.error("--follow-up requires --ask")
    if args.ask:
        return ask_command(
            args.ask, args.show_evidence, args.full_text, args.log, args.follow_up
        )

    if args.summarize and not (GROQ_API_KEY and GROQ_MODEL):
        print(
            "Error: set GROQ_API_KEY and GROQ_MODEL in your .env file to use --summarize",
            file=sys.stderr,
        )
        return 1

    if args.load:
        try:
            papers = load_papers(Path(args.load))
        except (OSError, ValueError, TypeError) as error:
            print(f"Error: could not load '{args.load}' ({error})", file=sys.stderr)
            return 1
    elif args.query:
        try:
            papers = search_arxiv(
                args.query, max_results=args.max_results, sort=args.sort
            )
        except requests.RequestException as error:
            print(f"Error: could not reach arXiv ({error})", file=sys.stderr)
            return 1
    else:
        parser.error("provide a search query or --load FILE")

    if not papers:
        print("No papers found.")
        return 0

    for index, paper in enumerate(papers, start=1):
        print(format_paper(index, paper))

    if args.save and not args.load:
        path = default_save_path(args.query)
        save_papers(papers, path)
        print(f"Saved {len(papers)} papers to {path}")

    failures = 0
    if args.download or args.extract:
        failures += fetch_papers(papers, extract=args.extract)
    if args.summarize:
        failures += summarize_papers(papers)

    if failures:
        print(f"{failures} step(s) failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
