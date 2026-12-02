"""Local web UI and JSON API for multi-turn research sessions.

The server is intentionally small and dependency-free: ``http.server`` serves a
vanilla HTML/CSS/JS frontend and delegates research work to the same
``ResearchSession`` pipeline the CLI uses. It is single-user, in-memory, and binds
to localhost by default.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import secrets
import sys
import threading
import webbrowser
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests

from researchos.agents.citations import extract_claims, summarize_verdicts
from researchos.agents.research_agent import (
    AnswerTurn,
    ResearchSession,
    answer_question,
    research_session,
)
from researchos.config import GROQ_API_KEY, GROQ_MODEL
from researchos.ingestion.arxiv_client import ArxivBlockedError
from researchos.llm.groq_client import LLMError
from researchos.models import Paper

WEB_ROOT = Path(__file__).resolve().parent / "webui"
MAX_BODY_BYTES = 64 * 1024
MAX_SESSIONS = 25
SESSION_PATH = re.compile(r"/api/sessions/([A-Za-z0-9_-]+)")
MESSAGE_PATH = re.compile(r"/api/sessions/([A-Za-z0-9_-]+)/messages")


def paper_payload(paper: Paper) -> dict:
    """Serialize one paper for the browser."""
    return {
        "title": paper.title,
        "authors": list(paper.authors),
        "abstract": paper.abstract,
        "url": paper.url,
    }


def _result_payload(result) -> dict:
    return {
        "verdict": result.verdict,
        "reason": result.reason,
        "evidence": [
            {"source": number, "quote": quote} for number, quote in result.evidence
        ],
        "rejected": [
            {"source": number, "quote": quote} for number, quote in result.rejected
        ],
    }


def turn_payload(turn: AnswerTurn) -> dict:
    """Serialize one answer turn, including its citation-check results.

    ``claims`` lists the answer's cited lines in checker order, so a client can
    pair each verdict with the claim it describes. It comes from the raw answer
    because verdict notes are appended to ``final_answer``.
    """
    answer = turn.final_answer or turn.answer
    claims = extract_claims(turn.answer or answer)
    return {
        "question": turn.question,
        "answer": answer,
        "raw_answer": turn.answer,
        "claims": claims,
        "cited": [paper_payload(paper) for paper in turn.cited],
        "verdict_summary": summarize_verdicts(len(claims), turn.results),
        "verdicts": {
            str(number): _result_payload(result)
            for number, result in sorted(turn.results.items())
        },
        "unchecked_claims": [
            {"number": number, "claim": claim}
            for number, claim in turn.unchecked_claims
        ],
    }


@dataclass
class Conversation:
    """One web conversation: a research session plus every answer turn."""

    id: str
    session: ResearchSession
    full_text: bool = False
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    turns: list[AnswerTurn] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


def session_payload(conversation: Conversation) -> dict:
    """Serialize a conversation for the browser."""
    session = conversation.session
    return {
        "id": conversation.id,
        "question": session.question,
        "queries": list(session.queries),
        "papers": [paper_payload(paper) for paper in session.papers],
        "paper_count": len(session.papers),
        "full_text": conversation.full_text,
        "created_at": conversation.created_at,
        "turn_count": len(conversation.turns),
        "turns": [turn_payload(turn) for turn in conversation.turns],
    }


class SessionStore:
    """Small bounded store of in-memory conversations."""

    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self.max_sessions = max_sessions
        self._sessions: OrderedDict[str, Conversation] = OrderedDict()
        self._lock = threading.RLock()

    def create(self, session: ResearchSession, full_text: bool) -> Conversation:
        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                self._sessions.popitem(last=False)
            conversation = Conversation(
                id=secrets.token_urlsafe(12), session=session, full_text=full_text
            )
            self._sessions[conversation.id] = conversation
            return conversation

    def get(self, session_id: str) -> Conversation | None:
        with self._lock:
            return self._sessions.get(session_id)

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)


class WebApp:
    """Transport-independent API used by the HTTP handler and unit tests."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        start=research_session,
        answer=answer_question,
        store: SessionStore | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self._start = start
        self._answer = answer
        self.store = store or SessionStore()
        # One pipeline at a time keeps arXiv/Groq pacing predictable for a local user.
        self._work_lock = threading.Lock()

    def health(self) -> dict:
        return {
            "status": "ok",
            "groq_configured": bool(self.api_key and self.model),
            "model": self.model or None,
            "sessions": self.store.count(),
        }

    def _credentials_error(self) -> tuple[int, dict] | None:
        if self.api_key and self.model:
            return None
        return 503, {
            "error": (
                "Set GROQ_API_KEY and GROQ_MODEL in your .env file, then restart "
                "the web server."
            )
        }

    def create_session(self, payload: dict) -> tuple[int, dict]:
        question = str(payload.get("question", "")).strip()
        if not question:
            return 400, {"error": "Ask a research question first."}
        credentials_error = self._credentials_error()
        if credentials_error:
            return credentials_error

        full_text = bool(payload.get("full_text", False))
        show_evidence = bool(payload.get("show_evidence", True))
        try:
            with self._work_lock:
                turn, session = self._start(
                    question,
                    self.api_key,
                    self.model,
                    show_evidence=show_evidence,
                    full_text=full_text,
                )
        except ArxivBlockedError:
            return 503, {
                "error": (
                    "arXiv blocked this network with HTTP 403. Wait for the block "
                    "to clear or switch networks, then try again."
                )
            }
        except requests.RequestException as error:
            return 502, {"error": f"Could not reach arXiv ({error})"}
        except LLMError as error:
            return 502, {"error": str(error)}
        except (OSError, ValueError) as error:
            return 400, {"error": str(error)}

        conversation = self.store.create(session, full_text)
        conversation.turns.append(turn)
        return 201, {"session": session_payload(conversation)}

    def add_message(self, session_id: str, payload: dict) -> tuple[int, dict]:
        message = str(payload.get("message", "")).strip()
        if not message:
            return 400, {"error": "Type a follow-up question first."}
        conversation = self.store.get(session_id)
        if conversation is None:
            return 404, {"error": "This conversation is no longer available."}
        credentials_error = self._credentials_error()
        if credentials_error:
            return credentials_error

        show_evidence = bool(payload.get("show_evidence", True))
        with conversation.lock:
            try:
                with self._work_lock:
                    turn = self._answer(
                        conversation.session,
                        message,
                        self.api_key,
                        self.model,
                        show_evidence=show_evidence,
                    )
            except ArxivBlockedError:
                return 503, {
                    "error": (
                        "arXiv blocked this network with HTTP 403. Wait for the "
                        "block to clear or switch networks, then try again."
                    )
                }
            except requests.RequestException as error:
                return 502, {"error": f"Could not reach arXiv ({error})"}
            except LLMError as error:
                return 502, {"error": str(error)}
            except (OSError, ValueError) as error:
                return 400, {"error": str(error)}
            conversation.turns.append(turn)
        return 200, {
            "session": session_payload(conversation),
            "turn": turn_payload(turn),
        }

    def get_session(self, session_id: str) -> tuple[int, dict]:
        conversation = self.store.get(session_id)
        if conversation is None:
            return 404, {"error": "This conversation is no longer available."}
        return 200, {"session": session_payload(conversation)}

    def delete_session(self, session_id: str) -> tuple[int, dict]:
        if not self.store.delete(session_id):
            return 404, {"error": "This conversation is no longer available."}
        return 200, {"deleted": True}


class ResearchHandler(BaseHTTPRequestHandler):
    """HTTP adapter for :class:`WebApp` and the packaged static assets."""

    app: WebApp
    server_version = "ResearchOS/0.1"
    protocol_version = "HTTP/1.1"

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        raw_length = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError as error:
            # Without a trusted length the remaining bytes cannot be framed, so
            # the connection must not be reused for another request.
            self.close_connection = True
            raise ValueError("Invalid Content-Length.") from error
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            # The oversized body is deliberately left unread; close so the next
            # request cannot be parsed from leftover body bytes.
            self.close_connection = True
            raise ValueError("Request body is too large.")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Invalid JSON body.") from error
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object.")
        return payload

    def _serve_static(self, path: str) -> None:
        if path in {"/", "/index.html"}:
            relative = "index.html"
        elif path.startswith("/static/"):
            relative = path.lstrip("/")
        else:
            self.send_error(404)
            return
        candidate = (WEB_ROOT / relative).resolve()
        root = WEB_ROOT.resolve()
        if candidate != root and root not in candidate.parents:
            self.send_error(404)
            return
        if not candidate.is_file():
            self.send_error(404)
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        if candidate.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif candidate.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif candidate.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        try:
            if path == "/api/health":
                self._send_json(200, self.app.health())
                return
            match = SESSION_PATH.fullmatch(path)
            if match:
                status, payload = self.app.get_session(match.group(1))
                self._send_json(status, payload)
                return
            if path.startswith("/api/"):
                self._send_json(404, {"error": "Not found."})
                return
            self._serve_static(path)
        except Exception as error:  # keep the local server alive on a bad request
            print(f"Web request failed: {error}", file=sys.stderr)
            self._send_json(500, {"error": "Unexpected server error."})

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
            return
        try:
            if path == "/api/sessions":
                status, body = self.app.create_session(payload)
            else:
                match = MESSAGE_PATH.fullmatch(path)
                if not match:
                    self._send_json(404, {"error": "Not found."})
                    return
                status, body = self.app.add_message(match.group(1), payload)
        except Exception as error:
            print(f"Web request failed: {error}", file=sys.stderr)
            status, body = 500, {"error": "Unexpected server error."}
        self._send_json(status, body)

    def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        match = SESSION_PATH.fullmatch(path)
        if not match:
            self._send_json(404, {"error": "Not found."})
            return
        status, payload = self.app.delete_session(match.group(1))
        self._send_json(status, payload)

    def log_message(self, format: str, *args) -> None:
        print(f"[web] {self.address_string()} - {format % args}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="researchos-web",
        description="Run the local ResearchOS web interface.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="interface to bind (default: 127.0.0.1; do not expose without auth)",
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="port to listen on (default: 8000)"
    )
    parser.add_argument(
        "--open", action="store_true", help="open the web interface in a browser"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = WebApp(GROQ_API_KEY, GROQ_MODEL)
    handler = type("ResearchOSHandler", (ResearchHandler,), {"app": app})
    server = ThreadingHTTPServer((args.host, args.port), handler)
    host, port = server.server_address[:2]
    display_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    url = f"http://{display_host}:{port}/"
    print(f"ResearchOS web UI: {url}", file=sys.stderr)
    if not app.health()["groq_configured"]:
        print(
            "Warning: GROQ_API_KEY and GROQ_MODEL are not set; questions will "
            "fail until .env is configured.",
            file=sys.stderr,
        )
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping web UI.", file=sys.stderr)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
