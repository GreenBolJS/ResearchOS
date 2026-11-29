from pathlib import Path

from researchos.ingestion import arxiv_client
from researchos.ingestion.arxiv_client import parse_arxiv_response, search_arxiv

SAMPLE_XML = (Path(__file__).parent / "fixtures" / "arxiv_sample.xml").read_text()


def test_parse_returns_all_entries():
    papers = parse_arxiv_response(SAMPLE_XML)
    assert len(papers) == 2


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

    papers = search_arxiv("attention", max_results=2)

    assert captured["params"]["search_query"] == "all:attention"
    assert captured["params"]["max_results"] == 2
    assert len(papers) == 2
