import json
import math

import pytest

from researchos import evaluation
from researchos.models import Paper


def test_paper_key_strips_prefix_and_version():
    assert evaluation.paper_key("http://arxiv.org/abs/2202.12508v1") == "2202.12508"
    assert evaluation.paper_key("https://arxiv.org/abs/2305.15811") == "2305.15811"


def test_load_questions_reads_fields(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Why?",
                    "expected": ["2202.12508"],
                    "notes": "n",
                    "queries": ["q one", "q two"],
                }
            ]
        )
    )
    questions = evaluation.load_questions(path)
    assert questions[0].id == "q1"
    assert questions[0].expected == ("2202.12508",)
    assert questions[0].notes == "n"
    assert questions[0].queries == ("q one", "q two")


def test_load_questions_rejects_missing_field(tmp_path):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps([{"id": "q1"}]))
    with pytest.raises(KeyError):
        evaluation.load_questions(path)


def test_golden_set_has_unique_ids_and_no_tuned_queries():
    # The headline score must exercise the LLM planner that --ask uses, so the
    # shipped golden set no longer stores human-tuned queries.
    questions = evaluation.load_questions(evaluation.DEFAULT_QUESTIONS)
    assert len(questions) >= 18
    assert len({question.id for question in questions}) == len(questions)
    for question in questions:
        assert not question.queries, f"{question.id} still has tuned queries"
        assert question.expected, f"{question.id} has no expected papers"


def test_heldout_set_is_disjoint_and_has_no_tuned_queries():
    dev = evaluation.load_questions(evaluation.DEFAULT_QUESTIONS)
    heldout = evaluation.load_questions(
        evaluation.DEFAULT_QUESTIONS.parent / "heldout.json"
    )
    assert heldout
    assert {question.id for question in dev}.isdisjoint(
        {question.id for question in heldout}
    )
    assert {question.question for question in dev}.isdisjoint(
        {question.question for question in heldout}
    )
    for question in heldout:
        assert not question.queries
        assert question.expected


def test_measure_ranking_reports_recall_mrr_and_ndcg_at_budget():
    ranking, missing = evaluation.measure_ranking(
        ("a", "b", "c"),
        [
            "http://arxiv.org/abs/xv1",
            "http://arxiv.org/abs/av1",
            "http://arxiv.org/abs/yv1",
            "http://arxiv.org/abs/bv1",
        ],
        top_k=3,
    )
    assert ranking.found == 2
    assert ranking.recall == pytest.approx(2 / 3)
    assert ranking.found_at_k == 1  # c is outside the top 3
    assert ranking.recall_at_k == pytest.approx(1 / 3)
    assert ranking.first_rank == 2
    assert ranking.mrr_at_k == pytest.approx(0.5)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, 4))
    assert ranking.ndcg_at_k == pytest.approx((1 / math.log2(3)) / ideal)
    assert missing == ["c"]


def test_measure_ranking_with_no_hit_is_zero():
    ranking, missing = evaluation.measure_ranking(
        ("a",), ["http://arxiv.org/abs/xv1"], top_k=10
    )
    assert ranking.found_at_k == 0
    assert ranking.first_rank == 0
    assert ranking.mrr_at_k == 0.0
    assert ranking.ndcg_at_k == 0.0
    assert missing == ["a"]


def test_measure_recall_reports_hits_and_missing():
    recall, missing = evaluation.measure_recall(
        ("2202.12508", "2305.15811"),
        [
            "http://arxiv.org/abs/2202.12508v1",
            "http://arxiv.org/abs/9999.99999v1",
        ],
    )
    assert recall.found == 1
    assert recall.total == 2
    assert recall.fraction == 0.5
    assert missing == ["2305.15811"]


def test_count_verdicts():
    results = {
        "1": {"verdict": "SUPPORTED"},
        "2": {"verdict": "PARTIAL"},
        "3": {"verdict": "SUPPORTED"},
        "4": {"verdict": "UNVERIFIED"},
    }
    assert evaluation.count_verdicts(results) == {
        "SUPPORTED": 2,
        "PARTIAL": 1,
        "UNVERIFIED": 1,
        "UNSUPPORTED": 0,
    }


def test_evaluate_question_retrieval_mode(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion("q1", "Why?", ("2202.12508",))
    monkeypatch.setattr(evaluation, "generate_queries", lambda *args: ["q"])
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
    )

    assert result.found == 1
    assert result.retrieved == 1
    assert result.recall == 1.0
    assert result.error == ""


def test_evaluate_question_uses_fixed_queries_only_when_asked(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508",), queries=("fixed query",)
    )
    seen = {}
    calls = []

    def fake_generate(*args):
        calls.append(1)
        return ["generated query"]

    def fake_gather(queries, per_query, delay):
        seen["queries"] = queries
        return [Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")]

    monkeypatch.setattr(evaluation, "generate_queries", fake_generate)
    monkeypatch.setattr(evaluation, "gather_papers", fake_gather)

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
        fixed_queries=True,
    )

    assert result.queries == ["fixed query"]
    assert seen["queries"] == ["fixed query"]
    assert calls == []


def test_evaluate_question_generates_queries_by_default(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508",), queries=("fixed query",)
    )
    seen = {}

    def fake_gather(queries, per_query, delay):
        seen["queries"] = queries
        return [Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")]

    monkeypatch.setattr(evaluation, "generate_queries", lambda *args: ["generated query"])
    monkeypatch.setattr(evaluation, "gather_papers", fake_gather)

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
    )

    assert result.queries == ["generated query"]
    assert seen["queries"] == ["generated query"]


def test_evaluate_question_can_force_generated_queries(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508",), queries=("fixed query",)
    )
    monkeypatch.setattr(evaluation, "generate_queries", lambda *args: ["generated query"])
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
        generated_queries=True,
    )

    assert result.queries == ["generated query"]


def test_evaluate_question_answers_mode_reads_log(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion("q1", "Why?", ("2202.12508",))

    def fake_research(
        question, api_key, model, results_per_query, delay, full_text, log_path
    ):
        log_path.write_text(
            json.dumps(
                {
                    "queries": ["q"],
                    "papers": [
                        {"url": "http://arxiv.org/abs/2202.12508v1"}
                    ],
                    "cited": [
                        {"url": "http://arxiv.org/abs/2202.12508v1"}
                    ],
                    "results": {
                        "1": {"verdict": "SUPPORTED"},
                        "2": {"verdict": "UNVERIFIED"},
                    },
                }
            )
        )
        return "Answer.", []

    monkeypatch.setattr(evaluation, "research", fake_research)

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=True,
        full_text=False,
        log_dir=tmp_path,
    )

    assert result.found == 1
    assert result.covered == 1
    assert result.coverage == 1.0
    assert result.uncited == []
    assert result.claims == 2
    assert result.supported == 1
    assert result.unverified == 1
    assert result.unchecked == 0
    assert result.support_rate == 0.5


def test_evaluate_question_counts_unchecked_claims_in_support_rate(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion("q1", "Why?", ("2202.12508",))

    def fake_research(
        question, api_key, model, results_per_query, delay, full_text, log_path
    ):
        log_path.write_text(
            json.dumps(
                {
                    "queries": ["q"],
                    "papers": [
                        {"url": "http://arxiv.org/abs/2202.12508v1"}
                    ],
                    "results": {"1": {"verdict": "SUPPORTED"}},
                    "unchecked_claims": [
                        {"number": 2, "claim": "2. Skipped claim [1]."},
                        {"number": 3, "claim": "3. Another skipped claim [1]."},
                    ],
                }
            )
        )
        return "Answer.", []

    monkeypatch.setattr(evaluation, "research", fake_research)

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=True,
        full_text=False,
        log_dir=tmp_path,
    )

    assert result.claims == 3
    assert result.supported == 1
    assert result.unchecked == 2
    assert result.support_rate == pytest.approx(1 / 3)


def test_evaluate_question_reports_expected_papers_not_cited(monkeypatch, tmp_path):
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508", "2305.15811")
    )

    def fake_research(
        question, api_key, model, results_per_query, delay, full_text, log_path
    ):
        log_path.write_text(
            json.dumps(
                {
                    "queries": ["q"],
                    "papers": [
                        {"url": "http://arxiv.org/abs/2202.12508v1"},
                        {"url": "http://arxiv.org/abs/2305.15811v1"},
                    ],
                    "cited": [
                        {"url": "http://arxiv.org/abs/2202.12508v1"}
                    ],
                    "results": {"1": {"verdict": "SUPPORTED"}},
                    "unchecked_claims": [],
                }
            )
        )
        return "Answer.", []

    monkeypatch.setattr(evaluation, "research", fake_research)

    result = evaluation.evaluate_question(
        item,
        "k",
        "m",
        per_query=4,
        delay=0,
        answers=True,
        full_text=False,
        log_dir=tmp_path,
    )

    assert result.found == 2
    assert result.covered == 1
    assert result.coverage == 0.5
    assert result.uncited == ["2305.15811"]


def test_print_result_reports_answer_coverage(capsys):
    item = evaluation.EvalQuestion("q1", "Why?", ("2202.12508",))
    result = evaluation.EvalResult(
        question=item, covered=1, uncited=[]
    )

    evaluation.print_result(1, 1, result, show_claims=True)

    output = capsys.readouterr().out
    assert "answer coverage: 1/1 (1.00)" in output


def test_print_summary_reports_answer_coverage(capsys):
    results = [
        evaluation.EvalResult(
            question=evaluation.EvalQuestion("q1", "Why?", ("a", "b")),
            covered=1,
        ),
        evaluation.EvalResult(
            question=evaluation.EvalQuestion("q2", "Why?", ("c",)),
            covered=0,
        ),
    ]

    evaluation.print_summary(results, answers=True)

    output = capsys.readouterr().out
    assert "answer coverage: 1/3 (0.33)" in output
    assert "coverage hits: 1/2" in output


def test_print_result_reports_unchecked_claims(capsys):
    item = evaluation.EvalQuestion("q1", "Why?", ("2202.12508",))
    result = evaluation.EvalResult(
        question=item, claims=3, supported=1, unchecked=2
    )

    evaluation.print_result(1, 1, result, show_claims=True)

    output = capsys.readouterr().out
    assert "2 unchecked" in output
    assert "support rate: 0.33" in output


def test_main_requires_credentials_for_llm_modes(monkeypatch, capsys):
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "")
    assert evaluation.main(["--answers", "--limit", "1"]) == 1
    assert "GROQ_API_KEY" in capsys.readouterr().err


def test_main_retrieval_mode_runs_without_credentials(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Why?",
                    "expected": ["2202.12508"],
                    "queries": ["fixed query"],
                }
            ]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "")
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    assert (
        evaluation.main(
            ["--file", str(questions), "--delay", "0", "--fixed-queries"]
        )
        == 0
    )
    assert "mean recall: 1.00" in capsys.readouterr().out


def test_print_result_reports_budgeted_metrics(capsys):
    item = evaluation.EvalQuestion("q1", "Why?", ("a", "b", "c"))
    result = evaluation.EvalResult(
        question=item,
        retrieved=12,
        in_budget=10,
        top_k=10,
        found=2,
        found_at_k=1,
        first_rank=3,
        mrr_at_k=1 / 3,
        ndcg_at_k=0.2,
    )

    evaluation.print_result(1, 1, result, show_claims=False)

    output = capsys.readouterr().out
    assert "12 papers (10 in top 10)" in output
    assert "recall@10: 0.33" in output
    assert "mrr@10: 0.33" in output
    assert "first expected paper at rank 3" in output


def test_main_fixed_queries_requires_a_query_list(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps([{"id": "q1", "question": "Why?", "expected": ["2202.12508"]}])
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "k")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "m")

    assert (
        evaluation.main(
            ["--file", str(questions), "--delay", "0", "--fixed-queries"]
        )
        == 1
    )
    assert "requires a query list" in capsys.readouterr().err


def test_main_requires_credentials_when_a_question_lacks_fixed_queries(
    monkeypatch, tmp_path, capsys
):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [{"id": "q1", "question": "Why?", "expected": ["2202.12508"]}]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "")

    assert evaluation.main(["--file", str(questions), "--delay", "0"]) == 1
    err = capsys.readouterr().err
    assert "generated queries" in err
    assert "--fixed-queries" in err


def test_main_retrieval_mode(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [{"id": "q1", "question": "Why?", "expected": ["2202.12508"]}]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "k")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "m")
    monkeypatch.setattr(evaluation, "generate_queries", lambda *args: ["q"])
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("P", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    assert evaluation.main(["--file", str(questions), "--delay", "0"]) == 0

    output = capsys.readouterr().out
    assert "mean recall: 1.00" in output
    assert "retrieval hits: 1/1" in output


def test_main_writes_json_report(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Why?",
                    "expected": ["2202.12508"],
                    "queries": ["fixed query"],
                }
            ]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "")
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("Paper", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )
    output = tmp_path / "runs" / "dev.json"

    assert (
        evaluation.main(
            [
                "--file",
                str(questions),
                "--delay",
                "0",
                "--fixed-queries",
                "--output",
                str(output),
            ]
        )
        == 0
    )

    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["package_version"] == evaluation.__version__
    assert report["model"] == ""
    assert report["questions_file"] == str(questions.resolve())
    assert report["options"]["fixed_queries"] is True
    assert report["options"]["delay"] == 0
    assert report["summary"]["questions"] == 1
    assert report["summary"]["failed"] == 0
    assert report["summary"]["retrieval_hits"] == 1
    assert report["summary"]["mean_recall"] == 1.0
    assert report["results"][0]["id"] == "q1"
    assert report["results"][0]["queries"] == ["fixed query"]
    assert report["results"][0]["papers"] == [
        {"title": "Paper", "url": "http://arxiv.org/abs/2202.12508v1"}
    ]
    assert "Wrote run record" in capsys.readouterr().err


def test_main_reports_unwritable_output(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Why?",
                    "expected": ["2202.12508"],
                    "queries": ["fixed query"],
                }
            ]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "")
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("Paper", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    assert (
        evaluation.main(
            [
                "--file",
                str(questions),
                "--delay",
                "0",
                "--fixed-queries",
                "--output",
                str(tmp_path),
            ]
        )
        == 1
    )
    assert "could not write run record" in capsys.readouterr().err


def test_print_result_can_show_papers(capsys):
    result = evaluation.EvalResult(
        question=evaluation.EvalQuestion("q1", "Why?", ("2202.12508",)),
        retrieved=1,
        in_budget=1,
        papers=[
            {
                "title": "Paper",
                "url": "http://arxiv.org/abs/2202.12508v1",
            }
        ],
    )

    evaluation.print_result(1, 1, result, show_claims=False, show_papers=True)

    output = capsys.readouterr().out
    assert "Paper (http://arxiv.org/abs/2202.12508v1)" in output


def test_result_data_includes_answer_fields():
    result = evaluation.EvalResult(
        question=evaluation.EvalQuestion("q1", "Why?", ("a",)),
        covered=1,
        claims=2,
        supported=1,
        partial=1,
    )

    data = evaluation.result_data(result, include_answers=True)

    assert data["covered"] == 1
    assert data["coverage"] == 1.0
    assert data["claims"] == 2
    assert data["supported"] == 1
    assert data["partial"] == 1
    assert data["support_rate"] == 0.5


def test_parse_relevance_ignores_bad_indices_and_case():
    reply = "1|RELEVANT\n2 | not_relevant\n3|relevant\n0|RELEVANT\n9|RELEVANT\nnoise"

    assert evaluation.parse_relevance(reply, 3) == {1: True, 2: False, 3: True}


def test_judge_relevance_prompts_with_titles_and_abstracts(monkeypatch):
    seen = {}

    def fake_complete(system, user, api_key, model):
        seen["system"] = system
        seen["user"] = user
        return "1|RELEVANT\n2|NOT_RELEVANT"

    monkeypatch.setattr(evaluation, "complete", fake_complete)
    papers = [
        {"title": "  A\n paper ", "abstract": "  Abstract\n text  "},
        {"title": "Another", "abstract": ""},
    ]

    verdicts = evaluation.judge_relevance("Why?", papers, "key", "model")

    assert verdicts == {1: True, 2: False}
    assert "Question: Why?" in seen["user"]
    assert "1. A paper" in seen["user"]
    assert "Abstract: Abstract text" in seen["user"]
    assert "2. Another" in seen["user"]
    assert "Return exactly one line per paper" in seen["system"]


def test_judge_relevance_raises_without_parsable_verdicts(monkeypatch):
    monkeypatch.setattr(evaluation, "complete", lambda *a, **k: "I cannot help.")

    with pytest.raises(evaluation.LLMError):
        evaluation.judge_relevance("Why?", [{"title": "A"}], "key", "model")


def test_requires_llm_is_true_for_judge_with_fixed_queries():
    question = evaluation.EvalQuestion("q1", "Why?", ("a",), queries=("q",))

    assert evaluation.requires_llm([question], False, fixed_queries=True) is False
    assert (
        evaluation.requires_llm([question], False, fixed_queries=True, judge=True)
        is True
    )


def test_evaluate_question_records_relevance_judgements(monkeypatch, tmp_path):
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("A", ["x"], "abs a", "http://arxiv.org/abs/2202.12508v1"),
            Paper("B", ["y"], "abs b", "http://arxiv.org/abs/2305.15811v1"),
            Paper("C", ["z"], "abs c", "http://arxiv.org/abs/2304.07014v1"),
        ],
    )
    monkeypatch.setattr(
        evaluation,
        "judge_relevance",
        lambda question, papers, api_key, model: {1: True, 2: False, 3: True},
    )
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508",), queries=("fixed query",)
    )

    result = evaluation.evaluate_question(
        item,
        "key",
        "model",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
        fixed_queries=True,
        top_k=2,
        judge=True,
    )

    assert result.judged == 3
    assert result.relevant == 2
    assert result.relevant_at_k == 1
    assert result.precision == pytest.approx(2 / 3)
    assert result.precision_at_k == 0.5
    assert result.papers[0]["relevant"] is True
    assert result.papers[1]["relevant"] is False


def test_evaluate_question_reports_judge_error(monkeypatch, tmp_path):
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("A", ["x"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )

    def fail(*args, **kwargs):
        raise evaluation.LLMError("judge timed out")

    monkeypatch.setattr(evaluation, "judge_relevance", fail)
    item = evaluation.EvalQuestion(
        "q1", "Why?", ("2202.12508",), queries=("fixed query",)
    )

    result = evaluation.evaluate_question(
        item,
        "key",
        "model",
        per_query=4,
        delay=0,
        answers=False,
        full_text=False,
        log_dir=tmp_path,
        fixed_queries=True,
        judge=True,
    )

    assert result.judge_error == "judge timed out"
    assert result.found == 1
    assert result.judged == 0


def test_summary_data_aggregates_precision():
    results = [
        evaluation.EvalResult(
            question=evaluation.EvalQuestion("q1", "Why?", ("a",)),
            judged=4,
            relevant=2,
            precision=0.5,
            precision_at_k=0.25,
        ),
        evaluation.EvalResult(
            question=evaluation.EvalQuestion("q2", "Why?", ("b",)),
            judged=2,
            relevant=1,
            precision=0.5,
            precision_at_k=0.75,
        ),
    ]

    data = evaluation.summary_data(results, answers=False, top_k=4)

    assert data["judged_questions"] == 2
    assert data["mean_precision"] == 0.5
    assert data["mean_precision_at_k"] == 0.5
    assert data["judge_errors"] == 0


def test_main_judge_flag_writes_report(monkeypatch, tmp_path, capsys):
    questions = tmp_path / "questions.json"
    questions.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Why?",
                    "expected": ["2202.12508"],
                    "queries": ["fixed query"],
                }
            ]
        )
    )
    monkeypatch.setattr(evaluation, "GROQ_API_KEY", "key")
    monkeypatch.setattr(evaluation, "GROQ_MODEL", "model")
    monkeypatch.setattr(
        evaluation,
        "gather_papers",
        lambda queries, per_query, delay: [
            Paper("Paper", ["A"], "abs", "http://arxiv.org/abs/2202.12508v1")
        ],
    )
    monkeypatch.setattr(
        evaluation,
        "judge_relevance",
        lambda question, papers, api_key, model: {1: True},
    )
    output = tmp_path / "run.json"

    assert (
        evaluation.main(
            [
                "--file",
                str(questions),
                "--delay",
                "0",
                "--fixed-queries",
                "--judge",
                "--output",
                str(output),
            ]
        )
        == 0
    )

    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["options"]["judge"] is True
    assert report["summary"]["judged_questions"] == 1
    assert report["results"][0]["judged"] == 1
    assert report["results"][0]["relevant"] == 1
    assert "judged relevant: 1/1" in capsys.readouterr().out
