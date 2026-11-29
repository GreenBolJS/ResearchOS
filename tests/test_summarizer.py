from researchos.models import Paper
from researchos.processing import summarizer
from researchos.processing.summarizer import MAX_SOURCE_CHARS, summarize_paper


def make_paper() -> Paper:
    return Paper("Some Title", ["Author A"], "The abstract text.", "http://arxiv.org/abs/2506.22084v1")


def fake_llm(monkeypatch, reply="Summary."):
    calls = []

    def fake_complete(system, user, api_key, model):
        calls.append({"user": user, "api_key": api_key, "model": model})
        return reply

    monkeypatch.setattr(summarizer, "complete", fake_complete)
    return calls


def test_summary_uses_abstract_when_no_text_and_saves_result(monkeypatch, tmp_path):
    calls = fake_llm(monkeypatch)
    result = summarize_paper(
        make_paper(), "key", "model-x",
        text_dir=tmp_path / "text", summaries_dir=tmp_path / "sums",
    )
    assert result == "Summary."
    assert "Abstract:\nThe abstract text." in calls[0]["user"]
    assert calls[0]["model"] == "model-x"
    assert (tmp_path / "sums" / "2506.22084v1.txt").read_text() == "Summary."


def test_summary_prefers_full_text_and_truncates_it(monkeypatch, tmp_path):
    calls = fake_llm(monkeypatch)
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    (text_dir / "2506.22084v1.txt").write_text("START" + "x" * (MAX_SOURCE_CHARS * 2) + "END")
    summarize_paper(
        make_paper(), "key", "m", text_dir=text_dir, summaries_dir=tmp_path / "sums"
    )
    user = calls[0]["user"]
    assert "START" in user
    assert "END" not in user
    assert "The abstract text." not in user


def test_summary_is_cached(monkeypatch, tmp_path):
    calls = fake_llm(monkeypatch)
    kwargs = dict(text_dir=tmp_path / "text", summaries_dir=tmp_path / "sums")
    summarize_paper(make_paper(), "key", "m", **kwargs)
    summarize_paper(make_paper(), "key", "m", **kwargs)
    assert len(calls) == 1
