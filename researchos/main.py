import argparse
import sys
import textwrap

import requests

from researchos.ingestion.arxiv_client import search_arxiv
from researchos.models import Paper

ABSTRACT_PREVIEW_CHARS = 300
MAX_AUTHORS_SHOWN = 3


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="researchos",
        description="Search arXiv for academic papers.",
    )
    parser.add_argument("query", help="search query, e.g. 'graph neural networks'")
    parser.add_argument(
        "--max-results",
        type=int,
        default=5,
        help="maximum number of papers to show (default: 5)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        papers = search_arxiv(args.query, max_results=args.max_results)
    except requests.RequestException as error:
        print(f"Error: could not reach arXiv ({error})", file=sys.stderr)
        return 1

    if not papers:
        print("No papers found.")
        return 0

    for index, paper in enumerate(papers, start=1):
        print(format_paper(index, paper))
    return 0


if __name__ == "__main__":
    sys.exit(main())
