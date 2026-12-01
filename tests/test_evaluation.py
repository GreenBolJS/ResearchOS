import json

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


def test_golden_set_has_unique_ids_and_fixed_queries():
    questions = evaluation.load_questions(evaluation.DEFAULT_QUESTIONS)
    assert len(questions) >= 18
    assert len({question.id for question in questions}) == len(questions)
    for question in questions:
        assert question.queries, f"{question.id} has no fixed queries"
        assert question.expected, f"{question.id} has no expected papers"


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


def test_evaluate_question_uses_fixed_queries(monkeypatch, tmp_path):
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
    )

    assert result.queries == ["fixed query"]
    assert seen["queries"] == ["fixed query"]
    assert calls == []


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

    assert evaluation.main(["--file", str(questions), "--delay", "0"]) == 0
    assert "mean recall: 1.00" in capsys.readouterr().out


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
    assert "fixed queries" in capsys.readouterr().err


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
