import re
from typing import NamedTuple

from researchos.models import Paper

MIN_QUOTE_WORDS = 4
CITATION_GROUP = re.compile(r"\[([\d,\s]+)\]")
JUDGEMENT_LINE = re.compile(
    r"^\W*(?:claim\s*)?(\d+)\**\s*[|:]\s*\**(SUPPORTED|PARTIAL|UNSUPPORTED)\**\s*(?:\|\s*(.*?))?\s*$",
    re.IGNORECASE,
)
QUOTE_CHARS = "\"'\u201c\u201d\u2018\u2019"
_CHAR_FIXES = {
    **dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-"),
    0x2018: "'",
    0x2019: "'",
    0x201C: '"',
    0x201D: '"',
}
VERDICT_NOTES = {
    "PARTIAL": "check: only partly supported",
    "UNVERIFIED": "check: could not verify",
    "UNSUPPORTED": "check: not supported by the cited source",
}


class Judgement(NamedTuple):
    """What the checker said about one claim, before code verifies it."""

    verdict: str
    quotes: dict  # cited source number -> quote the checker gave for it


class Result(NamedTuple):
    """Final outcome for one claim, after code verified the quotes."""

    verdict: str
    reason: str
    evidence: tuple = ()  # ((source number, verified quote), ...)
    rejected: tuple = ()  # ((source number, quote that failed verification), ...)


def cited_numbers(text: str) -> list[int]:
    """Return the sorted, unique source numbers cited like [1], [2][3] or [1, 2]."""
    numbers: set[int] = set()
    for group in CITATION_GROUP.findall(text):
        numbers.update(int(part) for part in group.split(",") if part.strip().isdigit())
    return sorted(numbers)


def renumber_citations(answer: str, papers: list[Paper]) -> tuple[str, list[Paper]]:
    """Renumber citations 1, 2, 3... by first appearance.

    Returns the rewritten answer and only the papers actually cited, in the new
    order. Citations that point to a nonexistent source are removed.
    """
    mapping: dict[int, int] = {}
    cited: list[Paper] = []

    def replace_group(match: re.Match) -> str:
        new_numbers: list[int] = []
        for part in match.group(1).split(","):
            part = part.strip()
            if not part.isdigit():
                continue
            old = int(part)
            if not 1 <= old <= len(papers):
                continue
            if old not in mapping:
                mapping[old] = len(mapping) + 1
                cited.append(papers[old - 1])
            if mapping[old] not in new_numbers:
                new_numbers.append(mapping[old])
        if not new_numbers:
            return ""
        return "[" + ", ".join(str(n) for n in new_numbers) + "]"

    rewritten = CITATION_GROUP.sub(replace_group, answer)
    rewritten = re.sub(r"[ \t]+([.,;:])", r"\1", rewritten)  # "claim ." -> "claim."
    rewritten = re.sub(r"(?<=\S)[ \t]{2,}", " ", rewritten)  # collapse double spaces
    return rewritten, cited


def extract_claims(answer: str) -> list[str]:
    """Return the lines of the answer that contain at least one citation."""
    return [line for line in answer.splitlines() if cited_numbers(line)]


def strip_citations(text: str) -> str:
    """Remove citation markers like [1] or [2, 3], leaving readable prose."""
    cleaned = CITATION_GROUP.sub("", text)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", cleaned)
    return re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned)


def parse_quotes(text: str) -> dict[int, str]:
    """Parse '[1] "quote" ; [3] "quote"' into {1: 'quote', 3: 'quote'}."""
    parts = re.split(r"\[(\d+)\]", text)  # ['', '1', ' "quote" ; ', '3', ' "quote"']
    quotes: dict[int, str] = {}
    for index in range(1, len(parts) - 1, 2):
        quote = parts[index + 1].strip().strip(";").strip().strip(QUOTE_CHARS).strip()
        if quote and quote.upper() != "NONE":
            quotes[int(parts[index])] = quote
    return quotes


def parse_judgements(reply: str) -> dict[int, Judgement]:
    """Parse lines like '2|SUPPORTED|[1] "quote"' into Judgements."""
    judgements: dict[int, Judgement] = {}
    for line in reply.splitlines():
        match = JUDGEMENT_LINE.match(line)
        if match:
            judgements[int(match.group(1))] = Judgement(
                match.group(2).upper(), parse_quotes(match.group(3) or "")
            )
    return judgements


def normalize(text: str) -> str:
    """Lowercase, unify dashes and curly quotes, collapse whitespace."""
    return " ".join(text.translate(_CHAR_FIXES).lower().split())


def quote_in_text(quote: str, text: str) -> bool:
    """True if the quote (fragments joined by '...') appears in text.

    Quotes shorter than MIN_QUOTE_WORDS words are rejected as too weak to
    count as evidence.
    """
    fragments = [f.strip(" .,;:") for f in re.split(r"\.\.\.|\u2026", normalize(quote))]
    fragments = [f for f in fragments if f]
    if sum(len(f.split()) for f in fragments) < MIN_QUOTE_WORDS:
        return False
    haystack = normalize(text)
    return all(fragment in haystack for fragment in fragments)


def apply_evidence(
    claims: list[str],
    sources: list[Paper],
    judgements: dict[int, Judgement],
    extra_text: dict[str, str] | None = None,
) -> dict[int, Result]:
    """Turn raw judgements into final Results using code checks.

    Each cited source needs its own quote that really appears in that source's
    title or abstract. Quotes that fail verification are kept in ``rejected``.
    Claims the checker skipped are left out (unchecked).
    """
    extra_text = extra_text or {}  # paper url -> full-text excerpts
    results: dict[int, Result] = {}
    for number, claim in enumerate(claims, start=1):
        judgement = judgements.get(number)
        if judgement is None:
            continue
        if judgement.verdict == "UNSUPPORTED":
            results[number] = Result("UNSUPPORTED", "checker found no support")
            continue

        verified: list[tuple[int, str]] = []
        rejected: list[tuple[int, str]] = []
        missing: list[int] = []
        for source_number in (n for n in cited_numbers(claim) if 1 <= n <= len(sources)):
            source = sources[source_number - 1]
            quote = judgement.quotes.get(source_number, "")
            searchable = f"{source.title} {source.abstract} {extra_text.get(source.url, '')}"
            if quote and quote_in_text(quote, searchable):
                verified.append((source_number, quote))
            else:
                missing.append(source_number)
                if quote:
                    rejected.append((source_number, quote))

        evidence = tuple(verified)
        rejected_quotes = tuple(rejected)
        if not verified:
            results[number] = Result(
                "UNVERIFIED",
                "the checker's quote was not found in the source",
                evidence,
                rejected_quotes,
            )
        elif missing:
            labels = ", ".join(f"[{n}]" for n in missing)
            results[number] = Result(
                "PARTIAL",
                f"no verified quote for {labels}",
                evidence,
                rejected_quotes,
            )
        else:
            results[number] = Result(
                judgement.verdict, "", evidence, rejected_quotes
            )
    return results


def annotate_claims(
    answer: str, results: dict[int, Result], show_evidence: bool = False
) -> str:
    """Append a note to weak claim lines; optionally list verified and rejected quotes."""
    output: list[str] = []
    claim_number = 0
    for line in answer.splitlines():
        if not cited_numbers(line):
            output.append(line)
            continue
        claim_number += 1
        result = results.get(claim_number)
        if result and result.verdict in VERDICT_NOTES:
            reason = f": {result.reason}" if result.reason else ""
            line = f"{line} ({VERDICT_NOTES[result.verdict]}{reason})"
        output.append(line)
        if show_evidence and result:
            for source_number, quote in result.evidence:
                output.append(f'      evidence [{source_number}]: "{quote}"')
            for source_number, quote in result.rejected:
                output.append(f'      rejected [{source_number}]: "{quote}"')
    return "\n".join(output)


def summarize_verdicts(claim_count: int, results: dict[int, Result]) -> str:
    """One-line summary of the citation check results."""
    counts = {"SUPPORTED": 0, "PARTIAL": 0, "UNVERIFIED": 0, "UNSUPPORTED": 0}
    for number, result in results.items():
        if 1 <= number <= claim_count:
            counts[result.verdict] += 1
    unchecked = claim_count - sum(counts.values())
    return (
        f"Citation check: {counts['SUPPORTED']} supported, {counts['PARTIAL']} partial, "
        f"{counts['UNVERIFIED']} unverified, {counts['UNSUPPORTED']} unsupported, "
        f"{unchecked} unchecked."
    )
