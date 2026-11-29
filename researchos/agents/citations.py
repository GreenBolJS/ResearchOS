import re
from typing import NamedTuple

from researchos.models import Paper

CITATION_GROUP = re.compile(r"\[([\d,\s]+)\]")
MIN_QUOTE_WORDS = 4
JUDGEMENT_LINE = re.compile(
    r"^\s*(\d+)\s*\|\s*(SUPPORTED|PARTIAL|UNSUPPORTED)\s*\|\s*(BROAD|NARROW)"
    r"\s*(?:\|\s*(.*?))?\s*$",
    re.IGNORECASE,
)
_CHAR_FIXES = {
    **dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-"),
    0x2018: "'",
    0x2019: "'",
    0x201C: '"',
    0x201D: '"',
}


class Judgement(NamedTuple):
    """What the checker said about one claim, before code verifies it."""

    verdict: str
    scope: str
    quote: str


VERDICT_NOTES = {
    "PARTIAL": "check: only partly supported by the cited source",
    "UNSUPPORTED": "check: NOT supported by the cited source",
}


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


def parse_judgements(reply: str) -> dict[int, Judgement]:
    """Parse lines like '2|SUPPORTED|NARROW|"exact quote"' into Judgements."""
    judgements: dict[int, Judgement] = {}
    for line in reply.splitlines():
        match = JUDGEMENT_LINE.match(line)
        if not match:
            continue
        quote = (match.group(4) or "").strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
        if quote.upper() == "NONE":
            quote = ""
        judgements[int(match.group(1))] = Judgement(
            match.group(2).upper(), match.group(3).upper(), quote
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
    claims: list[str], sources: list[Paper], judgements: dict[int, Judgement]
) -> dict[int, tuple[str, str]]:
    """Turn raw judgements into final (verdict, reason) pairs using code checks.

    - UNSUPPORTED stays UNSUPPORTED.
    - Otherwise the quote must appear in a source the claim cites, or the
      verdict becomes UNSUPPORTED.
    - SUPPORTED with NARROW scope becomes PARTIAL.
    Claims the checker skipped are left out (counted as unchecked).
    """
    results: dict[int, tuple[str, str]] = {}
    for number, claim in enumerate(claims, start=1):
        judgement = judgements.get(number)
        if judgement is None:
            continue
        if judgement.verdict == "UNSUPPORTED":
            results[number] = ("UNSUPPORTED", "")
            continue
        texts = [
            f"{sources[n - 1].title} {sources[n - 1].abstract}"
            for n in cited_numbers(claim)
            if 1 <= n <= len(sources)
        ]
        if not any(quote_in_text(judgement.quote, t) for t in texts):
            results[number] = ("UNSUPPORTED", "quote not found in cited source")
        elif judgement.verdict == "SUPPORTED" and judgement.scope == "NARROW":
            results[number] = ("PARTIAL", "source limits this to a narrower setting")
        else:
            results[number] = (judgement.verdict, "")
    return results


def annotate_claims(answer: str, verdicts: dict[int, tuple[str, str]]) -> str:
    """Append a note to each claim line judged PARTIAL or UNSUPPORTED."""
    lines = answer.splitlines()
    claim_number = 0
    for index, line in enumerate(lines):
        if not cited_numbers(line):
            continue
        claim_number += 1
        verdict = verdicts.get(claim_number)
        if verdict and verdict[0] in VERDICT_NOTES:
            note = VERDICT_NOTES[verdict[0]]
            reason = f": {verdict[1]}" if verdict[1] else ""
            lines[index] = f"{line} ({note}{reason})"
    return "\n".join(lines)


def summarize_verdicts(claim_count: int, verdicts: dict[int, tuple[str, str]]) -> str:
    """One-line summary of the citation check results."""
    counts = {"SUPPORTED": 0, "PARTIAL": 0, "UNSUPPORTED": 0}
    for number, (verdict, _reason) in verdicts.items():
        if 1 <= number <= claim_count:
            counts[verdict] += 1
    unchecked = claim_count - sum(counts.values())
    return (
        f"Citation check: {counts['SUPPORTED']} supported, {counts['PARTIAL']} partial, "
        f"{counts['UNSUPPORTED']} unsupported, {unchecked} unchecked."
    )
