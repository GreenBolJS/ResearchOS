import pytest
import requests

from researchos.llm import groq_client
from researchos.llm.groq_client import LLMError, complete


class FakeResponse:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code = status_code
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def good_body(content="  A summary.  "):
    return {"choices": [{"message": {"content": content}}]}


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    monkeypatch.setattr(groq_client.time, "sleep", lambda seconds: None)


def test_complete_returns_reply_and_sends_expected_request(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update(url=url, headers=headers, json=json)
        return FakeResponse(body=good_body())

    monkeypatch.setattr(groq_client.requests, "post", fake_post)
    reply = complete("sys prompt", "user text", api_key="k123", model="some-model")

    assert reply == "A summary."
    assert captured["headers"]["Authorization"] == "Bearer k123"
    assert captured["json"]["model"] == "some-model"
    assert captured["json"]["messages"][0] == {"role": "system", "content": "sys prompt"}
    assert captured["json"]["messages"][1] == {"role": "user", "content": "user text"}


def test_complete_raises_on_http_error(monkeypatch):
    monkeypatch.setattr(
        groq_client.requests,
        "post",
        lambda *a, **k: FakeResponse(status_code=500, text="server broke"),
    )
    with pytest.raises(LLMError, match="500"):
        complete("s", "u", "k", "m")


def test_complete_retries_after_rate_limit_then_succeeds(monkeypatch, capsys):
    replies = [FakeResponse(status_code=429, text="slow down"), FakeResponse(body=good_body("ok"))]
    monkeypatch.setattr(groq_client.requests, "post", lambda *a, **k: replies.pop(0))
    assert complete("s", "u", "k", "m") == "ok"
    assert "Rate limited" in capsys.readouterr().err


def test_complete_gives_up_after_repeated_rate_limits(monkeypatch):
    calls = []

    def always_429(*args, **kwargs):
        calls.append(1)
        return FakeResponse(status_code=429, text="slow down")

    monkeypatch.setattr(groq_client.requests, "post", always_429)
    with pytest.raises(LLMError, match="429"):
        complete("s", "u", "k", "m")
    assert len(calls) == groq_client.RATE_LIMIT_RETRIES + 1


def test_complete_raises_on_network_error(monkeypatch):
    def failing_post(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(groq_client.requests, "post", failing_post)
    with pytest.raises(LLMError, match="could not reach"):
        complete("s", "u", "k", "m")


def test_complete_raises_on_unexpected_response(monkeypatch):
    monkeypatch.setattr(
        groq_client.requests, "post", lambda *a, **k: FakeResponse(body={"oops": 1})
    )
    with pytest.raises(LLMError, match="unexpected"):
        complete("s", "u", "k", "m")


def test_complete_retries_an_empty_reply(monkeypatch, capsys):
    replies = [FakeResponse(body=good_body("")), FakeResponse(body=good_body("ok"))]
    monkeypatch.setattr(groq_client.requests, "post", lambda *a, **k: replies.pop(0))
    assert complete("s", "u", "k", "m") == "ok"
    assert "empty" in capsys.readouterr().err


def test_complete_raises_after_repeated_empty_replies(monkeypatch):
    monkeypatch.setattr(
        groq_client.requests,
        "post",
        lambda *a, **k: FakeResponse(body=good_body("   ")),
    )
    with pytest.raises(LLMError, match="empty"):
        complete("s", "u", "k", "m")
