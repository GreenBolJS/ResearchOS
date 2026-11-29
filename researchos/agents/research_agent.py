import sys
import re
import time

from researchos.ingestion.arxiv_client import search_arxiv
from researchos.llm.groq_client import complete
from researchos.models import Paper

MAX_QUERIES = 3

QUERY_SYSTEM_PROMPT = (
    "You turn a research question into arXiv search phrases. Reply with 3 "
    "phrases, one per line, with no numbering, quotes, or explanation. "
    "The search requires every word of a phrase to appear in a paper's title "
    "or abstract, so: keep each phrase to 2-4 words; include the core topic "
    "in EVERY phrase (for example 'oversmoothing graph neural', never just "
    "'residual connections'); make one phrase broad and the others more "
    "specific; and use spelling variants that authors use (for example "
    "'over-smoothing GNN')."
)

ANSWER_SYSTEM_PROMPT = (
    "You are a research assistant. Answer the question in 150-250 words using "
    "ONLY the numbered sources provided. Rules: "
    "(1) Put the citation like [1] or [2][3] at the end of the exact sentence "
    "it supports, and only for a claim that the source's text states "
    "directly. Never stretch a source to fit the question. "
    "(2) If no source directly addresses part of the question, write 'The "
    "retrieved sources do not directly address this.' for that part. "
    "(3) Mention a source's scope when it matters, such as a different "
    "application domain or a purely theoretical setting. "
    "(4) Output plain text only: no markdown, no asterisks, no bold, no "
    "headings. For lists, use lines starting with '1.', '2.'. "
    "(5) Never invent facts or citations."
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
        print(f"Searching arXiv for: {query}", file=sys.stderr)
        for paper in search_arxiv(
            query, max_results=results_per_query, match="all_words"
        ):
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


def plain_text(text: str) -> str:
    """Remove markdown bold/italic markers that a terminal would show literally."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"\*(\S(?:[^*]*\S)?)\*", r"\1", text)


def cited_numbers(answer: str) -> list[int]:
    """Return the sorted, unique source numbers cited like [1], [2][3] or [1, 2]."""
    numbers: set[int] = set()
    for group in re.findall(r"\[([\d,\s]+)\]", answer):
        numbers.update(int(part) for part in group.split(",") if part.strip().isdigit())
    return sorted(numbers)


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
    return plain_text(answer), papers
