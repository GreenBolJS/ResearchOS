import re
import time
import xml.etree.ElementTree as ET

import requests

from researchos.models import Paper

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
RETRY_ATTEMPTS = 4
RETRY_DELAY_SECONDS = 5.0
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
HYPHEN_ALIASES = {
    "oversmoothing": "over-smoothing",
    "oversquashing": "over-squashing",
}

# Friendly names -> arXiv's sortBy values
SORT_OPTIONS = {
    "relevance": "relevance",
    "newest": "submittedDate",
}

STOPWORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to", "with"}


def _normalize_aliases(text: str) -> str:
    """Turn 'oversmoothing' into 'over-smoothing' so both spellings can match."""
    for plain, hyphenated in HYPHEN_ALIASES.items():
        text = re.sub(rf"\b{plain}\b", hyphenated, text, flags=re.IGNORECASE)
    return text


def _word_clause(word: str) -> str:
    """Search a word with and without hyphens: over-smoothing / oversmoothing."""
    variants = [word]
    if "-" in word:
        variants.append(word.replace("-", ""))
    parts = [f'ti:"{variant}" OR abs:"{variant}"' for variant in variants]
    return "(" + " OR ".join(parts) + ")"


def build_query(query: str, match: str = "phrase") -> str:
    """Build an arXiv search_query string.

    phrase:    the exact phrase must appear in the title or abstract.
    all_words: every word (ignoring stopwords) must appear in the title or
               abstract, in any order. Hyphenated words also try the
               unhyphenated spelling, and common compounds are normalized.
    """
    cleaned = query.replace('"', "")
    if match == "phrase":
        return f'ti:"{cleaned}" OR abs:"{cleaned}"'
    if match == "all_words":
        cleaned = _normalize_aliases(cleaned)
        words = [w for w in cleaned.split() if w.lower() not in STOPWORDS]
        words = words or cleaned.split()
        return " AND ".join(_word_clause(word) for word in words)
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


def _retry_wait(response: requests.Response | None, attempt: int) -> float:
    """Use Retry-After when arXiv sends it, otherwise double the wait each time."""
    if response is not None:
        retry_after = response.headers.get("Retry-After", "")
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            pass
    return RETRY_DELAY_SECONDS * (2**attempt)


def _fetch(params: dict) -> requests.Response:
    """GET the arXiv API, retrying timeouts, connection errors, and rate limits.

    Waits 5, 10, then 20 seconds between attempts (or the server's Retry-After
    value). A long evaluation can otherwise fail with HTTP 429 after a series
    of steady searches.
    """
    for attempt in range(RETRY_ATTEMPTS):
        response = None
        try:
            response = requests.get(ARXIV_API_URL, params=params, timeout=10)
            response.raise_for_status()
            return response
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if status not in RETRY_STATUS_CODES or attempt == RETRY_ATTEMPTS - 1:
                raise
            response = error.response
        except (requests.Timeout, requests.ConnectionError):
            if attempt == RETRY_ATTEMPTS - 1:
                raise
        time.sleep(_retry_wait(response, attempt))
    raise RuntimeError("unreachable")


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
    response = _fetch(params)
    return parse_arxiv_response(response.text)

