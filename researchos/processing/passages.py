import re

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "the", "to", "what", "which", "with",
    "main", "approach", "approaches", "method", "methods", "using", "use",
}
REFERENCES_HEADING = re.compile(r"\n\s*(?:references|bibliography)\s*\n", re.IGNORECASE)
NUMBERED_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*[.)]?\s+\S")

SECTION_WEIGHTS = {
    "related work": -2,
    "background": -1,
    "introduction": -1,
    "motivation": -1,
    "preliminar": -1,
    "experiment": 3,
    "evaluation": 3,
    "result": 3,
    "analysis": 3,
    "ablation": 3,
    "discussion": 1,
    "conclusion": 1,
}

METHOD_HEADINGS = {
    "method", "methods", "methodology", "approach", "approaches",
    "proposed method", "proposed approach", "our method", "our approach",
    "model", "models", "model architecture", "architecture", "framework",
    "proposed model", "proposed framework", "the proposed model",
    "the proposed method", "the proposed approach", "the proposed framework",
}

KNOWN_HEADINGS = {
    "introduction", "background", "related work", "preliminaries", "motivation",
    "method", "methods", "methodology", "approach", "approaches", "model",
    "models", "architecture", "framework", "experiments", "experiment",
    "experimental setup", "evaluation", "results", "result", "analysis",
    "ablation", "ablation study", "discussion", "conclusion", "conclusions",
    "limitations",
}


def keywords(text: str) -> set[str]:
    """Lowercase content words (3+ letters, no stopwords)."""
    return {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 2 and word not in STOPWORDS
    }


def keyword_score(text: str, words: set[str]) -> int:
    """How many distinct keywords appear in the text."""
    return len(words & set(re.findall(r"[a-z0-9]+", text.lower())))


def strip_references(text: str) -> str:
    """Cut the bibliography off, if a References heading sits in the latter part."""
    matches = list(REFERENCES_HEADING.finditer(text))
    if matches and matches[-1].start() > len(text) * 0.4:
        return text[: matches[-1].start()]
    return text


def _heading_label(line: str) -> str:
    """Drop numbering and a trailing colon; lowercase and collapse spaces."""
    label = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", line).strip().rstrip(":")
    return " ".join(label.lower().split())


def _heading_text(line: str) -> str:
    """Keep any section number; lowercase and collapse spaces."""
    return " ".join(line.strip().rstrip(":").lower().split())


def _top_number(heading: str) -> int | None:
    """Top-level number of a heading like '2.1 graph property prediction'."""
    match = re.match(r"(\d+)(?:\.\d+)*\b", heading)
    return int(match.group(1)) if match else None


def _is_heading(line: str) -> bool:
    """True for short, standalone lines that look like section headings."""
    stripped = line.strip()
    if not stripped or len(stripped) > 70:
        return False
    words = stripped.rstrip(":").split()
    if len(words) > 8:
        return False
    if _heading_label(stripped) in KNOWN_HEADINGS:
        return True
    if NUMBERED_HEADING.match(stripped):
        return True
    if stripped.isupper() and any(char.isalpha() for char in stripped):
        return True
    skip = {"and", "of", "for", "the", "in", "on", "with", "to", "a", "an"}
    significant = [word for word in words if word.lower() not in skip]
    return bool(significant) and all(word[0].isupper() for word in significant)


def section_weight(heading: str) -> int:
    """Score a section by how useful it usually is for method/result evidence."""
    label = heading.lower().strip()
    if not label:
        return 0
    if label in METHOD_HEADINGS:
        return 2
    for key, weight in SECTION_WEIGHTS.items():
        if key in label:
            return weight
    if "method" in label or "approach" in label:
        return 2
    return 0


def split_sections(text: str) -> list[tuple[str, str]]:
    """Split text at recognized headings; returns (heading, body) pairs.

    Headings are lowercased and keep their section number, if any. Text before
    the first heading has an empty heading. Text with no recognized headings
    comes back as one section with an empty heading.
    """
    sections: list[tuple[str, str]] = []
    heading = ""
    body: list[str] = []
    for line in text.splitlines():
        if _is_heading(line):
            if body or heading:
                sections.append((heading, "\n".join(body)))
            heading = _heading_text(line)
            body = []
        else:
            body.append(line)
    if body or heading:
        sections.append((heading, "\n".join(body)))
    return sections


def _position_weights(headings: list[str]) -> list[int]:
    """Section weights, boosting descriptive method headings by position.

    Many papers title their method section after the method itself ("Deep
    Supervision") instead of saying "Method". With numbered headings, any
    unweighted section between related work and the first experiments/results
    section is treated as part of the method. Unnumbered papers fall back to
    document order.
    """
    weights = [section_weight(heading) for heading in headings]
    first_result = next((i for i, weight in enumerate(weights) if weight >= 3), None)
    if first_result is None:
        return weights

    numbers = [_top_number(heading) for heading in headings]
    related = next(
        (
            number
            for heading, number in zip(headings, numbers)
            if number is not None and "related work" in heading
        ),
        None,
    )
    result_number = numbers[first_result]
    if related is not None and result_number is not None:
        for i, number in enumerate(numbers):
            if (
                number is not None
                and related < number < result_number
                and headings[i]
                and weights[i] == 0
            ):
                weights[i] = 2
        return weights

    start = 0
    for i in range(first_result):
        label = headings[i]
        if any(key in label for key in ("introduction", "related work", "background")):
            start = i + 1
    for i in range(start, first_result):
        if headings[i] and headings[i] != "abstract" and weights[i] == 0:
            weights[i] = 2
    return weights


def clean_text(text: str) -> str:
    """Rejoin words hyphenated across lines and collapse all whitespace."""
    return " ".join(text.replace("-\n", "").split())


def split_passages(text: str, size: int) -> list[str]:
    """Split text into passages of at most `size` characters, at word boundaries."""
    passages: list[str] = []
    current: list[str] = []
    length = 0
    for word in clean_text(text).split(" "):
        if current and length + len(word) + 1 > size:
            passages.append(" ".join(current))
            current, length = [], 0
        current.append(word)
        length += len(word) + 1
    if current:
        passages.append(" ".join(current))
    return [p for p in passages if p.strip()]


def best_passages(text: str, question: str, count: int, size: int) -> list[str]:
    """Return up to `count` passages that match the question best, in document order.

    Passages that contain none of the question's keywords are never returned.
    Method and results sections get a bonus over introductions and related work,
    so excerpts are more likely to contain the paper's own approach and findings.
    """
    words = keywords(question)
    sections = split_sections(strip_references(text))
    weights = _position_weights([heading for heading, _ in sections])
    scored: list[tuple[int, int, str]] = []
    index = 0
    for (heading, body), weight in zip(sections, weights):
        if heading == "abstract":
            continue  # the abstract is already part of the source text
        for passage in split_passages(body, size):
            score = keyword_score(passage, words)
            if score > 0:
                scored.append((score + weight, index, passage))
            index += 1
    ranked = sorted(scored, key=lambda item: (-item[0], item[1]))
    chosen = sorted(ranked[:count], key=lambda item: item[1])
    return [passage for _, _, passage in chosen]
