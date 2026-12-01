from researchos.processing.passages import (
    best_passages,
    clean_text,
    keyword_score,
    keywords,
    section_weight,
    split_passages,
    split_sections,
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


def test_section_weight_prefers_method_and_results_over_intro():
    assert section_weight("introduction") == -1
    assert section_weight("related work") == -2
    assert section_weight("the proposed model") == 2
    assert section_weight("experiments") == 3
    assert section_weight("discussion") == 1
    assert section_weight("") == 0


def test_section_weight_does_not_boost_a_table_header():
    assert section_weight("model cora citeseer pubmed") == 0


def test_section_weight_prefers_results_over_a_method_word():
    assert section_weight("evaluation methodology") == 3
    assert section_weight("related work: approaches") == -2


def test_split_sections_recognizes_numbered_and_named_headings():
    text = (
        "Preamble text.\n"
        "1 Introduction\n"
        "Intro body.\n"
        "2.1 The Proposed Model\n"
        "Model body.\n"
        "Experiments\n"
        "Result body.\n"
    )
    sections = split_sections(text)
    assert [heading for heading, _ in sections] == [
        "",
        "1 introduction",
        "2.1 the proposed model",
        "experiments",
    ]
    assert sections[0][1].strip() == "Preamble text."


def test_best_passages_prefers_method_over_introduction():
    text = (
        "Introduction\n"
        + "pool ring " * 10
        + "\nMethod\n"
        + "pool " * 10
    )
    one = best_passages(text, "pool ring", count=1, size=200)
    assert len(one) == 1
    assert "ring" not in one[0]
    assert one[0].startswith("pool")


def test_best_passages_does_not_promote_a_zero_match_method_section():
    text = "Method\nfill fill\nIntroduction\npool ring\n"
    assert best_passages(text, "pool ring", count=1, size=100) == ["pool ring"]


def test_best_passages_infers_a_descriptively_titled_method_section():
    text = (
        "Introduction\n"
        + "pool ring " * 3
        + "\nDeep Supervision\n"
        + "pool " * 10
        + "\nExperiments\nbenchmark\n"
    )
    one = best_passages(text, "pool ring", count=1, size=200)
    assert len(one) == 1
    assert "ring" not in one[0]


def test_best_passages_uses_section_numbers_to_skip_related_work_subsections():
    text = (
        "2 Related Work\n"
        "2.1 Deep Supervision\n"
        + "pool ring " * 5
        + "\n4 Deep Supervision\n"
        + "pool " * 10
        + "\n5 Experiments\nbenchmark\n"
    )
    one = best_passages(text, "pool ring", count=1, size=200)
    assert len(one) == 1
    assert "ring" not in one[0]


def test_best_passages_does_not_infer_without_a_results_section():
    text = "Introduction\npool ring\nDeep Supervision\npool\n"
    assert best_passages(text, "pool ring", count=1, size=100) == ["pool ring"]


def test_best_passages_skips_the_abstract_section():
    text = "Abstract\n" + "pool ring " * 10 + "\nMethod\n" + "pool " * 10
    one = best_passages(text, "pool ring", count=1, size=200)
    assert len(one) == 1
    assert "ring" not in one[0]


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
