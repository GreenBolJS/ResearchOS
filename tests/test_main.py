import pytest
import requests

from researchos import main as cli
from researchos.models import Paper
from researchos.storage.json_store import save_papers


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
    text = cli.format_paper(1, make_paper(authors=["A", "B", "C", "D", "E"]))
    assert "A, B, C et al." in text
    assert "D" not in text.split("Authors:")[1].split("\n")[0]


def test_main_prints_results(monkeypatch, capsys):
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper()]
    )
    exit_code = cli.main(["attention", "--max-results", "1"])
    assert exit_code == 0
    assert "Attention Is All You Need" in capsys.readouterr().out


def test_main_handles_no_results(monkeypatch, capsys):
    monkeypatch.setattr(cli, "search_arxiv", lambda query, max_results, sort: [])
    assert cli.main(["nonexistent topic"]) == 0
    assert "No papers found." in capsys.readouterr().out


def test_main_reports_network_errors(monkeypatch, capsys):
    def failing_search(query, max_results, sort):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(cli, "search_arxiv", failing_search)
    assert cli.main(["attention"]) == 1
    assert "could not reach arXiv" in capsys.readouterr().err


def test_main_save_writes_file(monkeypatch, capsys, tmp_path):
    target = tmp_path / "saved.json"
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper()]
    )
    monkeypatch.setattr(cli, "default_save_path", lambda query: target)
    assert cli.main(["attention", "--save"]) == 0
    assert target.exists()
    assert "Saved 1 papers" in capsys.readouterr().out


def test_main_load_shows_saved_papers(capsys, tmp_path):
    path = tmp_path / "saved.json"
    save_papers([make_paper()], path)
    assert cli.main(["--load", str(path)]) == 0
    assert "Attention Is All You Need" in capsys.readouterr().out


def test_main_load_reports_missing_file(capsys, tmp_path):
    assert cli.main(["--load", str(tmp_path / "missing.json")]) == 1
    assert "could not load" in capsys.readouterr().err


def test_main_requires_query_or_load():
    with pytest.raises(SystemExit):
        cli.main([])
