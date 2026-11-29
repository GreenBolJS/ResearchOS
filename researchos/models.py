from dataclasses import dataclass


@dataclass(frozen=True)
class Paper:
    """A single academic paper, as returned by a search source."""

    title: str
    authors: list[str]
    abstract: str
    url: str
