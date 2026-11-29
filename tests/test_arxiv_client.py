from pathlib import Path

import pytest

from researchos.ingestion import arxiv_client
from researchos.ingestion.arxiv_client import parse_arxiv_response, search_arxiv

SAMPLE_XML = (Path(__file__).parent / "fixtures" / "arxiv_sample.xml").read_text()


def fake_arxiv(monkeypatch) -> dict:
    """Replace requests.get with a fake; return a dict that records the request."""
    captured = {}

    class FakeResponse:
        text = SAMPLE_XML

        def raise_for_status(self):
            pass

    def fake_get(url, params, timeout):
        captured["url"] = url
        captured["params"] = params
        return FakeResponse()

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    return captured


def test_parse_returns_all_entries():
    assert len(parse_arxiv_response(SAMPLE_XML)) == 2


def test_parse_extracts_fields_and_cleans_whitespace():
    first = parse_arxiv_response(SAMPLE_XML)[0]
    assert first.title == "Attention Is All You Need"
    assert first.authors == ["Ashish Vaswani", "Noam Shazeer"]
    assert first.abstract.startswith("The dominant sequence transduction models")
    assert "\n" not in first.abstract
    assert first.url == "http://arxiv.org/abs/1706.03762v7"


def test_parse_empty_feed_returns_empty_list():
    empty = '<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
    assert parse_arxiv_response(empty) == []


def test_search_arxiv_sends_expected_request(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    papers = search_arxiv("attention", max_results=2)
    assert captured["params"]["search_query"] == 'ti:"attention" OR abs:"attention"'
    assert captured["params"]["max_results"] == 2
    assert captured["params"]["sortBy"] == "relevance"
    assert len(papers) == 2


def test_search_arxiv_newest_sorts_by_submitted_date(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    search_arxiv("attention", sort="newest")
    assert captured["params"]["sortBy"] == "submittedDate"
    assert captured["params"]["sortOrder"] == "descending"


def test_search_arxiv_strips_user_quotes(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    search_arxiv('say "hi"')
    assert captured["params"]["search_query"] == 'ti:"say hi" OR abs:"say hi"'


def test_search_arxiv_rejects_unknown_sort():
    with pytest.raises(ValueError):
        search_arxiv("attention", sort="random")


def test_build_query_phrase_mode():
    assert (
        arxiv_client.build_query("graph neural networks")
        == 'ti:"graph neural networks" OR abs:"graph neural networks"'
    )


def test_build_query_all_words_mode_ands_words_and_drops_stopwords():
    query = arxiv_client.build_query("theory of over-smoothing", match="all_words")
    assert query == (
        '(ti:"theory" OR abs:"theory") AND '
        '(ti:"over-smoothing" OR abs:"over-smoothing")'
    )


def test_build_query_rejects_unknown_match_mode():
    with pytest.raises(ValueError):
        arxiv_client.build_query("x", match="fuzzy")


def test_search_arxiv_passes_match_mode_to_request(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    search_arxiv("graph networks", match="all_words")
    assert " AND " in captured["params"]["search_query"]
