"""Structure-aware chunking of extracted PDF text.

Full text is split at recognized section headings first, so every chunk can be
tagged with the section it came from, then cut into ~1,000-character chunks that
overlap by ~150 characters. The tags drive the section multipliers in
`researchos.processing.hybrid`; the overlap keeps a sentence that straddles a
boundary readable in one of the two chunks.
"""

from dataclasses import dataclass

from researchos.processing.passages import (
    METHOD_HEADINGS,
    clean_text,
    split_sections,
    strip_references,
)

CHUNK_CHARS = 1000
CHUNK_OVERLAP = 150

EXPERIMENT_KEYS = ("experiment", "evaluation", "result", "analysis", "ablation")
FRONT_MATTER_KEYS = (
    "related work",
    "background",
    "introduction",
    "preliminar",
    "motivation",
)
CONCLUSION_KEYS = ("conclusion", "limitation", "discussion")
SECTION_TAGS = ("abstract", "method", "experiments", "conclusion", "other")


@dataclass(frozen=True)
class Chunk:
    """One retrieval unit: its text plus the section it came from."""

    index: int
    section: str
    heading: str
    text: str


def section_tag(heading: str) -> str:
    """Map a section heading to abstract/method/experiments/conclusion/other.

    The order mirrors `passages.section_weight`: an exact method heading wins,
    then front matter (which is never method), then experiment vocabulary, then
    a descriptive title that merely contains "method"/"approach".
    """
    label = " ".join(heading.lower().split())
    if not label:
        return "other"
    if label.startswith("abstract"):
        return "abstract"
    if label in METHOD_HEADINGS:
        return "method"
    if any(key in label for key in FRONT_MATTER_KEYS):
        return "other"
    if any(key in label for key in EXPERIMENT_KEYS):
        return "experiments"
    if "method" in label or "approach" in label:
        return "method"
    if any(key in label for key in CONCLUSION_KEYS):
        return "conclusion"
    return "other"


def split_chunks(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into word-boundary chunks of at most `size` characters.

    Each chunk after the first repeats roughly `overlap` characters of the
    previous chunk's tail, so no sentence is split across two excerpts without
    being readable in one of them.
    """
    if size <= 0:
        raise ValueError("chunk size must be positive")
    words = [word for word in clean_text(text).split(" ") if word]
    if not words:
        return []

    overlap = max(0, min(overlap, size - 1))
    chunks: list[str] = []
    start = 0
    total = len(words)
    while start < total:
        current: list[str] = []
        length = 0
        index = start
        while index < total:
            addition = len(words[index]) + (1 if current else 0)
            if current and length + addition > size:
                break
            current.append(words[index])
            length += addition
            index += 1
        chunks.append(" ".join(current))
        if index >= total:
            break

        # Re-add the tail words that fit in the overlap window; always advance.
        next_start = index
        tail_chars = 0
        while next_start - 1 > start:
            tail = len(words[next_start - 1]) + 1
            if tail_chars + tail > overlap:
                break
            tail_chars += tail
            next_start -= 1
        start = max(next_start, start + 1)
    return chunks


def parse_chunks(
    text: str,
    size: int = CHUNK_CHARS,
    overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    """Parse extracted PDF text into section-tagged chunks in document order."""
    chunks: list[Chunk] = []
    index = 0
    for heading, body in split_sections(strip_references(text)):
        tag = section_tag(heading)
        for piece in split_chunks(body, size, overlap):
            chunks.append(Chunk(index=index, section=tag, heading=heading, text=piece))
            index += 1
    return chunks
