import json

from researchos import __version__
from researchos.agents.citations import Judgement, Result
from researchos.models import Paper
from researchos.storage.run_store import ResearchRun, default_run_path, save_run

PAPER = Paper("Paper A", ["Ann"], "Abstract A.", "http://arxiv.org/abs/1v1")


def test_default_run_path_uses_timestamp_and_slug(tmp_path):
    path = default_run_path("What is over-smoothing?", tmp_path)
    assert path.parent == tmp_path
    assert path.name.endswith("-what-is-over-smoothing.json")
    assert path.name[:8].isdigit()


def test_save_run_writes_nested_fields(tmp_path):
    run = ResearchRun(
        question="q?",
        model="test-model",
        queries=["query one"],
        papers=[PAPER],
        excerpts={PAPER.url: "excerpt"},
        answer="Answer [1].",
        final_answer='Answer [1].\n      evidence [1]: "Abstract A."',
        cited=[PAPER],
        checker_reply='1|SUPPORTED|[1] "Abstract A."',
        judgements={1: Judgement("SUPPORTED", {1: "Abstract A."})},
        results={
            1: Result("SUPPORTED", "", ((1, "Abstract A."),)),
            2: Result(
                "UNVERIFIED",
                "the checker's quote was not found in the source",
                (),
                ((1, "fabricated quote from the checker"),),
            ),
        },
        unchecked_claims=[(2, "2. Second claim [1].")],
    )
    path = tmp_path / "run.json"

    save_run(run, path)

    data = json.loads(path.read_text())
    assert data["question"] == "q?"
    assert data["queries"] == ["query one"]
    assert data["papers"][0]["title"] == "Paper A"
    assert data["excerpts"] == {PAPER.url: "excerpt"}
    assert data["cited"][0]["url"] == PAPER.url
    assert data["judgements"]["1"]["quotes"]["1"] == "Abstract A."
    assert data["results"]["1"]["evidence"] == [[1, "Abstract A."]]
    assert data["results"]["2"]["rejected"] == [
        [1, "fabricated quote from the checker"]
    ]
    assert data["started_at"]
    assert data["model"] == "test-model"
    assert data["package_version"] == __version__
    assert data["unchecked_claims"] == [
        {"number": 2, "claim": "2. Second claim [1]."}
    ]
