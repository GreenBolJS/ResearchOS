import json

import pytest
import requests

from researchos import __version__
from researchos.agents import research_agent
from researchos.agents.research_agent import generate_queries, research
from researchos.llm.groq_client import LLMError
from researchos.models import Paper
from researchos.processing import hybrid

PAPER_A = Paper("Paper A", ["Ann"], "Residual connections preserve feature diversity in deep graph networks.", "http://arxiv.org/abs/1v1")
PAPER_B = Paper("Paper B", ["Bob"], "Abstract B.", "http://arxiv.org/abs/2v1")
PAPER_C = Paper("Paper C", ["Cy"], "Gradient regularization reduces smoothing while improving stability.", "http://arxiv.org/abs/3v1")

QUOTE_C = "gradient regularization reduces smoothing while improving stability"
QUOTE_A = "residual connections preserve feature diversity in deep graph networks"


class KeywordEmbedder:
    """Deterministic stand-in for sentence-transformers: counts known words."""

    def __init__(self, vocabulary):
        self.vocabulary = tuple(vocabulary)

    def encode(self, texts):
        return [
            [float(text.lower().count(word)) for word in self.vocabulary]
            for text in texts
        ]


@pytest.fixture(autouse=True)
def offline_embedder(monkeypatch):
    """Never load a real model in the suite; rank on a tiny vocabulary."""
    monkeypatch.setattr(
        hybrid,
        "default_embedder",
        lambda: KeywordEmbedder(
            ["graph", "residual", "smoothing", "oversmoothing", "deep", "pathway"]
        ),
    )


def install_fakes(monkeypatch, answer, check_reply="", check_error=None):
    """Fake the LLM and arXiv. Returns a list recording every LLM call."""
    calls = []

    def fake_complete(system, user, api_key, model):
        calls.append((system, user))
        if system == research_agent.QUERY_SYSTEM_PROMPT:
            return "- query one\n- query two"
        if system == research_agent.ANSWER_SYSTEM_PROMPT:
            return answer
        if check_error:
            raise check_error
        return check_reply

    def fake_search(query, max_results, match):
        return [PAPER_A, PAPER_B] if query == "query one" else [PAPER_B, PAPER_C]

    monkeypatch.setattr(research_agent, "complete", fake_complete)
    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)
    return calls


def test_generate_queries_cleans_dedupes_and_limits(monkeypatch):
    reply = '- graph networks\n2. "graph networks"\n3) 3D pooling\n* gnn\n* extra'
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == [
        "graph networks",
        "3D pooling",
        "gnn",
        "extra",
    ]


def test_generate_queries_dedupes_singular_and_plural_spellings(monkeypatch):
    reply = "graph neural network over-smoothing\ngraph neural networks over-smoothing"
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == ["graph neural network over-smoothing"]


def test_generate_queries_keeps_more_title_queries_for_multi_paper_questions(
    monkeypatch,
):
    reply = "\n".join(
        [
            'ti:"Graph Attention Networks"',
            'ti:"Semi-Supervised Classification with Graph Convolutional Networks"',
            'ti:"GraphSAGE: Inductive Representation Learning on Large Graphs"',
            'ti:"How Powerful are Graph Neural Networks?"',
            "graph neural network architectures",
        ]
    )
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert len(generate_queries("What are the main GNN architectures?", "k", "m")) == 5


def test_generate_queries_falls_back_to_question(monkeypatch):
    monkeypatch.setattr(research_agent, "complete", lambda *args: "   \n")
    assert generate_queries("my question", "k", "m") == ["my question"]


def test_generate_queries_rejects_a_chat_reply(monkeypatch):
    reply = (
        "Hello! How can I help you today? If you have a research topic or "
        "question you'd like search phrases for, just let me know the details."
    )
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("Hi", "k", "m") == ["Hi"]


def test_generate_queries_drops_chat_and_questions_but_keeps_phrases(monkeypatch):
    reply = "\n".join(
        [
            "Sure, here are five search phrases:",
            "What is over-smoothing?",
            "graph neural networks over-smoothing",
            "one two three four five six seven eight nine ten eleven",
            "residual connections preserve feature diversity",
        ]
    )
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == [
        "graph neural networks over-smoothing",
        "residual connections preserve feature diversity",
    ]


def test_generate_queries_allows_long_complete_titles(monkeypatch):
    title = (
        'ti:"Semi-Supervised Classification with Graph Convolutional Networks"'
    )
    monkeypatch.setattr(research_agent, "complete", lambda *args: title)
    assert generate_queries("q", "k", "m") == [title]


def test_generate_queries_preserves_field_quotes(monkeypatch):
    reply = 'ti:"attention is all you need"\n"plain query"'
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == [
        'ti:"attention is all you need"',
        "plain query",
    ]


def test_generate_queries_keeps_a_complete_title_intact(monkeypatch):
    reply = (
        'ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"\n'
        "knowledge-intensive language models retrieval"
    )
    monkeypatch.setattr(research_agent, "complete", lambda *args: reply)
    assert generate_queries("q", "k", "m") == [
        'ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"',
        "knowledge-intensive language models retrieval",
    ]


def test_query_prompt_demands_a_complete_title_with_a_distinctive_term():
    # The RAG question only retrieved its expected paper once the planner sent
    # the full title instead of the partial one, so the prompt must keep saying so.
    prompt = research_agent.QUERY_SYSTEM_PROMPT
    assert "complete title" in prompt
    assert "distinctive" in prompt
    assert 'ti:"the complete paper title"' in prompt
    assert "several papers" in prompt
    assert "up to three" in prompt
    # No evaluation-set topic may be used as a prompt example: that leaks an
    # answer into the questions the generated-query evaluation scores.
    for term in (
        "attention is all you need",
        "retrieval-augmented generation",
        "over-smoothing",
        "graph neural",
        "transformer",
        "diffusion model",
        "generative adversarial",
        "chain-of-thought",
        "batch normalization",
        "whisper",
        "lora",
        "clip",
        "bert",
        "gpt-3",
    ):
        assert term not in prompt.lower()


def test_relax_query_strips_fields_and_question_words():
    assert research_agent.relax_query(
        'ti:"An Image is Worth 16x16 Pixels"'
    ) == "image worth 16x16 pixels"


def test_gather_papers_recovers_an_empty_title_query(monkeypatch, capsys):
    calls = []

    def fake_search(query, max_results, match):
        calls.append((query, match))
        return [] if query.startswith("ti:") else [PAPER_A]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(
        ['ti:"An Image is Worth 16x16 Pixels"'], 4, 0
    )

    assert papers == [PAPER_A]
    assert [match for _, match in calls] == ["all_words", "any_words"]
    assert "retrying relaxed" in capsys.readouterr().err


def test_gather_papers_recovers_an_empty_plain_query(monkeypatch, capsys):
    calls = []

    def fake_search(query, max_results, match):
        calls.append((query, match))
        return [] if match == "all_words" else [PAPER_A]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(["rare exact phrase"], 4, 0)

    assert papers == [PAPER_A]
    assert [match for _, match in calls] == ["all_words", "any_words"]
    assert "retrying relaxed" in capsys.readouterr().err


def test_gather_papers_replaces_a_near_miss_title_with_relaxed_results(
    monkeypatch, capsys
):
    unrelated = Paper(
        "Unrelated Nets Paper",
        ["Ann"],
        "Nothing about generative models.",
        "http://arxiv.org/abs/9v1",
    )
    calls = []

    def fake_search(query, max_results, match):
        calls.append((query, match))
        return [unrelated] if match == "all_words" else [PAPER_A]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(
        ['ti:"Generative Adversarial Nets"'], 4, 0
    )

    assert papers == [PAPER_A]
    assert len(calls) == 2
    assert "retrying relaxed" in capsys.readouterr().err


def test_gather_papers_trusts_a_strong_title_match(monkeypatch):
    exact = Paper(
        "Graph Attention Networks",
        ["Ann"],
        "Graph attention.",
        "http://arxiv.org/abs/1710.10903v1",
    )
    calls = []

    def fake_search(query, max_results, match):
        calls.append((query, match))
        return [exact]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(['ti:"Graph Attention Networks"'], 4, 0)

    assert papers == [exact]
    assert [match for _, match in calls] == ["all_words"]


def test_gather_papers_continues_after_a_transient_failure(monkeypatch, capsys):
    def fake_search(query, max_results, match):
        if query == "slow query":
            raise requests.Timeout("read timed out")
        return [PAPER_A]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(["slow query", "good query"], 4, 0)

    assert papers == [PAPER_A]
    err = capsys.readouterr().err
    assert "search failed for 'slow query'" in err
    assert "continuing" in err


def test_gather_papers_reraises_when_every_query_times_out(monkeypatch, capsys):
    def fake_search(query, max_results, match):
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    with pytest.raises(requests.Timeout):
        research_agent.gather_papers(["one", "two"], 4, 0)

    assert "continuing" in capsys.readouterr().err


def test_search_one_query_keeps_first_results_when_relaxed_search_times_out(
    monkeypatch, capsys
):
    unrelated = Paper(
        "Unrelated Nets Paper",
        ["Ann"],
        "Nothing about generative models.",
        "http://arxiv.org/abs/9v1",
    )
    calls = []

    def fake_search(query, max_results, match):
        calls.append(match)
        if match == "any_words":
            raise requests.Timeout("read timed out")
        return [unrelated]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(
        ['ti:"Generative Adversarial Nets"'], 4, 0
    )

    assert papers == [unrelated]
    assert calls == ["all_words", "any_words"]
    assert "relaxed search failed" in capsys.readouterr().err


def test_plain_text_strips_bold_and_italic():
    text = "1. **Restrict steps** - a *finite* number [1]."
    assert research_agent.plain_text(text) == "1. Restrict steps - a finite number [1]."


def test_plain_text_leaves_citations_and_bullets_alone():
    text = "* first item\n* second item [1][2]"
    assert research_agent.plain_text(text) == text


def test_research_verifies_each_citation_separately(monkeypatch, capsys):
    # After renumbering: [1] = Paper C, [2] = Paper A.
    answer = "Intro.\n1. First claim [3].\n2. Second claim [1][3]."
    reply = (
        f'1|SUPPORTED|BROAD|[1] "{QUOTE_C}"\n'
        f'2|SUPPORTED|BROAD|[2] "{QUOTE_A}"'  # no quote for [1]
    )
    calls = install_fakes(monkeypatch, answer, check_reply=reply)

    result, cited = research("question?", "k", "m", delay=0)

    assert cited == [PAPER_C, PAPER_A]
    lines = result.splitlines()
    assert lines[1] == "1. First claim [1]."
    assert lines[2].startswith("2. Second claim [2][1].")
    assert "no verified quote for [1]" in lines[2]

    check_prompt = [u for s, u in calls if s == research_agent.CHECK_SYSTEM_PROMPT][0]
    assert "[1] Paper C" in check_prompt
    assert "[2] Paper A" in check_prompt
    assert "Paper B" not in check_prompt
    assert "1 supported, 1 partial" in capsys.readouterr().err


def test_research_flags_fabricated_quote_as_unverified(monkeypatch):
    reply = '1|SUPPORTED|BROAD|[1] "a sentence that the abstract never contained"'
    install_fakes(monkeypatch, "Claim [1].", check_reply=reply)
    result, _ = research("q", "k", "m", delay=0)
    assert "could not verify" in result


def test_research_show_evidence_prints_verified_quote(monkeypatch):
    reply = f'1|SUPPORTED|BROAD|[1] "{QUOTE_A}"'
    install_fakes(monkeypatch, "Claim [1].", check_reply=reply)
    plain, _ = research("q", "k", "m", delay=0)
    shown, _ = research("q", "k", "m", delay=0, show_evidence=True)
    assert "evidence" not in plain
    assert f'evidence [1]: "{QUOTE_A}"' in shown


def test_research_with_no_papers_skips_answer_call(monkeypatch):
    calls = []

    def fake_complete(system, user, api_key, model):
        calls.append(system)
        return "- anything"

    monkeypatch.setattr(research_agent, "complete", fake_complete)
    monkeypatch.setattr(
        research_agent, "search_arxiv", lambda query, max_results, match: []
    )

    answer, papers = research("q", "k", "m", delay=0)
    assert papers == []
    assert answer == research_agent.NO_PAPERS_MESSAGE
    assert len(calls) == 1


def test_research_returns_plain_text_answer(monkeypatch):
    install_fakes(monkeypatch, "**Bold** claim [1].")
    answer, _ = research("q", "k", "m", delay=0)
    assert answer.startswith("Bold claim [1].")


def test_research_keeps_answer_when_check_fails(monkeypatch, capsys):
    install_fakes(monkeypatch, "Claim [1].", check_error=LLMError("rate limited"))
    answer, cited = research("q", "k", "m", delay=0)
    assert answer == "Claim [1]."
    assert cited == [PAPER_A]
    assert "citation check skipped" in capsys.readouterr().err


def test_research_without_citations_skips_check(monkeypatch):
    calls = install_fakes(monkeypatch, "No citations here.")
    answer, cited = research("q", "k", "m", delay=0)
    assert answer == "No citations here."
    assert cited == []
    assert len(calls) == 2  # plan + answer, no check


def test_research_warns_when_checker_reply_cannot_be_parsed(monkeypatch, capsys):
    install_fakes(monkeypatch, "Claim [1].", check_reply="I think these look fine.")
    research("q", "k", "m", delay=0)
    err = capsys.readouterr().err
    assert "could not parse" in err
    assert "I think these look fine." in err


def test_research_names_unchecked_claims_and_logs_them(monkeypatch, capsys, tmp_path):
    answer = "Intro.\n1. First claim [1].\n2. Second claim [2]."
    reply = f'1|SUPPORTED|[1] "{QUOTE_A}"'  # no judgement for claim 2
    install_fakes(monkeypatch, answer, check_reply=reply)
    log_path = tmp_path / "run.json"

    research("q", "k", "m", delay=0, log_path=log_path)

    err = capsys.readouterr().err
    assert "checker judged 1 of 2 claims" in err
    assert "unchecked: 2" in err

    data = json.loads(log_path.read_text())
    assert data["unchecked_claims"] == [
        {"number": 2, "claim": "2. Second claim [2]."}
    ]


SENTENCE = "the novel skip pathway halves oversmoothing error in deep graph networks"
FULL_TEXT = "Intro filler text. " + SENTENCE + " with residual connections. " + "filler " * 300


def test_research_full_text_adds_excerpts_and_verifies_quotes_from_them(monkeypatch):
    reply = f'1|SUPPORTED|[1] "{SENTENCE}"'
    calls = install_fakes(monkeypatch, "Claim [1].", check_reply=reply)
    monkeypatch.setattr(research_agent, "download_pdf", lambda paper: "fake.pdf")
    monkeypatch.setattr(research_agent, "extract_text", lambda path: FULL_TEXT)

    result, _ = research(
        "residual connections deep graph networks",
        "k", "m", delay=0, show_evidence=True, full_text=True,
    )

    answer_prompt = [u for s, u in calls if s == research_agent.ANSWER_SYSTEM_PROMPT][0]
    assert "Full-text excerpts:" in answer_prompt
    assert SENTENCE in answer_prompt
    assert f'evidence [1]: "{SENTENCE}"' in result


def test_research_full_text_failure_falls_back_to_abstracts(monkeypatch, capsys):
    install_fakes(monkeypatch, "Claim [1].", check_reply=f'1|SUPPORTED|[1] "{QUOTE_A}"')

    def failing_download(paper):
        raise OSError("offline")

    monkeypatch.setattr(research_agent, "download_pdf", failing_download)
    result, cited = research(
        "residual connections deep graph networks", "k", "m", delay=0, full_text=True
    )
    assert result == "Claim [1]."
    assert cited == [PAPER_A]
    assert "full text unavailable" in capsys.readouterr().err


def test_full_text_reads_the_top_five_papers(monkeypatch):
    papers = [
        Paper(
            f"Paper {number}",
            ["Ann"],
            f"graph smoothing abstract {number}",
            f"http://arxiv.org/abs/10{number}v1",
        )
        for number in range(6)
    ]
    downloaded = []
    monkeypatch.setattr(
        research_agent, "download_pdf", lambda paper: downloaded.append(paper) or "fake.pdf"
    )
    monkeypatch.setattr(research_agent, "extract_text", lambda path: FULL_TEXT)

    excerpts, scores = research_agent.load_excerpts(papers, "graph smoothing")

    assert len(downloaded) == research_agent.FULL_TEXT_PAPERS == 5
    assert excerpts and scores


def test_full_text_logs_per_chunk_bm25_dense_and_hybrid_scores(monkeypatch, tmp_path):
    install_fakes(monkeypatch, "Claim [1].", check_reply=f'1|SUPPORTED|[1] "{QUOTE_A}"')
    monkeypatch.setattr(research_agent, "download_pdf", lambda paper: "fake.pdf")
    monkeypatch.setattr(research_agent, "extract_text", lambda path: FULL_TEXT)
    log_path = tmp_path / "run.json"

    research(
        "residual connections deep graph networks",
        "k", "m", delay=0, full_text=True, log_path=log_path,
    )

    rows = json.loads(log_path.read_text())["passage_scores"]
    assert rows
    assert {"paper", "chunk", "section", "bm25", "dense", "score"} <= set(rows[0])
    assert all(0.0 <= row["bm25"] <= 1.0 for row in rows)
    assert all(0.0 <= row["dense"] <= 1.0 for row in rows)
    assert any(row["section"] == "other" for row in rows)


def test_research_writes_run_log(monkeypatch, tmp_path):
    reply = f'1|SUPPORTED|[1] "{QUOTE_A}"'
    install_fakes(monkeypatch, "Claim [1].", check_reply=reply)
    log_path = tmp_path / "run.json"

    research("q", "k", "m", delay=0, log_path=log_path)

    data = json.loads(log_path.read_text())
    assert data["question"] == "q"
    assert data["queries"] == ["query one", "query two"]
    assert [paper["title"] for paper in data["papers"]] == [
        "Paper A",
        "Paper B",
        "Paper C",
    ]
    assert [paper["title"] for paper in data["cited"]] == ["Paper A"]
    assert data["answer"] == "Claim [1]."
    assert data["final_answer"] == "Claim [1]."
    assert data["checker_reply"] == reply
    assert data["judgements"]["1"]["verdict"] == "SUPPORTED"
    assert data["results"]["1"]["verdict"] == "SUPPORTED"
    assert data["results"]["1"]["evidence"] == [[1, QUOTE_A]]
    assert data["started_at"]
    assert data["model"] == "m"
    assert data["package_version"] == __version__
    assert data["unchecked_claims"] == []


def test_research_logs_run_when_check_fails(monkeypatch, tmp_path):
    install_fakes(monkeypatch, "Claim [1].", check_error=LLMError("rate limited"))
    log_path = tmp_path / "run.json"

    research("q", "k", "m", delay=0, log_path=log_path)

    data = json.loads(log_path.read_text())
    assert data["question"] == "q"
    assert data["final_answer"] == "Claim [1]."
    assert data["checker_reply"] == ""
    assert data["results"] == {}


def test_follow_up_reuses_loaded_papers_and_adds_history(monkeypatch):
    calls = install_fakes(
        monkeypatch, "Claim [1].", check_reply=f'1|SUPPORTED|[1] "{QUOTE_A}"'
    )
    searches = []
    original_search = research_agent.search_arxiv

    def recording_search(query, max_results, match):
        searches.append(query)
        return original_search(query, max_results, match)

    monkeypatch.setattr(research_agent, "search_arxiv", recording_search)

    turn, session = research_agent.research_session("first question", "k", "m", delay=0)
    assert turn.final_answer == "Claim [1]."
    assert len(session.papers) == 3
    assert len(searches) == 2

    follow_up = research_agent.answer_question(session, "second question", "k", "m")

    assert follow_up.final_answer == "Claim [1]."
    assert len(searches) == 2  # follow-ups do not search arXiv again
    prompts = [
        user for system, user in calls if system == research_agent.ANSWER_SYSTEM_PROMPT
    ]
    assert "Earlier in this session" not in prompts[0]
    assert "Earlier in this session" in prompts[1]
    assert "Q: first question" in prompts[1]
    assert "A: Claim." in prompts[1]
    assert session.history == [
        ("first question", "Claim."),
        ("second question", "Claim."),
    ]


def test_answer_question_without_papers_returns_message():
    session = research_agent.ResearchSession("empty")
    turn = research_agent.answer_question(session, "anything", "k", "m")
    assert turn.final_answer == research_agent.NO_PAPERS_MESSAGE
    assert turn.cited == []


def test_follow_up_history_keeps_only_the_last_two_turns(monkeypatch):
    calls = install_fakes(
        monkeypatch, "Claim [1].", check_reply=f'1|SUPPORTED|[1] "{QUOTE_A}"'
    )
    _, session = research_agent.research_session("q0", "k", "m", delay=0)

    for question in ("q1", "q2", "q3"):
        research_agent.answer_question(session, question, "k", "m")

    prompts = [
        user for system, user in calls if system == research_agent.ANSWER_SYSTEM_PROMPT
    ]
    last_prompt = prompts[-1]
    assert "Q: q0" not in last_prompt
    assert "Q: q1" in last_prompt
    assert "Q: q2" in last_prompt
    assert "Q: q3" not in last_prompt


def test_gather_papers_puts_exact_title_hits_before_broad_results(monkeypatch):
    broad = [
        Paper(
            "A Survey of Graph Learning",
            ["Ann"],
            "survey",
            "http://arxiv.org/abs/1v1",
        ),
        Paper("Another Graph Paper", ["Bob"], "graph", "http://arxiv.org/abs/2v1"),
    ]
    exact = Paper(
        "Graph Attention Networks",
        ["Ann"],
        "Graph attention.",
        "http://arxiv.org/abs/1710.10903v1",
    )

    def fake_search(query, max_results, match):
        if query.startswith("ti:"):
            return [exact]
        return broad

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(
        ["graph learning", 'ti:"Graph Attention Networks"'], 4, 0
    )

    assert papers == [exact] + broad
    assert papers[0].url.endswith("1710.10903v1")


def test_gather_papers_does_not_promote_weak_title_matches(monkeypatch):
    unrelated = Paper(
        "Unrelated Nets Paper", ["Ann"], "nothing", "http://arxiv.org/abs/9v1"
    )
    relaxed = Paper("Relaxed Result", ["Bob"], "about nets", "http://arxiv.org/abs/8v1")

    def fake_search(query, max_results, match):
        return [unrelated] if match == "all_words" else [relaxed]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(['ti:"Generative Adversarial Nets"'], 4, 0)

    assert papers == [relaxed]


def test_search_one_query_fetches_deeper_and_ranks_exact_title_first(monkeypatch):
    query = 'ti:"Denoising Diffusion Probabilistic Models"'
    exact = Paper(
        "Denoising Diffusion Probabilistic Models",
        ["Ann"],
        "exact",
        "http://arxiv.org/abs/2006.11239v2",
    )
    ordered = [
        Paper("Spiking Denoising Diffusion Probabilistic Models", ["A"], "", "u1"),
        Paper("Improved Denoising Diffusion Probabilistic Models", ["B"], "", "u2"),
        Paper("Riemannian Denoising Diffusion Probabilistic Models", ["C"], "", "u3"),
        Paper("Pyramidal Denoising Diffusion Probabilistic Models", ["D"], "", "u4"),
        exact,
    ]
    calls = []

    def fake_search(search_query, max_results, match):
        calls.append((search_query, max_results, match))
        return ordered[:max_results]

    result = research_agent._search_one_query(fake_search, query, 4)

    assert calls == [(query, 10, "all_words")]
    assert result[0] is exact
    assert len(result) == 4


def test_search_one_query_keeps_plain_queries_at_requested_depth():
    calls = []

    def fake_search(search_query, max_results, match):
        calls.append((search_query, max_results, match))
        return [PAPER_A]

    research_agent._search_one_query(fake_search, "graph neural networks", 4)

    assert calls == [("graph neural networks", 4, "all_words")]


def test_generate_queries_normalizes_unicode_dashes(monkeypatch):
    monkeypatch.setattr(
        research_agent,
        "complete",
        lambda *args: "deep graph neural networks over\u2011smoothing",
    )

    queries = research_agent.generate_queries("Why?", "key", "model")

    assert queries == ["deep graph neural networks over-smoothing"]


def test_gather_papers_promotes_a_title_hit_first_seen_by_a_broad_query(monkeypatch):
    exact = Paper(
        "Graph Attention Networks",
        ["Ann"],
        "Graph attention.",
        "http://arxiv.org/abs/1710.10903v1",
    )
    survey = Paper(
        "A Survey of Graph Learning", ["Bob"], "survey", "http://arxiv.org/abs/1v1"
    )
    other = Paper(
        "Another Graph Paper", ["Cid"], "graph", "http://arxiv.org/abs/2v1"
    )

    def fake_search(query, max_results, match):
        if query.startswith("ti:"):
            return [exact]
        return [survey, exact, other]

    monkeypatch.setattr(research_agent, "search_arxiv", fake_search)

    papers = research_agent.gather_papers(
        ["graph learning", 'ti:"Graph Attention Networks"'], 4, 0
    )

    assert [paper.url for paper in papers] == [exact.url, survey.url, other.url]
