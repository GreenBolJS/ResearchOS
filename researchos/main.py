import argparse
import sys
import textwrap
from pathlib import Path

import requests

from researchos.ingestion.arxiv_client import SORT_OPTIONS, search_arxiv
from researchos.ingestion.pdf_downloader import download_pdf
from researchos.models import Paper
from researchos.processing.pdf_text import extract_text_to_file
from researchos.storage.json_store import default_save_path, load_papers, save_papers

ABSTRACT_PREVIEW_CHARS = 300
MAX_AUTHORS_SHOWN = 3
TITLE_PREVIEW_CHARS = 60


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
        title = textwrap.shorten(paper.title, width=TITLE_PREVIEW_CHARS, placeholder="...")
        print(f"[{index}/{len(papers)}] {title}")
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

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

    if args.download or args.extract:
        failures = fetch_papers(papers, extract=args.extract)
        if failures:
            print(f"{failures} paper(s) failed.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
