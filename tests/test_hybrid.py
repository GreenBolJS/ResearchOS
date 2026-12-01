import pytest

from researchos.processing import hybrid
from researchos.processing.hybrid import (
    BM25_WEIGHT,
    DENSE_WEIGHT,
    SECTION_MULTIPLIERS,
    hybrid_passages,
    lexical_scores,
    tokenize,
)


class FixedEmbedder:
    """Returns preset vectors so the dense side can be asserted exactly."""

    def __init__(self, vectors):
        self.vectors = vectors

    def encode(self, texts):
        assert len(texts) == len(self.vectors)
        return self.vectors


class FailingEmbedder:
    def encode(self, texts):
        raise OSError("model weights are not available offline")


def test_tokenize_keeps_words_and_numbers():
    assert tokenize("Over-smoothing in GNN2!") == ["over", "smoothing", "in", "gnn2"]


def test_lexical_scores_normalize_to_the_unit_range():
    corpus = [tokenize("graph smoothing"), tokenize("unrelated text"), tokenize("graph")]
    scores = lexical_scores(corpus, tokenize("graph smoothing"))
    assert scores[0] == pytest.approx(1.0)
    assert scores[1] == pytest.approx(0.0)
    assert all(0.0 <= score <= 1.0 for score in scores)


def test_lexical_scores_without_a_query_are_zero():
    assert lexical_scores([tokenize("graph")], []) == [0.0]


def test_hybrid_blends_bm25_and_dense_then_applies_the_section_weight():
    text = (
        "Method\nresidual pooling over graph smoothing\n"
        "Experiments\nbenchmark numbers\n"
        "Conclusion\nwe conclude\n"
    )
    # Query vector, then one vector per chunk: cosine 1.0 for the method chunk.
    embedder = FixedEmbedder([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.0, 1.0]])
    _, scored = hybrid_passages({"u": text}, "graph smoothing", count=1, embedder=embedder)
    row = max(scored, key=lambda item: item.score)
    assert row.bm25 == pytest.approx(1.0)
    assert row.dense == pytest.approx(1.0)
    assert row.section_multiplier == SECTION_MULTIPLIERS["method"]
    assert row.score == pytest.approx(
        (BM25_WEIGHT * 1.0 + DENSE_WEIGHT * 1.0) * SECTION_MULTIPLIERS["method"]
    )


def test_hybrid_keeps_a_semantic_match_that_shares_no_keywords():
    # Chunk 1 matches lexically, chunk 2 only semantically. The dense score is
    # what lets chunk 2 compete; both are returned when count allows.
    text = (
        "Experiments\ngraph smoothing\n"
        "Method\nentirely different words here\n"
        "Conclusion\nfiller text\n"
    )
    embedder = FixedEmbedder([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0]])
    chosen, scored = hybrid_passages({"u": text}, "graph smoothing", count=2, embedder=embedder)
    dense_only = [row for row in scored if "different" in row.chunk.text]
    assert dense_only and dense_only[0].dense == pytest.approx(1.0)
    assert dense_only[0].chunk.index in [chunk.index for chunk in chosen["u"]]


def test_hybrid_promotes_method_over_introduction_when_similarity_ties():
    text = (
        "Introduction\nresidual pooling over graph smoothing\n"
        "Method\nresidual pooling over graph smoothing\n"
    )
    embedder = FixedEmbedder([[1.0], [1.0], [1.0]])
    chosen, _ = hybrid_passages({"u": text}, "graph smoothing", count=1, embedder=embedder)
    assert [chunk.section for chunk in chosen["u"]] == ["method"]


def test_hybrid_skips_abstract_chunks_because_the_prompt_has_the_abstract():
    text = "Abstract\ngraph smoothing everywhere\nMethod\ngraph smoothing\n"
    # The abstract chunk is filtered before embedding, so only query + method.
    embedder = FixedEmbedder([[1.0], [1.0]])
    chosen, scored = hybrid_passages({"u": text}, "graph smoothing", count=2, embedder=embedder)
    assert [chunk.section for chunk in chosen["u"]] == ["method"]
    assert all(row.chunk.section != "abstract" for row in scored)


def test_hybrid_falls_back_to_bm25_when_the_embedder_fails(capsys):
    text = "Method\ngraph smoothing with residual paths\n"
    chosen, scored = hybrid_passages(
        {"u": text}, "graph smoothing", count=1, embedder=FailingEmbedder()
    )
    assert chosen["u"]
    assert all(row.dense == 0.0 for row in scored)
    assert "dense retrieval unavailable" in capsys.readouterr().err


def test_hybrid_returns_nothing_without_lexical_or_semantic_signal():
    text = "Method\ncompletely unrelated words\n"
    embedder = FixedEmbedder([[1.0, 0.0], [0.0, 1.0]])
    chosen, scored = hybrid_passages({"u": text}, "graph smoothing", count=2, embedder=embedder)
    assert chosen == {}
    assert scored and scored[0].score == pytest.approx(0.0)


def test_hybrid_ranks_each_paper_separately():
    texts = {
        "a": "Method\ngraph smoothing one\n",
        "b": "Experiments\ngraph smoothing two\n",
    }
    embedder = FixedEmbedder([[1.0], [1.0], [1.0]])
    chosen, _ = hybrid_passages(texts, "graph smoothing", count=1, embedder=embedder)
    assert set(chosen) == {"a", "b"}
    assert len(chosen["a"]) == 1 and len(chosen["b"]) == 1


def test_scored_chunk_serializes_bm25_dense_and_hybrid_scores():
    text = "Method\ngraph smoothing\n"
    embedder = FixedEmbedder([[1.0], [1.0]])
    _, scored = hybrid_passages({"u": text}, "graph smoothing", count=1, embedder=embedder)
    row = scored[0].to_dict()
    assert row["paper"] == "u"
    assert row["section"] == "method"
    assert {"bm25", "dense", "section_multiplier", "score", "preview"} <= set(row)
    assert row["preview"].startswith("graph smoothing")


def test_default_embedder_is_lazy(monkeypatch):
    created = []
    monkeypatch.setattr(
        hybrid, "SentenceTransformerEmbedder", lambda *a, **k: created.append(a) or object()
    )
    embedder = hybrid.default_embedder()
    assert embedder is not None
    assert created  # constructed without loading any weights
