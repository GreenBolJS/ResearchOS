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
    strip_citations,
    summarize_verdicts,
)
from researchos.ingestion.arxiv_client import STOPWORDS, search_arxiv
from researchos.ingestion.pdf_downloader import download_pdf
from researchos.llm.groq_client import LLMError, complete
from researchos.models import Paper
from researchos.processing.hybrid import Embedder, hybrid_passages
from researchos.processing.passages import keyword_score, keywords
from researchos.processing.pdf_text import extract_text
from researchos.storage.run_store import ResearchRun, save_run

MAX_QUERIES = 5
MAX_PLAIN_QUERY_WORDS = 10
MAX_FIELD_QUERY_WORDS = 25
CONVERSATIONAL_WORDS = frozenset(
    {"hello", "hi", "hey", "sure", "certainly", "please"}
)
CONVERSATIONAL_PREFIXES = (
    "of course",
    "here are",
    "here is",
    "i can",
    "i am",
    "i'm",
    "if you",
    "let me know",
    "how can i help",
    "as an ai",
    "it seems",
)
RECOVERY_FETCH = 10
TITLE_MATCH_THRESHOLD = 0.75
QUERY_STOPWORDS = STOPWORDS | {
    "are",
    "be",
    "been",
    "can",
    "could",
    "did",
    "do",
    "does",
    "how",
    "is",
    "main",
    "should",
    "use",
    "used",
    "using",
    "was",
    "were",
    "what",
    "why",
    "would",
}
FULL_TEXT_PAPERS = 5
PASSAGES_PER_PAPER = 3
PASSAGE_CHARS = 1000
PASSAGE_OVERLAP = 150
MAX_HISTORY_TURNS = 2

QUERY_SYSTEM_PROMPT = (
    "You turn a research question into arXiv search phrases. Reply with 3 to 5 "
    "phrases, one per line, with no numbering or explanation. "
    "Each plain phrase is searched in title/abstract with AND: every word must "
    "appear in the paper, so use words that relevant papers actually use. "
    "Keep each plain phrase to 3-6 words and include the core topic in every "
    "phrase. "
    "Use this mix: (1) one broad topic phrase; (2) one phrase naming the "
    "specific task, mechanism, or setting rather than just the topic (for "
    "example 'protein structure prediction' rather than 'biology model'); "
    "(3) if the question is about a well-known paper or "
    "method and you know its exact title or first author, target it with an "
    "arXiv field query. Use the complete title when you know it, because a "
    "partial title can be too common: a short quoted phrase matches many newer "
    "papers, while the full title plus a distinctive task word finds the "
    "original. For example ti:\"the complete paper title\" or au:\"first "
    "author\". "
    "If the question asks for several papers, methods, or architectures (for "
    "example 'main protein folding methods' or 'main compiler optimization "
    "approaches'), use one ti: query for each well-known paper you can name, "
    "up to three "
    "title queries, plus at least one broad plain phrase. Do not spend two "
    "queries on the same paper. "
    "If you are not sure of the exact title or author, use another specific "
    "plain phrase; never invent titles or authors. "
    "Avoid question words such as 'importance', 'matter', or 'why', and "
    "generic filler such as 'search' when a technical term exists. Use the "
    "spelling authors use, including an established hyphenated compound."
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
    unchecked_claims: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class AnswerTurn:
    """One question, its answer, and the citation check for that answer."""

    question: str
    answer: str = ""
    final_answer: str = ""
    cited: list[Paper] = field(default_factory=list)
    checker_reply: str = ""
    judgements: dict[int, Judgement] = field(default_factory=dict)
    results: dict[int, Result] = field(default_factory=dict)
    unchecked_claims: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class ResearchSession:
    """Papers kept loaded for an initial question and its follow-ups."""

    question: str
    queries: list[str] = field(default_factory=list)
    papers: list[Paper] = field(default_factory=list)
    excerpts: dict[str, str] = field(default_factory=dict)
    history: list[tuple[str, str]] = field(default_factory=list)
    passage_scores: list[dict] = field(default_factory=list)


def _content_words(text: str) -> list[str]:
    """Return lower-case content words, dropping field prefixes and stopwords."""
    text = re.sub(r"\b(?:au|ti|abs):", " ", text).replace('"', " ")
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9.+\-]*", text)
    return [word.lower() for word in words if word.lower() not in QUERY_STOPWORDS]


def _normal_form(word: str) -> str:
    """Fold case, hyphens, and a trailing plural 's' for query comparison."""
    word = word.lower().replace("-", "")
    if len(word) > 4 and word.endswith("s"):
        word = word[:-1]
    return word


def _word_set(text: str) -> set[str]:
    return {_normal_form(word) for word in _content_words(text)}


def _has_field(query: str) -> bool:
    return re.search(r"\b(?:au|ti|abs):", query) is not None


def _is_title_query(query: str) -> bool:
    return re.search(r"\bti:", query) is not None


def _query_key(query: str) -> str:
    """Key used to drop near-duplicate phrases that differ only by plurals."""
    fields = tuple(sorted(re.findall(r"\b(au|ti|abs):", query.lower())))
    return "|".join(fields) + ":" + " ".join(
        _normal_form(word) for word in _content_words(query)
    )


def relax_query(query: str) -> str:
    """Turn a failed field/title query into plain content words.

    The relaxed form is searched with OR semantics, so one misremembered word
    does not force a zero-result query.
    """
    return " ".join(_content_words(query)[:8])


def _title_coverage(query: str, paper: Paper) -> float:
    """Fraction of the query's words that appear in the paper's title."""
    wanted = _word_set(query)
    if not wanted:
        return 0.0
    return len(wanted & _word_set(paper.title)) / len(wanted)


def _title_rank(query: str, paper: Paper) -> tuple[float, float]:
    """Rank title results: an exact title first, then word coverage."""
    wanted = _word_set(query)
    title = _word_set(paper.title)
    exact = 1.0 if wanted and wanted == title else 0.0
    return exact, _title_coverage(query, paper)


def _overlap_score(query: str, paper: Paper) -> float:
    """Rank relaxed results by title/abstract coverage of the original query."""
    wanted = _word_set(query)
    if not wanted:
        return 0.0
    title_hits = len(wanted & _word_set(paper.title))
    abstract_hits = len(wanted & _word_set(paper.abstract))
    phrase = query.replace('"', "").strip().lower()
    exact = 1.0 if phrase and phrase in f"{paper.title} {paper.abstract}".lower() else 0.0
    return 2.0 * title_hits + abstract_hits + exact


def _needs_recovery(query: str, papers: list[Paper]) -> bool:
    """True when a query produced nothing or only a weak title match."""
    if not papers:
        return True
    if _is_title_query(query):
        return max(_title_coverage(query, paper) for paper in papers) < (
            TITLE_MATCH_THRESHOLD
        )
    return False


def _search_one_query(search, query: str, per_query: int) -> list[Paper]:
    """Search one phrase, retrying a failed/weak title query with OR semantics.

    A title query is only trusted when a result title contains most of its
    words. Otherwise (a misremembered title, or a plural that arXiv does not
    fold) the query is relaxed to its content words and the best relaxed
    results by title/abstract coverage replace the weak ones.

    Title queries fetch a deeper result page and are re-sorted by title
    coverage before truncation. arXiv relevance sometimes ranks a newer paper
    whose title merely contains the phrase above the exact paper; fetching only
    `per_query` results then loses the exact match entirely.
    """
    is_title = _is_title_query(query)
    fetch = max(per_query, RECOVERY_FETCH) if is_title else per_query
    papers = search(query, fetch, "all_words")
    if not _needs_recovery(query, papers):
        if is_title:
            return sorted(
                papers, key=lambda paper: _title_rank(query, paper), reverse=True
            )[:per_query]
        return papers
    relaxed = relax_query(query)
    if not relaxed:
        return papers
    print(f"  weak or empty match; retrying relaxed: {relaxed}", file=sys.stderr)
    try:
        extra = search(relaxed, max(per_query * 2, RECOVERY_FETCH), "any_words")
    except (requests.Timeout, requests.ConnectionError) as error:
        print(
            f"Warning: relaxed search failed ({error}); keeping the first results",
            file=sys.stderr,
        )
        return papers
    if not extra:
        return papers
    return sorted(extra, key=lambda paper: _overlap_score(query, paper), reverse=True)[
        :per_query
    ]


def _looks_conversational(phrase: str) -> bool:
    """True when the planner echoed chat instead of emitting search phrases."""
    lower = phrase.strip().lower()
    if not lower:
        return True
    if _has_field(lower):
        # A complete title may legitimately contain '?' or start with a
        # question word, for example ti:"How Powerful are Graph Neural Networks?".
        return False
    if "?" in lower or "!" in lower:
        return True
    first = re.match(r"[a-z']+", lower)
    if first and first.group(0) in CONVERSATIONAL_WORDS:
        return True
    return lower.startswith(CONVERSATIONAL_PREFIXES)


def _usable_phrase(phrase: str) -> bool:
    """Reject chat replies, sentence fragments, and overlong plain phrases."""
    if not phrase or not _query_key(phrase) or _looks_conversational(phrase):
        return False
    words = phrase.split()
    if _has_field(phrase):
        return len(words) <= MAX_FIELD_QUERY_WORDS
    return len(words) <= MAX_PLAIN_QUERY_WORDS


def generate_queries(question: str, api_key: str, model: str) -> list[str]:
    """Ask the LLM for short search phrases; fall back to the question itself."""
    reply = complete(QUERY_SYSTEM_PROMPT, question, api_key, model)
    queries: list[str] = []
    seen: set[str] = set()
    for line in reply.splitlines():
        # Remove list markers like "- ", "* ", "1. " or "2) ", then stray quotes.
        phrase = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", line).strip()
        if len(phrase) >= 2 and phrase[0] == phrase[-1] == '"':
            phrase = phrase[1:-1].strip()
        # LLMs sometimes emit non-breaking or en/em dashes; arXiv does not
        # normalize them, so "over‑smoothing" becomes one unmatchable token.
        phrase = phrase.translate(
            {ord(char): "-" for char in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"}
        )
        phrase = " ".join(phrase.strip(" ,;").split())
        if not _usable_phrase(phrase):
            continue
        key = _query_key(phrase)
        if key not in seen:
            seen.add(key)
            queries.append(phrase)
    return queries[:MAX_QUERIES] or [question]


def gather_papers(
    queries: list[str], results_per_query: int, delay: float
) -> list[Paper]:
    """Search arXiv for each query and return unique papers.

    Papers returned by an explicit title query whose title actually matches the
    query are placed first, because those are high-precision hits; everything
    else keeps discovery order. Without this, early broad queries fill the
    ranking budget before a later exact-title query runs. If a broad query
    already found the paper and a later title query re-finds it, the paper is
    moved out of discovery order and promoted rather than skipped as a duplicate.

    Consecutive requests (including recovery requests) are paced by `delay` so
    query relaxation does not double the request rate.
    """
    papers: list[Paper] = []
    title_hits: list[Paper] = []
    seen_urls: set[str] = set()
    last_request = [0.0]
    last_transient: requests.RequestException | None = None

    def paced_search(query: str, max_results: int, match: str) -> list[Paper]:
        if last_request[0] and delay > 0:
            wait = delay - (time.monotonic() - last_request[0])
            if wait > 0:
                time.sleep(wait)
        try:
            return search_arxiv(query, max_results=max_results, match=match)
        finally:
            last_request[0] = time.monotonic()

    for query in queries:
        print(f"Searching arXiv for: {query}", file=sys.stderr)
        try:
            found = _search_one_query(paced_search, query, results_per_query)
        except (requests.Timeout, requests.ConnectionError) as error:
            # One slow or dropped request should not discard the papers other
            # queries already found. Surface the error only if nothing worked.
            last_transient = error
            print(
                f"Warning: search failed for {query!r} ({error}); continuing",
                file=sys.stderr,
            )
            continue
        is_title_query = _is_title_query(query)
        for paper in found:
            is_strong_title = (
                is_title_query
                and _title_coverage(query, paper) >= TITLE_MATCH_THRESHOLD
            )
            if paper.url in seen_urls:
                # A broad query may have found this exact paper first and left
                # it deep in discovery order. Promote it instead of skipping it
                # as a duplicate when a later title query confirms the match.
                if is_strong_title and not any(
                    hit.url == paper.url for hit in title_hits
                ):
                    papers = [p for p in papers if p.url != paper.url]
                    title_hits.append(paper)
                continue
            seen_urls.add(paper.url)
            if is_strong_title:
                title_hits.append(paper)
            else:
                papers.append(paper)
    if not papers and not title_hits and last_transient is not None:
        raise last_transient
    return title_hits + papers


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


def load_excerpts(
    papers: list[Paper], question: str, embedder: Embedder | None = None
) -> tuple[dict[str, str], list[dict]]:
    """Read the most relevant papers' full text; return excerpts and score rows.

    The best `FULL_TEXT_PAPERS` papers by title/abstract overlap are downloaded,
    then every section-tagged chunk of all of them is ranked together with BM25
    and dense embeddings, so a method or experiments chunk can outrank a chunk
    from a paper that merely mentions the topic. Papers whose PDF can't be
    fetched or read are skipped with a warning.
    """
    words = keywords(question)
    ranked = sorted(
        papers,
        key=lambda p: keyword_score(f"{p.title} {p.abstract}", words),
        reverse=True,
    )
    texts: dict[str, str] = {}
    for paper in ranked[:FULL_TEXT_PAPERS]:
        print(f"Reading full text: {paper.title[:70]}", file=sys.stderr)
        try:
            texts[paper.url] = extract_text(download_pdf(paper))
        except (requests.RequestException, ValueError, OSError) as error:
            print(f"Warning: full text unavailable ({error})", file=sys.stderr)
            continue
    chosen, scored = hybrid_passages(
        texts,
        question,
        PASSAGES_PER_PAPER,
        PASSAGE_CHARS,
        PASSAGE_OVERLAP,
        embedder,
    )
    excerpts = {
        url: " [...] ".join(chunk.text for chunk in chunks)
        for url, chunks in chosen.items()
    }
    print(
        f"Selected {sum(len(chunks) for chunks in chosen.values())} passages "
        f"from {len(texts)} papers with hybrid BM25 + dense ranking",
        file=sys.stderr,
    )
    return excerpts, [row.to_dict() for row in scored]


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
    unchecked = [
        (number, claim)
        for number, claim in enumerate(claims, start=1)
        if number not in results
    ]
    if unchecked:
        numbers = ", ".join(str(number) for number, _ in unchecked)
        print(
            f"Warning: checker judged {len(claims) - len(unchecked)} of "
            f"{len(claims)} claims; unchecked: {numbers}",
            file=sys.stderr,
        )
    return CheckReport(results, reply, judgements, unchecked)


def start_session(
    question: str,
    api_key: str,
    model: str,
    results_per_query: int = 4,
    delay: float = 3.0,
    full_text: bool = False,
    embedder: Embedder | None = None,
) -> ResearchSession:
    """Plan and search once; keep the papers and excerpts for follow-ups."""
    queries = generate_queries(question, api_key, model)
    papers = gather_papers(queries, results_per_query, delay)
    excerpts: dict[str, str] = {}
    scores: list[dict] = []
    if full_text:
        excerpts, scores = load_excerpts(papers, question, embedder)
    return ResearchSession(
        question, queries, papers, excerpts, passage_scores=scores
    )


def _history_text(history: list[tuple[str, str]]) -> str:
    """Format recent turns for the answer prompt, without old citation numbers."""
    recent = history[-MAX_HISTORY_TURNS:]
    if not recent:
        return ""
    lines = ["Earlier in this session:"]
    for question, answer in recent:
        lines.append(f"Q: {question}")
        lines.append(f"A: {answer}")
    return "\n".join(lines) + "\n\n"


def answer_from_sources(
    question: str,
    papers: list[Paper],
    excerpts: dict[str, str],
    api_key: str,
    model: str,
    show_evidence: bool = False,
    history: list[tuple[str, str]] | None = None,
) -> AnswerTurn:
    """Answer from the given sources, then renumber and check the citations."""
    turn = AnswerTurn(question)
    if not papers:
        turn.final_answer = NO_PAPERS_MESSAGE
        return turn

    user_message = (
        f"{_history_text(history or [])}Question: {question}\n\n"
        f"Sources:\n{format_sources(papers, excerpts)}"
    )
    answer = plain_text(complete(ANSWER_SYSTEM_PROMPT, user_message, api_key, model))
    turn.answer = answer
    answer, cited = renumber_citations(answer, papers)
    turn.cited = cited
    print(f"Using {len(papers)} sources; {len(cited)} cited.", file=sys.stderr)
    if not cited:
        turn.final_answer = answer
        return turn

    try:
        report = check_claims(answer, cited, api_key, model, excerpts)
    except LLMError as error:
        print(f"Warning: citation check skipped ({error})", file=sys.stderr)
        turn.final_answer = answer
        return turn

    turn.checker_reply = report.reply
    turn.judgements = report.judgements
    turn.results = report.results
    turn.unchecked_claims = report.unchecked_claims
    print(
        summarize_verdicts(len(extract_claims(answer)), report.results),
        file=sys.stderr,
    )
    turn.final_answer = annotate_claims(answer, report.results, show_evidence)
    return turn


def answer_question(
    session: ResearchSession,
    question: str,
    api_key: str,
    model: str,
    show_evidence: bool = False,
) -> AnswerTurn:
    """Answer a first or follow-up question from the session's loaded papers."""
    turn = answer_from_sources(
        question,
        session.papers,
        session.excerpts,
        api_key,
        model,
        show_evidence=show_evidence,
        history=session.history,
    )
    if turn.answer:
        session.history.append((question, strip_citations(turn.answer)))
    return turn


def research_session(
    question: str,
    api_key: str,
    model: str,
    results_per_query: int = 4,
    delay: float = 3.0,
    show_evidence: bool = False,
    full_text: bool = False,
    log_path: Path | None = None,
) -> tuple[AnswerTurn, ResearchSession]:
    """Run the full pipeline and return both the answer and the loaded session."""
    run = ResearchRun(question=question, model=model)
    session = ResearchSession(question)
    try:
        session = start_session(
            question, api_key, model, results_per_query, delay, full_text
        )
        run.queries = session.queries
        run.papers = session.papers
        run.excerpts = session.excerpts
        run.passage_scores = session.passage_scores

        turn = answer_question(session, question, api_key, model, show_evidence)
        run.answer = turn.answer
        run.final_answer = turn.final_answer
        run.cited = turn.cited
        run.checker_reply = turn.checker_reply
        run.judgements = turn.judgements
        run.results = turn.results
        run.unchecked_claims = turn.unchecked_claims
        return turn, session
    finally:
        if log_path is not None:
            try:
                save_run(run, log_path)
            except (OSError, TypeError, ValueError) as error:
                print(f"Warning: could not write run log ({error})", file=sys.stderr)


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
    turn, _ = research_session(
        question,
        api_key,
        model,
        results_per_query=results_per_query,
        delay=delay,
        show_evidence=show_evidence,
        full_text=full_text,
        log_path=log_path,
    )
    return turn.final_answer, turn.cited
