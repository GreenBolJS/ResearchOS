from pathlib import Path

import pytest
import requests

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

    def fake_get(url, params, timeout, headers=None):
        captured["url"] = url
        captured["params"] = params
        captured["headers"] = headers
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
    assert captured["headers"]["User-Agent"].startswith("ResearchOS/")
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
        '(ti:"over-smoothing" OR abs:"over-smoothing" OR '
        'ti:"oversmoothing" OR abs:"oversmoothing")'
    )


def test_build_query_all_words_normalizes_oversmoothing_alias():
    query = arxiv_client.build_query("oversmoothing GNN", match="all_words")
    assert 'ti:"over-smoothing"' in query
    assert 'ti:"oversmoothing"' in query


def test_build_query_any_words_ors_words_and_drops_stopwords():
    query = arxiv_client.build_query("theory of over-smoothing", match="any_words")
    assert query == (
        '(ti:"theory" OR abs:"theory") OR '
        '(ti:"over-smoothing" OR abs:"over-smoothing" OR '
        'ti:"oversmoothing" OR abs:"oversmoothing")'
    )


def test_build_query_any_words_keeps_field_constraints_anded():
    query = arxiv_client.build_query(
        'ti:"generative adversarial nets" graph', match="any_words"
    )
    assert query.startswith('ti:"generative adversarial nets" AND (')
    assert " OR " in query


def test_build_query_author_field():
    assert (
        arxiv_client.build_query("au:vaswani", match="all_words")
        == 'au:"vaswani"'
    )


def test_build_query_quoted_author_field_keeps_phrase():
    assert (
        arxiv_client.build_query('au:"Yoshua Bengio"', match="phrase")
        == 'au:"Yoshua Bengio"'
    )


def test_build_query_title_field_tries_hyphen_variants():
    assert (
        arxiv_client.build_query("ti:over-smoothing", match="all_words")
        == '(ti:"over-smoothing" OR ti:"oversmoothing")'
    )


def test_build_query_abstract_field_keeps_phrase():
    assert (
        arxiv_client.build_query('abs:"graph topology"', match="phrase")
        == 'abs:"graph topology"'
    )


def test_build_query_complete_title_field_keeps_phrase_and_stopwords():
    # A complete title must reach arXiv as one exact phrase: stopwords like
    # "for" are part of the title and must not be dropped.
    query = arxiv_client.build_query(
        'ti:"retrieval-augmented generation for knowledge-intensive nlp tasks"',
        match="all_words",
    )
    assert query == (
        '(ti:"retrieval-augmented generation for knowledge-intensive nlp tasks" '
        'OR ti:"retrievalaugmented generation for knowledgeintensive nlp tasks")'
    )


def test_build_query_combines_author_and_title_fields():
    assert (
        arxiv_client.build_query(
            'au:goodfellow ti:"generative adversarial networks"', match="all_words"
        )
        == 'au:"goodfellow" AND ti:"generative adversarial networks"'
    )


def test_build_query_groups_plain_words_after_a_field():
    assert (
        arxiv_client.build_query("au:vaswani attention is all you need", match="phrase")
        == 'au:"vaswani" AND '
        '(ti:"attention is all you need" OR abs:"attention is all you need")'
    )


def test_build_query_does_not_treat_a_suffix_as_a_field():
    assert (
        arxiv_client.build_query("anti:hero", match="all_words")
        == '(ti:"anti:hero" OR abs:"anti:hero")'
    )


def test_build_query_ignores_an_empty_field_prefix():
    assert (
        arxiv_client.build_query("au: graph networks", match="phrase")
        == 'ti:"graph networks" OR abs:"graph networks"'
    )


def test_search_arxiv_sends_field_query(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    search_arxiv('ti:"attention is all you need"', max_results=1)
    assert (
        captured["params"]["search_query"]
        == 'ti:"attention is all you need"'
    )


def test_search_arxiv_retries_a_timeout(monkeypatch):
    calls = []

    class FakeResponse:
        text = SAMPLE_XML

        def raise_for_status(self):
            pass

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        if len(calls) == 1:
            raise requests.Timeout("slow")
        return FakeResponse()

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    monkeypatch.setattr(arxiv_client.time, "sleep", lambda seconds: None)

    papers = search_arxiv("attention")
    assert len(calls) == 2
    assert len(papers) == 2


def test_search_arxiv_reraises_after_all_timeout_attempts(monkeypatch):
    calls = []

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        raise requests.Timeout("slow")

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    monkeypatch.setattr(arxiv_client.time, "sleep", lambda seconds: None)

    with pytest.raises(requests.Timeout):
        search_arxiv("attention")
    assert len(calls) == arxiv_client.RETRY_ATTEMPTS


def test_search_arxiv_retries_a_rate_limit(monkeypatch):
    calls = []

    class FakeResponse:
        text = SAMPLE_XML
        headers = {}

        def __init__(self, status_code):
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(
                    f"{self.status_code} error", response=self
                )

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        if len(calls) == 1:
            return FakeResponse(429)
        return FakeResponse(200)

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    monkeypatch.setattr(arxiv_client.time, "sleep", lambda seconds: None)

    papers = search_arxiv("attention")
    assert len(calls) == 2
    assert len(papers) == 2


def test_search_arxiv_uses_retry_after_header(monkeypatch):
    calls = []
    waits = []

    class FakeResponse:
        text = SAMPLE_XML

        def __init__(self, status_code, headers=None):
            self.status_code = status_code
            self.headers = headers or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(f"{self.status_code} error", response=self)

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        if len(calls) == 1:
            return FakeResponse(429, {"Retry-After": "12"})
        return FakeResponse(200)

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    monkeypatch.setattr(arxiv_client.time, "sleep", waits.append)

    papers = search_arxiv("attention")
    assert len(calls) == 2
    assert waits == [12.0]
    assert len(papers) == 2


def test_search_arxiv_backs_off_when_rate_limited(monkeypatch):
    waits = []

    class FakeResponse:
        text = ""
        headers = {}

        def __init__(self):
            self.status_code = 429

        def raise_for_status(self):
            raise requests.HTTPError("429 error", response=self)

    monkeypatch.setattr(
        arxiv_client.requests,
        "get",
        lambda url, params, timeout, headers=None: FakeResponse(),
    )
    monkeypatch.setattr(arxiv_client.time, "sleep", waits.append)

    with pytest.raises(requests.HTTPError):
        search_arxiv("attention")
    assert waits == [5.0, 10.0, 20.0]


def test_search_arxiv_reports_a_robot_block_without_retrying(monkeypatch):
    calls = []

    class FakeResponse:
        text = ""
        headers = {}
        status_code = 403

        def raise_for_status(self):
            raise requests.HTTPError("403 error", response=self)

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        return FakeResponse()

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)

    with pytest.raises(arxiv_client.ArxivBlockedError) as error:
        search_arxiv("attention")
    assert "HTTP 403" in str(error.value)
    assert "robot block" in str(error.value)
    assert len(calls) == 1


def test_search_arxiv_does_not_retry_a_404(monkeypatch):
    calls = []

    class FakeResponse:
        text = ""
        headers = {}

        def __init__(self, status_code):
            self.status_code = status_code

        def raise_for_status(self):
            raise requests.HTTPError("404 error", response=self)

    def fake_get(url, params, timeout, headers=None):
        calls.append(1)
        return FakeResponse(404)

    monkeypatch.setattr(arxiv_client.requests, "get", fake_get)
    monkeypatch.setattr(arxiv_client.time, "sleep", lambda seconds: None)

    with pytest.raises(requests.HTTPError):
        search_arxiv("attention")
    assert len(calls) == 1


def test_build_query_rejects_unknown_match_mode():
    with pytest.raises(ValueError):
        arxiv_client.build_query("x", match="fuzzy")


def test_search_arxiv_passes_match_mode_to_request(monkeypatch):
    captured = fake_arxiv(monkeypatch)
    search_arxiv("graph networks", match="all_words")
    assert " AND " in captured["params"]["search_query"]
