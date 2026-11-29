import re
import time

from researchos.ingestion.arxiv_client import search_arxiv
from researchos.llm.groq_client import complete
from researchos.models import Paper

MAX_QUERIES = 3

QUERY_SYSTEM_PROMPT = (
    "You turn a research question into arXiv search phrases. Reply with 2 or 3 "
    "short phrases (1-4 words each), one per line, with no numbering, quotes, "
    "or explanation. Use common technical terms likely to appear in paper titles "
    "or abstracts."
)

ANSWER_SYSTEM_PROMPT = (
    "You are a research assistant. Answer the question in 150-250 words using "
    "ONLY the numbered sources provided. Cite sources inline like [1] or [2][3]. "
    "If the sources do not cover part of the question, say so plainly. "
    "Do not invent facts or citations."
)

NO_PAPERS_MESSAGE = "No relevant papers were found for this question."


def generate_queries(question: str, api_key: str, model: str) -> list[str]:
    """Ask the LLM for short search phrases; fall back to the question itself."""
    reply = complete(QUERY_SYSTEM_PROMPT, question, api_key, model)
    queries: list[str] = []
    for line in reply.splitlines():
        # Remove list markers like "- ", "* ", "1. " or "2) ", then stray quotes.
        phrase = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", line).strip().strip('"')
        if phrase and phrase not in queries:
            queries.append(phrase)
    return queries[:MAX_QUERIES] or [question]


def gather_papers(
    queries: list[str], results_per_query: int, delay: float
) -> list[Paper]:
    """Search arXiv for each query and return unique papers, in order found."""
    papers: list[Paper] = []
    seen_urls: set[str] = set()
    for index, query in enumerate(queries):
        if index > 0:
            time.sleep(delay)  # be polite to arXiv
        for paper in search_arxiv(query, max_results=results_per_query):
            if paper.url not in seen_urls:
                seen_urls.add(paper.url)
                papers.append(paper)
    return papers


def format_sources(papers: list[Paper]) -> str:
    blocks = []
    for number, paper in enumerate(papers, start=1):
        authors = ", ".join(paper.authors[:3])
        blocks.append(
            f"[{number}] {paper.title} ({authors})\nAbstract: {paper.abstract}"
        )
    return "\n\n".join(blocks)


def research(
    question: str,
    api_key: str,
    model: str,
    results_per_query: int = 4,
    delay: float = 3.0,
) -> tuple[str, list[Paper]]:
    """Plan searches, gather papers, and return (cited answer, papers used)."""
    queries = generate_queries(question, api_key, model)
    papers = gather_papers(queries, results_per_query, delay)
    if not papers:
        return NO_PAPERS_MESSAGE, []

    user_message = f"Question: {question}\n\nSources:\n{format_sources(papers)}"
    answer = complete(ANSWER_SYSTEM_PROMPT, user_message, api_key, model)
    return answer, papers
