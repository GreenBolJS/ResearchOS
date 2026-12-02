"""Tests for the local web API in :mod:`researchos.web`."""

import io
import json

import pytest
import requests

from researchos.agents.citations import Result
from researchos.agents.research_agent import AnswerTurn, ResearchSession
from researchos.ingestion.arxiv_client import ArxivBlockedError
from researchos.llm.groq_client import LLMError
from researchos.models import Paper
from researchos.web import (
    MAX_BODY_BYTES,
    WEB_ROOT,
    Conversation,
    ResearchHandler,
    SessionStore,
    WebApp,
    paper_payload,
    session_payload,
    turn_payload,
)


def make_paper(title="Attention Is All You Need") -> Paper:
    return Paper(
        title=title,
        authors=["Ashish Vaswani", "Noam Shazeer"],
        abstract="We propose a new architecture based on attention.",
        url="http://arxiv.org/abs/1706.03762v7",
    )


def make_turn(question="What is attention?", answer="Attention is a mechanism [1]."):
    return AnswerTurn(
        question=question,
        answer=answer,
        final_answer=answer,
        cited=[make_paper()],
        results={
            1: Result(
                "SUPPORTED",
                "quote matches the source",
                evidence=((1, "attention is a mechanism"),),
            )
        },
    )


def make_session(question="What is attention?", turn=None):
    session = ResearchSession(
        question=question,
        queries=["attention mechanism"],
        papers=[make_paper()],
    )
    session.history.append((question, (turn or make_turn(question)).answer))
    return session


def make_app(**overrides):
    calls = {"start": [], "answer": []}

    def start(question, api_key, model, **kwargs):
        calls["start"].append((question, api_key, model, kwargs))
        return make_turn(question), make_session(question)

    def answer(session, message, api_key, model, **kwargs):
        calls["answer"].append((session, message, api_key, model, kwargs))
        turn = make_turn(message)
        session.history.append((message, turn.answer))
        return turn

    app = WebApp(
        overrides.get("api_key", "key"),
        overrides.get("model", "test-model"),
        start=overrides.get("start", start),
        answer=overrides.get("answer", answer),
        store=overrides.get("store"),
    )
    return app, calls


def test_paper_payload_serializes_all_fields():
    payload = paper_payload(make_paper())
    assert payload == {
        "title": "Attention Is All You Need",
        "authors": ["Ashish Vaswani", "Noam Shazeer"],
        "abstract": "We propose a new architecture based on attention.",
        "url": "http://arxiv.org/abs/1706.03762v7",
    }


def test_turn_payload_includes_verdicts_and_evidence():
    payload = turn_payload(make_turn())
    assert payload["question"] == "What is attention?"
    assert payload["cited"][0]["title"] == "Attention Is All You Need"
    assert payload["verdict_summary"].startswith("Citation check: 1 supported")
    assert payload["verdicts"]["1"]["verdict"] == "SUPPORTED"
    assert payload["verdicts"]["1"]["evidence"] == [
        {"source": 1, "quote": "attention is a mechanism"}
    ]


def test_turn_payload_falls_back_to_raw_answer():
    turn = AnswerTurn(question="Why?", answer="Raw answer [1].")
    payload = turn_payload(turn)
    assert payload["answer"] == "Raw answer [1]."


def test_session_payload_counts_papers_and_turns():
    conversation = Conversation(id="abc", session=make_session())
    conversation.turns.append(make_turn())
    payload = session_payload(conversation)
    assert payload["id"] == "abc"
    assert payload["paper_count"] == 1
    assert payload["turn_count"] == 1
    assert payload["turns"][0]["question"] == "What is attention?"
    assert payload["queries"] == ["attention mechanism"]


def test_health_reports_configuration():
    app, _ = make_app(api_key="", model="")
    assert app.health()["groq_configured"] is False
    app, _ = make_app()
    health = app.health()
    assert health["status"] == "ok"
    assert health["groq_configured"] is True
    assert health["model"] == "test-model"
    assert health["sessions"] == 0


def test_create_session_requires_a_question():
    app, calls = make_app()
    status, body = app.create_session({"question": "   "})
    assert status == 400
    assert "question" in body["error"].lower()
    assert calls["start"] == []


def test_create_session_requires_credentials():
    app, calls = make_app(api_key="", model="")
    status, body = app.create_session({"question": "What is attention?"})
    assert status == 503
    assert "GROQ_API_KEY" in body["error"]
    assert calls["start"] == []


def test_create_session_returns_payload_and_stores_turn():
    app, calls = make_app()
    status, body = app.create_session(
        {"question": "What is attention?", "full_text": True, "show_evidence": False}
    )
    assert status == 201
    session = body["session"]
    assert session["id"]
    assert session["turn_count"] == 1
    assert session["full_text"] is True
    assert session["turns"][0]["answer"] == "Attention is a mechanism [1]."
    assert calls["start"] == [
        (
            "What is attention?",
            "key",
            "test-model",
            {"show_evidence": False, "full_text": True},
        )
    ]
    assert app.store.count() == 1


def test_follow_up_appends_turn_to_same_conversation():
    app, calls = make_app()
    _, created = app.create_session({"question": "What is attention?"})
    session_id = created["session"]["id"]

    status, body = app.add_message(
        session_id, {"message": "Why does it work?", "show_evidence": True}
    )
    assert status == 200
    assert body["turn"]["question"] == "Why does it work?"
    assert body["session"]["turn_count"] == 2
    assert body["session"]["turns"][1]["question"] == "Why does it work?"
    assert calls["answer"][0][1] == "Why does it work?"
    assert calls["answer"][0][4] == {"show_evidence": True}

    status, fetched = app.get_session(session_id)
    assert status == 200
    assert fetched["session"]["turn_count"] == 2


def test_follow_up_rejects_unknown_session():
    app, _ = make_app()
    status, body = app.add_message("missing", {"message": "Why?"})
    assert status == 404
    assert "no longer available" in body["error"]


def test_follow_up_requires_a_message():
    app, _ = make_app()
    _, created = app.create_session({"question": "What is attention?"})
    status, body = app.add_message(created["session"]["id"], {"message": " "})
    assert status == 400
    assert "follow-up" in body["error"].lower()


def test_delete_session_removes_it():
    app, _ = make_app()
    _, created = app.create_session({"question": "What is attention?"})
    session_id = created["session"]["id"]
    status, body = app.delete_session(session_id)
    assert status == 200 and body == {"deleted": True}
    assert app.get_session(session_id)[0] == 404
    assert app.delete_session(session_id)[0] == 404


def test_error_mapping_for_create_session():
    def start_blocked(*args, **kwargs):
        raise ArxivBlockedError("blocked")

    app, _ = make_app(start=start_blocked)
    status, body = app.create_session({"question": "What is attention?"})
    assert status == 503
    assert "arXiv blocked" in body["error"]

    def start_network(*args, **kwargs):
        raise requests.ConnectionError("offline")

    app, _ = make_app(start=start_network)
    status, body = app.create_session({"question": "What is attention?"})
    assert status == 502
    assert "Could not reach arXiv" in body["error"]

    def start_llm(*args, **kwargs):
        raise LLMError("model unavailable")

    app, _ = make_app(start=start_llm)
    status, body = app.create_session({"question": "What is attention?"})
    assert status == 502
    assert body["error"] == "model unavailable"

    def start_value(*args, **kwargs):
        raise ValueError("bad input")

    app, _ = make_app(start=start_value)
    status, body = app.create_session({"question": "What is attention?"})
    assert status == 400
    assert body["error"] == "bad input"


def test_error_mapping_for_follow_up_leaves_session_usable():
    def answer_llm(*args, **kwargs):
        raise LLMError("model unavailable")

    app, _ = make_app(answer=answer_llm)
    _, created = app.create_session({"question": "What is attention?"})
    session_id = created["session"]["id"]
    status, body = app.add_message(session_id, {"message": "Why?"})
    assert status == 502
    assert body["error"] == "model unavailable"
    assert app.get_session(session_id)[0] == 200
    assert app.get_session(session_id)[1]["session"]["turn_count"] == 1


def test_session_store_evicts_oldest_when_full():
    store = SessionStore(max_sessions=2)
    sessions = [
        store.create(make_session(f"question {index}"), False) for index in range(3)
    ]
    assert store.count() == 2
    assert store.get(sessions[0].id) is None
    assert store.get(sessions[1].id) is sessions[1]
    assert store.get(sessions[2].id) is sessions[2]


def test_conversation_has_an_independent_lock():
    first = Conversation(id="a", session=make_session())
    second = Conversation(id="b", session=make_session())
    assert first.lock is not second.lock
    acquired = first.lock.acquire(blocking=False)
    assert acquired is True
    try:
        assert second.lock.acquire(blocking=False) is True
        second.lock.release()
    finally:
        first.lock.release()


def test_static_frontend_assets_are_packaged():
    assert (WEB_ROOT / "index.html").is_file()
    for name in ("app.css", "app.js", "favicon.svg"):
        assert (WEB_ROOT / "static" / name).is_file()
    html = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
    assert "/static/app.css" in html
    assert "/static/app.js" in html


@pytest.mark.parametrize("method", ["get_session", "delete_session"])
def test_unknown_session_returns_404(method):
    app, _ = make_app()
    status, _ = getattr(app, method)("missing")
    assert status == 404


def test_turn_payload_lists_claim_lines_in_checker_order():
    turn = make_turn(
        answer="Attention is a mechanism [1].\nPlain prose with no citation."
    )
    payload = turn_payload(turn)
    assert payload["claims"] == ["Attention is a mechanism [1]."]


def test_turn_payload_claims_exclude_verdict_annotations():
    turn = make_turn(answer="Attention is a mechanism [1].")
    turn.final_answer = "Attention is a mechanism [1] (check: only partly supported)"
    payload = turn_payload(turn)
    assert payload["claims"] == ["Attention is a mechanism [1]."]
    assert "only partly supported" in payload["answer"]


def test_turn_payload_serializes_unchecked_claims():
    turn = make_turn()
    turn.unchecked_claims = [(2, "A second claim [1].")]
    payload = turn_payload(turn)
    assert payload["unchecked_claims"] == [
        {"number": 2, "claim": "A second claim [1]."}
    ]


def http_request(app, method, path, body=b"", headers=None):
    """Call one handler method without opening a socket.

    Returns (status, lower-case headers, body bytes, handler). ``do_*`` writes
    the raw HTTP response into an in-memory ``wfile``, so this exercises real
    routing, JSON encoding, and static-file resolution.
    """
    handler_cls = type("HarnessHandler", (ResearchHandler,), {"app": app})
    handler = handler_cls.__new__(handler_cls)
    handler.path = path
    handler.command = method
    handler.request_version = "HTTP/1.1"
    handler.requestline = f"{method} {path} HTTP/1.1"
    handler.client_address = ("127.0.0.1", 50000)
    handler.server = None
    handler.close_connection = False
    handler.rfile = io.BytesIO(body)
    handler.wfile = io.BytesIO()
    handler.headers = dict(headers or {})
    handler.log_message = lambda *args, **kwargs: None

    getattr(handler, "do_" + method)()

    raw = handler.wfile.getvalue()
    head, _, payload = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1])
    response_headers = {}
    for line in lines[1:]:
        key, _, value = line.partition(":")
        response_headers[key.strip().lower()] = value.strip()
    return status, response_headers, payload, handler


def post_json(app, path, payload):
    body = json.dumps(payload).encode("utf-8")
    return http_request(
        app, "POST", path, body=body, headers={"Content-Length": str(len(body))}
    )


def test_handler_health_route_returns_json_headers():
    app, _ = make_app()
    status, headers, body, _ = http_request(app, "GET", "/api/health")
    assert status == 200
    assert headers["content-type"] == "application/json; charset=utf-8"
    assert headers["cache-control"] == "no-store"
    assert headers["x-content-type-options"] == "nosniff"
    payload = json.loads(body)
    assert payload["status"] == "ok"
    assert payload["model"] == "test-model"


def test_handler_serves_index_and_packaged_assets():
    app, _ = make_app()
    cases = [
        ("/", "text/html; charset=utf-8", b"/static/app.js"),
        ("/index.html", "text/html; charset=utf-8", b"ResearchOS"),
        ("/static/app.css", "text/css; charset=utf-8", b"--accent"),
        ("/static/app.js", "text/javascript; charset=utf-8", b"use strict"),
    ]
    for path, content_type, marker in cases:
        status, headers, body, _ = http_request(app, "GET", path)
        assert status == 200, path
        assert headers["content-type"] == content_type, path
        assert marker in body, path

    status, headers, _, _ = http_request(app, "GET", "/static/favicon.svg")
    assert status == 200
    assert headers["content-type"].startswith("image/svg")


@pytest.mark.parametrize(
    "path", ["/static/../web.py", "/static/%2e%2e/web.py", "/static/missing.js"]
)
def test_handler_rejects_traversal_and_missing_assets(path):
    app, _ = make_app()
    status, _, body, _ = http_request(app, "GET", path)
    assert status == 404
    assert b"import argparse" not in body


def test_handler_returns_json_404_for_unknown_api_paths():
    app, _ = make_app()
    status, _, body, _ = http_request(app, "GET", "/api/unknown")
    assert status == 404
    assert json.loads(body) == {"error": "Not found."}

    status, _, body, _ = post_json(app, "/api/unknown", {})
    assert status == 404
    assert json.loads(body) == {"error": "Not found."}

    status, _, body, _ = http_request(app, "DELETE", "/api/unknown")
    assert status == 404
    assert json.loads(body) == {"error": "Not found."}


def test_handler_completes_a_conversation_lifecycle():
    app, _ = make_app()
    status, _, body, _ = post_json(app, "/api/sessions", {"question": "What is attention?"})
    assert status == 201
    created = json.loads(body)["session"]
    assert created["turn_count"] == 1

    status, _, body, _ = http_request(app, "GET", f"/api/sessions/{created['id']}")
    assert status == 200
    assert json.loads(body)["session"]["question"] == "What is attention?"

    status, _, body, _ = post_json(
        app, f"/api/sessions/{created['id']}/messages", {"message": "Why does it work?"}
    )
    assert status == 200
    session = json.loads(body)["session"]
    assert session["turn_count"] == 2
    assert json.loads(body)["turn"]["claims"] == ["Attention is a mechanism [1]."]

    status, _, body, _ = http_request(app, "DELETE", f"/api/sessions/{created['id']}")
    assert status == 200
    assert json.loads(body) == {"deleted": True}

    status, _, body, _ = http_request(app, "GET", f"/api/sessions/{created['id']}")
    assert status == 404
    assert "no longer available" in json.loads(body)["error"]


def test_handler_rejects_empty_question_and_unknown_follow_up():
    app, _ = make_app()
    status, _, body, _ = post_json(app, "/api/sessions", {"question": "  "})
    assert status == 400
    assert "question" in json.loads(body)["error"].lower()

    status, _, body, _ = post_json(
        app, "/api/sessions/missing/messages", {"message": "Why?"}
    )
    assert status == 404


def test_handler_rejects_malformed_and_non_object_json():
    app, _ = make_app()
    body = b"{not json"
    status, _, payload, _ = http_request(
        app, "POST", "/api/sessions", body=body, headers={"Content-Length": str(len(body))}
    )
    assert status == 400
    assert json.loads(payload)["error"] == "Invalid JSON body."

    body = b"[]"
    status, _, payload, _ = http_request(
        app, "POST", "/api/sessions", body=body, headers={"Content-Length": str(len(body))}
    )
    assert status == 400
    assert json.loads(payload)["error"] == "JSON body must be an object."


def test_handler_rejects_oversized_body_and_closes_connection():
    app, _ = make_app()
    status, _, body, handler = http_request(
        app,
        "POST",
        "/api/sessions",
        headers={"Content-Length": str(MAX_BODY_BYTES + 1)},
    )
    assert status == 400
    assert "too large" in json.loads(body)["error"].lower()
    assert handler.close_connection is True


def test_handler_rejects_invalid_content_length_and_closes_connection():
    app, _ = make_app()
    status, _, body, handler = http_request(
        app, "POST", "/api/sessions", headers={"Content-Length": "not-a-number"}
    )
    assert status == 400
    assert json.loads(body)["error"] == "Invalid Content-Length."
    assert handler.close_connection is True
