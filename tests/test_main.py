import requests

from researchos import main as cli
from researchos.models import Paper


def make_paper(authors=None) -> Paper:
    return Paper(
        title="Attention Is All You Need",
        authors=authors or ["Ashish Vaswani", "Noam Shazeer"],
        abstract="We propose a new architecture based on attention.",
        url="http://arxiv.org/abs/1706.03762v7",
    )


def test_format_paper_includes_key_fields():
    text = cli.format_paper(1, make_paper())
    assert text.startswith("1. Attention Is All You Need")
    assert "Ashish Vaswani, Noam Shazeer" in text
    assert "http://arxiv.org/abs/1706.03762v7" in text


def test_format_paper_truncates_long_author_lists():
    authors = ["A", "B", "C", "D", "E"]
    text = cli.format_paper(1, make_paper(authors=authors))
    assert "A, B, C et al." in text
    assert "D" not in text.split("Authors:")[1].split("\n")[0]


def test_main_prints_results(monkeypatch, capsys):
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results: [make_paper()]
    )
    exit_code = cli.main(["attention", "--max-results", "1"])
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Attention Is All You Need" in output


def test_main_handles_no_results(monkeypatch, capsys):
    monkeypatch.setattr(cli, "search_arxiv", lambda query, max_results: [])
    exit_code = cli.main(["nonexistent topic"])
    assert exit_code == 0
    assert "No papers found." in capsys.readouterr().out


def test_main_reports_network_errors(monkeypatch, capsys):
    def failing_search(query, max_results):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(cli, "search_arxiv", failing_search)
    exit_code = cli.main(["attention"])
    assert exit_code == 1
    assert "could not reach arXiv" in capsys.readouterr().err
