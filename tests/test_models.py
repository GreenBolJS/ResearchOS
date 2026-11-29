import pytest
from dataclasses import FrozenInstanceError

from researchos.models import Paper


def make_paper() -> Paper:
    return Paper(
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        abstract="We propose a new architecture based on attention.",
        url="https://arxiv.org/abs/1706.03762",
    )


def test_paper_stores_fields():
    paper = make_paper()
    assert paper.title == "Attention Is All You Need"
    assert paper.authors == ["Ashish Vaswani", "Noam Shazeer"]
    assert paper.url.startswith("https://arxiv.org/")


def test_paper_is_immutable():
    paper = make_paper()
    with pytest.raises(FrozenInstanceError):
        paper.title = "Something else"
