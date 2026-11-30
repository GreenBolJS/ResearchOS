import json

import pytest
import requests

from researchos import main as cli
from researchos.agents.research_agent import AnswerTurn, ResearchSession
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


def test_main_download_fetches_pdfs_only(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper()]
    )
    monkeypatch.setattr(cli, "download_pdf", lambda paper: tmp_path / "a.pdf")

    def extract_must_not_run(pdf_path):
        raise AssertionError("extract should not be called")

    monkeypatch.setattr(cli, "extract_text_to_file", extract_must_not_run)
    assert cli.main(["attention", "--download"]) == 0
    assert "a.pdf" in capsys.readouterr().out


def test_main_extract_downloads_then_extracts(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper()]
    )
    monkeypatch.setattr(cli, "download_pdf", lambda paper: tmp_path / "a.pdf")
    monkeypatch.setattr(
        cli, "extract_text_to_file", lambda pdf_path: tmp_path / "a.txt"
    )
    assert cli.main(["attention", "--extract"]) == 0
    output = capsys.readouterr().out
    assert "a.pdf" in output
    assert "a.txt" in output


def test_main_continues_after_a_failed_download(monkeypatch, capsys, tmp_path):
    papers = [make_paper(), make_paper()]
    monkeypatch.setattr(cli, "search_arxiv", lambda query, max_results, sort: papers)
    calls = []

    def flaky_download(paper):
        calls.append(paper)
        if len(calls) == 1:
            raise requests.ConnectionError("network down")
        return tmp_path / "b.pdf"

    monkeypatch.setattr(cli, "download_pdf", flaky_download)
    assert cli.main(["attention", "--download"]) == 1
    assert len(calls) == 2
    assert "network down" in capsys.readouterr().err


def test_main_summarize_prints_summary(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper()]
    )
    monkeypatch.setattr(
        cli, "summarize_paper", lambda paper, api_key, model: "A short summary."
    )
    assert cli.main(["attention", "--summarize"]) == 0
    assert "A short summary." in capsys.readouterr().out


def test_main_summarize_requires_credentials(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "")
    monkeypatch.setattr(cli, "GROQ_MODEL", "")
    assert cli.main(["attention", "--summarize"]) == 1
    assert "GROQ_API_KEY" in capsys.readouterr().err


def test_main_continues_after_a_failed_summary(monkeypatch, capsys):
    from researchos.llm.groq_client import LLMError

    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        cli, "search_arxiv", lambda query, max_results, sort: [make_paper(), make_paper()]
    )
    calls = []

    def flaky_summary(paper, api_key, model):
        calls.append(paper)
        if len(calls) == 1:
            raise LLMError("rate limited")
        return "Second summary."

    monkeypatch.setattr(cli, "summarize_paper", flaky_summary)
    assert cli.main(["attention", "--summarize"]) == 1
    captured = capsys.readouterr()
    assert len(calls) == 2
    assert "rate limited" in captured.err
    assert "Second summary." in captured.out


def test_main_ask_prints_answer_and_sources(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        cli, "research", lambda question, api_key, model, show_evidence, full_text: ("Answer [1].", [make_paper()])
    )
    assert cli.main(["--ask", "what is attention?"]) == 0
    output = capsys.readouterr().out
    assert "Answer [1]." in output
    assert "Sources:" in output
    assert "http://arxiv.org/abs/1706.03762v7" in output


def test_main_ask_requires_credentials(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "")
    monkeypatch.setattr(cli, "GROQ_MODEL", "")
    assert cli.main(["--ask", "what is attention?"]) == 1
    assert "GROQ_API_KEY" in capsys.readouterr().err


def test_main_ask_numbers_sources_in_order(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    papers = [make_paper(), Paper("Other Paper", ["X"], "abs", "http://arxiv.org/abs/9v1")]
    monkeypatch.setattr(
        cli, "research", lambda question, api_key, model, show_evidence, full_text: ("A [1]. B [2].", papers)
    )
    assert cli.main(["--ask", "anything"]) == 0
    output = capsys.readouterr().out
    assert "[1] Attention Is All You Need" in output
    assert "[2] Other Paper" in output


def test_main_ask_without_sources_prints_no_source_list(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        cli, "research", lambda question, api_key, model, show_evidence, full_text: ("Nothing found.", [])
    )
    assert cli.main(["--ask", "anything"]) == 0
    output = capsys.readouterr().out
    assert "Nothing found." in output
    assert "Sources:" not in output


def test_main_ask_passes_show_evidence_flag(monkeypatch):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    seen = {}

    def fake_research(question, api_key, model, show_evidence, full_text):
        seen["show_evidence"] = show_evidence
        return "Nothing.", []

    monkeypatch.setattr(cli, "research", fake_research)
    assert cli.main(["--ask", "q", "--show-evidence"]) == 0
    assert seen["show_evidence"] is True


def test_main_ask_passes_full_text_flag(monkeypatch):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    seen = {}

    def fake_research(question, api_key, model, show_evidence, full_text):
        seen["full_text"] = full_text
        return "Nothing.", []

    monkeypatch.setattr(cli, "research", fake_research)
    assert cli.main(["--ask", "q", "--full-text"]) == 0
    assert seen["full_text"] is True


def test_main_ask_passes_log_path(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    log_path = tmp_path / "run.json"
    seen = {}

    def fake_research(
        question, api_key, model, show_evidence, full_text, log_path=None
    ):
        seen["log_path"] = log_path
        return "Nothing.", []

    monkeypatch.setattr(cli, "research", fake_research)
    monkeypatch.setattr(cli, "default_run_path", lambda question: log_path)
    assert cli.main(["--ask", "q", "--log"]) == 0
    assert seen["log_path"] == log_path
    assert "Run log:" in capsys.readouterr().err


def test_main_follow_up_answers_using_loaded_session(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    paper = make_paper()
    session = ResearchSession("initial", ["q"], [paper], {})
    first = AnswerTurn(
        "initial",
        answer="Initial [1].",
        final_answer="Initial [1].",
        cited=[paper],
    )
    second = AnswerTurn(
        "more?",
        answer="More [1].",
        final_answer="More [1].",
        cited=[paper],
    )
    monkeypatch.setattr(
        cli, "research_session", lambda *args, **kwargs: (first, session)
    )
    seen = []

    def fake_answer(session_arg, question, api_key, model, show_evidence=False):
        seen.append((question, show_evidence))
        return second

    monkeypatch.setattr(cli, "answer_question", fake_answer)
    answers = iter(["more?", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

    assert cli.main(["--ask", "initial", "--follow-up", "--show-evidence"]) == 0

    output = capsys.readouterr().out
    assert "Initial [1]." in output
    assert "More [1]." in output
    assert output.count("Sources:") == 2
    assert seen == [("more?", True)]


def test_main_follow_up_requires_ask():
    with pytest.raises(SystemExit):
        cli.main(["attention", "--follow-up"])


def test_main_follow_up_writes_one_log_per_turn(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    paper = make_paper()
    uncited = Paper("Uncited Paper", ["Y"], "abs", "http://arxiv.org/abs/9v1")
    session = ResearchSession("initial", ["q1", "q2"], [paper, uncited], {})
    first = AnswerTurn("initial", final_answer="Initial [1].", cited=[paper])
    second = AnswerTurn(
        "more",
        answer="More [1].",
        final_answer="More [1].",
        cited=[paper],
    )
    monkeypatch.setattr(
        cli, "research_session", lambda *args, **kwargs: (first, session)
    )
    monkeypatch.setattr(cli, "answer_question", lambda *args, **kwargs: second)
    monkeypatch.setattr(
        cli, "default_run_path", lambda question: tmp_path / f"{question}.json"
    )
    answers = iter(["more", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

    assert cli.main(["--ask", "initial", "--follow-up", "--log"]) == 0

    data = json.loads((tmp_path / "more.json").read_text())
    assert data["question"] == "more"
    assert data["final_answer"] == "More [1]."
    # Session-wide fields are intentional: no retrieval happens for a follow-up.
    assert data["queries"] == ["q1", "q2"]
    assert [paper["title"] for paper in data["papers"]] == [
        "Attention Is All You Need",
        "Uncited Paper",
    ]
    # Cited papers and verdicts are turn-specific.
    assert [paper["title"] for paper in data["cited"]] == ["Attention Is All You Need"]
    assert data["model"] == "model"
    assert data["package_version"]
    assert data["unchecked_claims"] == []


def follow_up_session() -> ResearchSession:
    return ResearchSession("initial", ["q"], [make_paper()], {})


def test_follow_up_loop_continues_after_an_llm_error(monkeypatch, capsys):
    from researchos.llm.groq_client import LLMError

    calls = []

    def flaky_answer(session, question, api_key, model, show_evidence=False):
        calls.append(question)
        if len(calls) == 1:
            raise LLMError("rate limited")
        return AnswerTurn(question, final_answer="Second answer [1].", cited=[make_paper()])

    monkeypatch.setattr(cli, "answer_question", flaky_answer)
    answers = iter(["first", "second", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

    assert cli.follow_up_loop(follow_up_session()) == 0

    captured = capsys.readouterr()
    assert calls == ["first", "second"]
    assert "rate limited" in captured.err
    assert "Second answer [1]." in captured.out


def test_follow_up_loop_exits_on_eof(monkeypatch):
    def raise_eof(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", raise_eof)
    assert cli.follow_up_loop(follow_up_session()) == 0


def test_follow_up_loop_exits_on_ctrl_c_at_the_prompt(monkeypatch):
    def raise_interrupt(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", raise_interrupt)
    assert cli.follow_up_loop(follow_up_session()) == 0


def test_follow_up_loop_exits_on_ctrl_c_during_an_answer(monkeypatch):
    def raise_interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "answer_question", raise_interrupt)
    monkeypatch.setattr("builtins.input", lambda prompt="": "a question")
    assert cli.follow_up_loop(follow_up_session()) == 0


def test_follow_up_loop_exits_on_exit_keyword(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "answer_question", lambda *a, **k: calls.append(1))
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli.follow_up_loop(follow_up_session()) == 0
    assert calls == []


def test_main_follow_up_without_ask_exits_with_code_two():
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["attention", "--follow-up"])
    assert excinfo.value.code == 2


def test_main_follow_up_with_no_papers_skips_the_prompt(monkeypatch, capsys):
    monkeypatch.setattr(cli, "GROQ_API_KEY", "key")
    monkeypatch.setattr(cli, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        cli,
        "research_session",
        lambda *args, **kwargs: (AnswerTurn("q", final_answer="No papers."), ResearchSession("q")),
    )

    def must_not_prompt(prompt=""):
        raise AssertionError("follow-up prompt should not run without papers")

    monkeypatch.setattr("builtins.input", must_not_prompt)

    assert cli.main(["--ask", "q", "--follow-up"]) == 0
    assert "No papers." in capsys.readouterr().out
