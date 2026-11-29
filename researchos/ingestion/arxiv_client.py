import xml.etree.ElementTree as ET

import requests

from researchos.models import Paper

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"

# Friendly names -> arXiv's sortBy values
SORT_OPTIONS = {
    "relevance": "relevance",
    "newest": "submittedDate",
}

STOPWORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to", "with"}


def build_query(query: str, match: str = "phrase") -> str:
    """Build an arXiv search_query string.

    phrase:    the exact phrase must appear in the title or abstract.
    all_words: every word (ignoring stopwords) must appear in the title or
               abstract, in any order.
    """
    cleaned = query.replace('"', "")
    if match == "phrase":
        return f'ti:"{cleaned}" OR abs:"{cleaned}"'
    if match == "all_words":
        words = [w for w in cleaned.split() if w.lower() not in STOPWORDS]
        words = words or cleaned.split()
        return " AND ".join(f'(ti:"{w}" OR abs:"{w}")' for w in words)
    raise ValueError(f"Unknown match mode '{match}'. Choose 'phrase' or 'all_words'.")


def _clean(text: str) -> str:
    """Collapse all runs of whitespace (including newlines) into single spaces."""
    return " ".join(text.split())


def parse_arxiv_response(xml_text: str) -> list[Paper]:
    """Convert an arXiv Atom XML response into a list of Paper objects."""
    root = ET.fromstring(xml_text)
    papers = []
    for entry in root.findall(f"{ATOM}entry"):
        title = _clean(entry.findtext(f"{ATOM}title", default=""))
        abstract = _clean(entry.findtext(f"{ATOM}summary", default=""))
        url = _clean(entry.findtext(f"{ATOM}id", default=""))
        authors = [
            _clean(author.findtext(f"{ATOM}name", default=""))
            for author in entry.findall(f"{ATOM}author")
        ]
        papers.append(Paper(title=title, authors=authors, abstract=abstract, url=url))
    return papers


def search_arxiv(
    query: str,
    max_results: int = 5,
    sort: str = "relevance",
    match: str = "phrase",
) -> list[Paper]:
    """Search arXiv titles and abstracts (see build_query for match modes)."""
    if sort not in SORT_OPTIONS:
        raise ValueError(f"Unknown sort '{sort}'. Choose from: {', '.join(SORT_OPTIONS)}")

    params = {
        "search_query": build_query(query, match),
        "start": 0,
        "max_results": max_results,
        "sortBy": SORT_OPTIONS[sort],
        "sortOrder": "descending",
    }
    response = requests.get(ARXIV_API_URL, params=params, timeout=10)
    response.raise_for_status()
    return parse_arxiv_response(response.text)

