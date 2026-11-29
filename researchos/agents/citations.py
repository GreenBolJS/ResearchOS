import re

from researchos.models import Paper

CITATION_GROUP = re.compile(r"\[([\d,\s]+)\]")
VERDICT_LINE = re.compile(
    r"^\s*(\d+)\s*\|\s*(SUPPORTED|PARTIAL|UNSUPPORTED)\s*(?:\|\s*(.*?))?\s*$",
    re.IGNORECASE,
)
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


def parse_verdicts(reply: str) -> dict[int, tuple[str, str]]:
    """Parse lines like '2|PARTIAL|reason' into {2: ('PARTIAL', 'reason')}."""
    verdicts: dict[int, tuple[str, str]] = {}
    for line in reply.splitlines():
        match = VERDICT_LINE.match(line)
        if match:
            verdicts[int(match.group(1))] = (
                match.group(2).upper(),
                (match.group(3) or "").strip(),
            )
    return verdicts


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
