import re

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "the", "to", "what", "which", "with",
    "main", "approach", "approaches", "method", "methods", "using", "use",
}
REFERENCES_HEADING = re.compile(r"\n\s*(?:references|bibliography)\s*\n", re.IGNORECASE)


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
    """
    words = keywords(question)
    passages = split_passages(strip_references(text), size)
    ranked = sorted(
        ((keyword_score(p, words), index) for index, p in enumerate(passages)),
        key=lambda item: (-item[0], item[1]),
    )
    chosen = sorted(index for score, index in ranked[:count] if score > 0)
    return [passages[index] for index in chosen]
