from researchos.processing.passages import (
    best_passages,
    clean_text,
    keyword_score,
    keywords,
    split_passages,
    strip_references,
)


def test_keywords_drops_stopwords_and_short_words():
    assert keywords("What are the main approaches to over-smoothing in GNNs?") == {
        "over",
        "smoothing",
        "gnns",
    }


def test_keyword_score_counts_distinct_matches():
    words = {"over", "smoothing", "residual"}
    assert keyword_score("Over-smoothing hurts deep GNNs", words) == 2


def test_strip_references_cuts_the_bibliography():
    body = "body text " * 50
    text = body + "\nReferences\n[1] Some cited paper about smoothing."
    assert strip_references(text) == body


def test_strip_references_ignores_an_early_heading():
    text = "\nReferences\n" + "body " * 100
    assert strip_references(text) == text


def test_clean_text_rejoins_hyphenated_line_breaks():
    assert clean_text("over-\nsmoothing  is\nbad") == "oversmoothing is bad"


def test_split_passages_respects_size_and_loses_nothing():
    text = " ".join(["word"] * 25)
    passages = split_passages(text, 50)
    assert len(passages) == 3
    assert all(len(p) <= 50 for p in passages)
    assert " ".join(passages) == text


def test_best_passages_picks_matching_chunks_in_document_order():
    # Every word is 4 letters, so each 50-character passage holds exactly 10 words.
    words = (
        ["pool", "ring"] + ["fill"] * 8   # passage 0: both keywords
        + ["fill"] * 10                    # passage 1: none
        + ["pool"] + ["fill"] * 9          # passage 2: one keyword
        + ["fill"] * 10                    # passage 3: none
    )
    text = " ".join(words)
    two = best_passages(text, "pool ring", count=2, size=50)
    assert len(two) == 2
    assert two[0].startswith("pool ring")
    assert two[1].startswith("pool fill")
    one = best_passages(text, "pool ring", count=1, size=50)
    assert len(one) == 1 and one[0].startswith("pool ring")


def test_best_passages_returns_nothing_when_no_keyword_matches():
    assert best_passages("fill " * 100, "zzzz yyyy", count=2, size=50) == []
