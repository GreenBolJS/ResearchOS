from researchos.agents import research_agent
from researchos.agents.research_agent import generate_queries, research
from researchos.models import Paper

PAPER_A = Paper("Paper A", ["Ann"], "Abstract A.", "http://arxiv.org/abs/1v1")
PAPER_B = Paper("Paper B", ["Bob"], "Abstract B.", "http://arxiv.org/abs/2v1")
PAPER_C = Paper("Paper C", ["Cy"], "Abstract C.", "http://arxiv.org/abs/3v1")


def test_generate_queries_cleans_dedupes_and_limits(monkeypatch):
    reply = '- graph networks\n2. "graph networks"\n3) 3D pooling\n* gnn\n* extra'
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == ["graph networks", "3D pooling", "gnn"]


def test_generate_queries_falls_back_to_question(monkeypatch):
    monkeypatch.setattr(research_agent, "complete", lambda *args: "   \n")
    assert generate_queries("my question", "k", "m") == ["my question"]


def test_research_gathers_dedupes_and_cites(monkeypatch):
    llm_calls = []

    def fake_complete(system, user, api_key, model):
        llm_calls.append((system, user))
        if system == research_agent.QUERY_SYSTEM_PROMPT:
            return "- query one\n- query two"
        return "Answer [1][2]."

    searched = []

    def fake_search(query, max_results):
        searched.append(query)
        return [PAPER_A, PAPER_B] if query == "query one" else [PAPER_B, PAPER_C]

    monkeypatch.setattr(research_agent, "complete", fake_complete)
    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    answer, papers = research("question?", "k", "m", delay=0)

    assert searched == ["query one", "query two"]
    assert papers == [PAPER_A, PAPER_B, PAPER_C]
    assert answer == "Answer [1][2]."
    answer_prompt = llm_calls[1][1]
    assert "Question: question?" in answer_prompt
    assert "[3] Paper C" in answer_prompt


def test_research_with_no_papers_skips_answer_call(monkeypatch):
    calls = []

    def fake_complete(system, user, api_key, model):
        calls.append(system)
        return "- anything"

    monkeypatch.setattr(research_agent, "complete", fake_complete)
    monkeypatch.setattr(research_agent, "search_arxiv", lambda query, max_results: [])

    answer, papers = research("q", "k", "m", delay=0)
    assert papers == []
    assert answer == research_agent.NO_PAPERS_MESSAGE
    assert len(calls) == 1
