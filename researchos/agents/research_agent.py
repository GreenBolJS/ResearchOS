import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

from researchos.agents.citations import (
    Judgement,
    Result,
    annotate_claims,
    apply_evidence,
    extract_claims,
    parse_judgements,
    renumber_citations,
    summarize_verdicts,
)
from researchos.ingestion.arxiv_client import search_arxiv
from researchos.ingestion.pdf_downloader import download_pdf
from researchos.llm.groq_client import LLMError, complete
from researchos.models import Paper
from researchos.processing.passages import best_passages, keyword_score, keywords
from researchos.processing.pdf_text import extract_text
from researchos.storage.run_store import ResearchRun, save_run

MAX_QUERIES = 3
FULL_TEXT_PAPERS = 2
PASSAGES_PER_PAPER = 3
PASSAGE_CHARS = 800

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
    "You are a research assistant. Answer the question in 120-220 words using "
    "ONLY the numbered sources provided. Rules: "
    "(1) Format: one short opening sentence with no citation, then 3 to 6 "
    "numbered items ('1.', '2.', ...). Each item is ONE line: it names one "
    "approach and ends with at most TWO citations, like [1] or [2][3]. "
    "(2) Cite a source for an item only if that source itself describes or "
    "tests that approach. A source that merely mentions it as related work "
    "does not count. Never stretch a source to fit the question. "
    "(3) If no source directly addresses part of the question, add one final "
    "line: 'The retrieved sources do not directly address X.' naming X. "
    "(4) When a source's result is limited to a specific setting (an "
    "application domain such as recommendation systems or text "
    "classification, one dataset, or a purely theoretical model), say so in "
    "the item itself, for example 'in recommendation models'. Never present "
    "a setting-specific result as a general one. "
    "(5) Do not write a concluding summary, and do not claim to know what the "
    "'main' or 'best' methods are. "
    "(6) Output plain text only: no markdown, no asterisks, no bold, no "
    "headings. "
    "(7) Never invent facts or citations. "
    "(8) A source may also list 'Full-text excerpts' after its abstract. "
    "You may use them; the same rules apply."
)

CHECK_SYSTEM_PROMPT = (
    "You are a strict citation checker. You receive numbered claims, each "
    "ending with citations like [1], and the numbered sources. For each claim "
    "give two things. "
    "VERDICT: SUPPORTED if the cited sources' text directly states the claim; "
    "PARTIAL if related but part of the claim goes beyond the sources; "
    "UNSUPPORTED if not stated. "
    "QUOTES: for EACH source the claim cites, one exact phrase of 6 to 25 "
    "words copied character for character from that source that supports the "
    "claim, written as [n] \"phrase\", with entries separated by ' ; '. "
    "Leave out the entry for a cited source that does not support the claim. "
    "Write NONE if no source supports it. "
    "A quote may come from a source's abstract or its full-text excerpts. "
    "Reply with exactly one line per claim in the form "
    "'claim number|VERDICT|QUOTES'. No other text."
)

NO_PAPERS_MESSAGE = "No relevant papers were found for this question."


@dataclass
class CheckReport:
    """The checker's raw reply plus the code-verified results."""

    results: dict[int, Result]
    reply: str = ""
    judgements: dict[int, Judgement] = field(default_factory=dict)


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


def format_sources(papers: list[Paper], excerpts: dict[str, str] | None = None) -> str:
    excerpts = excerpts or {}
    blocks = []
    for number, paper in enumerate(papers, start=1):
        authors = ", ".join(paper.authors[:3])
        block = f"[{number}] {paper.title} ({authors})\nAbstract: {paper.abstract}"
        if paper.url in excerpts:
            block += f"\nFull-text excerpts: {excerpts[paper.url]}"
        blocks.append(block)
    return "\n\n".join(blocks)


def plain_text(text: str) -> str:
    """Remove markdown bold/italic markers that a terminal would show literally."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"\*(\S(?:[^*]*\S)?)\*", r"\1", text)


def load_excerpts(papers: list[Paper], question: str) -> dict[str, str]:
    """Read the full text of the most relevant papers; return url -> excerpts.

    Papers whose PDF can't be fetched or read are skipped with a warning.
    """
    words = keywords(question)
    ranked = sorted(
        papers,
        key=lambda p: keyword_score(f"{p.title} {p.abstract}", words),
        reverse=True,
    )
    excerpts: dict[str, str] = {}
    for paper in ranked[:FULL_TEXT_PAPERS]:
        print(f"Reading full text: {paper.title[:70]}", file=sys.stderr)
        try:
            text = extract_text(download_pdf(paper))
        except (requests.RequestException, ValueError, OSError) as error:
            print(f"Warning: full text unavailable ({error})", file=sys.stderr)
            continue
        passages = best_passages(text, question, PASSAGES_PER_PAPER, PASSAGE_CHARS)
        if passages:
            excerpts[paper.url] = " [...] ".join(passages)
    return excerpts


def check_claims(
    answer: str,
    sources: list[Paper],
    api_key: str,
    model: str,
    excerpts: dict[str, str] | None = None,
) -> CheckReport:
    """Ask the LLM to verify each cited line, then verify its quotes in code."""
    claims = extract_claims(answer)
    if not claims:
        return CheckReport({})
    numbered = "\n".join(f"Claim {n}: {text}" for n, text in enumerate(claims, start=1))
    user_message = f"{numbered}\n\nSources:\n{format_sources(sources, excerpts)}"
    reply = complete(CHECK_SYSTEM_PROMPT, user_message, api_key, model)
    judgements = parse_judgements(reply)
    if not judgements:
        print(
            "Warning: could not parse the checker's reply. Start of reply:\n"
            + reply[:400],
            file=sys.stderr,
        )
    results = apply_evidence(claims, sources, judgements, extra_text=excerpts)
    return CheckReport(results, reply, judgements)


def research(
    question: str,
    api_key: str,
    model: str,
    results_per_query: int = 4,
    delay: float = 3.0,
    show_evidence: bool = False,
    full_text: bool = False,
    log_path: Path | None = None,
) -> tuple[str, list[Paper]]:
    """Plan, search, answer, then check. Returns (answer, papers actually cited)."""
    run = ResearchRun(question=question)
    try:
        queries = generate_queries(question, api_key, model)
        run.queries = queries
        papers = gather_papers(queries, results_per_query, delay)
        run.papers = papers
        if not papers:
            run.final_answer = NO_PAPERS_MESSAGE
            return NO_PAPERS_MESSAGE, []

        excerpts = load_excerpts(papers, question) if full_text else {}
        run.excerpts = excerpts
        user_message = (
            f"Question: {question}\n\nSources:\n{format_sources(papers, excerpts)}"
        )
        answer = plain_text(complete(ANSWER_SYSTEM_PROMPT, user_message, api_key, model))
        run.answer = answer
        answer, cited = renumber_citations(answer, papers)
        run.cited = cited
        print(f"Retrieved {len(papers)} papers; {len(cited)} cited.", file=sys.stderr)
        if not cited:
            run.final_answer = answer
            return answer, []

        try:
            report = check_claims(answer, cited, api_key, model, excerpts)
        except LLMError as error:
            print(f"Warning: citation check skipped ({error})", file=sys.stderr)
            run.final_answer = answer
            return answer, cited

        run.checker_reply = report.reply
        run.judgements = report.judgements
        run.results = report.results
        print(
            summarize_verdicts(len(extract_claims(answer)), report.results),
            file=sys.stderr,
        )
        final = annotate_claims(answer, report.results, show_evidence)
        run.final_answer = final
        return final, cited
    finally:
        if log_path is not None:
            try:
                save_run(run, log_path)
            except (OSError, TypeError, ValueError) as error:
                print(f"Warning: could not write run log ({error})", file=sys.stderr)
