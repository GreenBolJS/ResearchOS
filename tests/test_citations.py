from researchos.agents.citations import (
    Judgement,
    Result,
    annotate_claims,
    apply_evidence,
    cited_numbers,
    extract_claims,
    normalize,
    parse_judgements,
    parse_quotes,
    quote_in_text,
    renumber_citations,
    strip_citations,
    summarize_verdicts,
)
from researchos.models import Paper

ABSTRACT_1 = (
    "We propose residual connections and identity mapping within the "
    "aggregation process for recommendation models."
)
ABSTRACT_2 = "Gradient regularization reduces smoothing while improving stability in graphs."
SOURCES = [
    Paper("Recsys GNN", ["A"], ABSTRACT_1, "http://x/1"),
    Paper("Grug", ["B"], ABSTRACT_2, "http://x/2"),
]
QUOTE_1 = "residual connections and identity mapping within the aggregation process"
QUOTE_2 = "gradient regularization reduces smoothing while improving stability"


def make_papers(count: int) -> list[Paper]:
    return [Paper(f"T{n}", ["Au"], "abstract", f"http://x/{n}") for n in range(1, count + 1)]


def test_cited_numbers_finds_sorted_unique_numbers():
    assert cited_numbers("A [1][3] and B [2, 1], plus C [10].") == [1, 2, 3, 10]


def test_renumber_orders_by_first_appearance_and_keeps_only_cited():
    papers = make_papers(3)
    answer, cited = renumber_citations("A [3]. B [1][3].", papers)
    assert answer == "A [1]. B [2][1]."
    assert cited == [papers[2], papers[0]]


def test_renumber_handles_comma_groups():
    papers = make_papers(2)
    answer, cited = renumber_citations("X [2, 1].", papers)
    assert answer == "X [1, 2]."
    assert cited == [papers[1], papers[0]]


def test_renumber_drops_citations_to_missing_sources():
    answer, cited = renumber_citations("Claim [9].", make_papers(2))
    assert answer == "Claim."
    assert cited == []


def test_extract_claims_returns_only_cited_lines():
    answer = "Intro line.\n1. First [1].\n2. Second.\n3. Third [2]."
    assert extract_claims(answer) == ["1. First [1].", "3. Third [2]."]


def test_strip_citations_removes_markers_but_keeps_prose():
    assert strip_citations("A [1]. B [2, 3].") == "A. B."


def test_parse_quotes_reads_one_quote_per_source():
    text = '[1] "first quote here" ; [3] \u201csecond quote; with semicolon\u201d'
    assert parse_quotes(text) == {
        1: "first quote here",
        3: "second quote; with semicolon",
    }


def test_parse_quotes_none_or_empty_gives_no_quotes():
    assert parse_quotes("NONE") == {}
    assert parse_quotes("") == {}


def test_parse_judgements_reads_valid_lines_and_ignores_noise():
    reply = (
        '1|SUPPORTED|[1] "a quote here" ; [2] "another quote"\n'
        "2 | partial | [1] plain quote\n"
        "noise here\n"
        "3|UNSUPPORTED|NONE"
    )
    assert parse_judgements(reply) == {
        1: Judgement("SUPPORTED", {1: "a quote here", 2: "another quote"}),
        2: Judgement("PARTIAL", {1: "plain quote"}),
        3: Judgement("UNSUPPORTED", {}),
    }


def test_quote_matching_ignores_case_dashes_and_whitespace():
    text = "Alternating graph\u2011regularized  networks\nreduce over-smoothing."
    assert quote_in_text("GRAPH-REGULARIZED networks reduce over-smoothing", text)
    assert normalize("\u201cHi\u201d \u2013 there") == '"hi" - there'


def test_quote_matching_supports_ellipsis_fragments():
    text = "First part of the sentence, then a middle, and the final part here."
    assert quote_in_text("First part of the sentence ... the final part here", text)
    assert not quote_in_text("First part of the sentence ... invented ending words", text)


def test_quote_too_short_is_rejected():
    assert not quote_in_text("residual connections", ABSTRACT_1)


def test_apply_evidence_accepts_when_every_citation_has_a_verified_quote():
    claims = ["1. Residual links and regularization help [1][2]."]
    judgements = {1: Judgement("SUPPORTED", {1: QUOTE_1, 2: QUOTE_2})}
    result = apply_evidence(claims, SOURCES, judgements)[1]
    assert result.verdict == "SUPPORTED"
    assert result.evidence == ((1, QUOTE_1), (2, QUOTE_2))


def test_apply_evidence_keeps_checkers_partial_verdict():
    claims = ["1. Residual links help [1]."]
    judgements = {1: Judgement("PARTIAL", {1: QUOTE_1})}
    result = apply_evidence(claims, SOURCES, judgements)[1]
    assert result.verdict == "PARTIAL"


def test_apply_evidence_unverified_when_quote_is_fabricated():
    claims = ["1. Residual links help [1]."]
    judgements = {1: Judgement("SUPPORTED", {1: "this was never in the abstract"})}
    result = apply_evidence(claims, SOURCES, judgements)[1]
    assert result.verdict == "UNVERIFIED"
    assert result.evidence == ()
    assert result.rejected == ((1, "this was never in the abstract"),)


def test_apply_evidence_partial_when_one_citation_lacks_a_verified_quote():
    claims = ["1. Both approaches help [1][2]."]
    judgements = {1: Judgement("SUPPORTED", {1: QUOTE_1})}  # nothing for [2]
    result = apply_evidence(claims, SOURCES, judgements)[1]
    assert result.verdict == "PARTIAL"
    assert result.reason == "no verified quote for [2]"
    assert result.evidence == ((1, QUOTE_1),)
    assert result.rejected == ()


def test_apply_evidence_rejects_quote_filed_under_the_wrong_source():
    claims = ["1. Regularization helps [2]."]
    judgements = {1: Judgement("SUPPORTED", {2: QUOTE_1})}  # QUOTE_1 is from source 1
    result = apply_evidence(claims, SOURCES, judgements)[1]
    assert result.verdict == "UNVERIFIED"
    assert result.rejected == ((2, QUOTE_1),)


def test_apply_evidence_keeps_unsupported_and_skips_missing_judgements():
    claims = ["1. A [1].", "2. B [1]."]
    judgements = {1: Judgement("UNSUPPORTED", {})}
    results = apply_evidence(claims, SOURCES, judgements)
    assert list(results) == [1]
    assert results[1].verdict == "UNSUPPORTED"


def test_annotate_flags_only_weak_claims():
    answer = "Intro.\n1. A [1].\n2. B [2].\n3. C [1]."
    results = {
        1: Result("SUPPORTED", ""),
        2: Result("UNVERIFIED", "quote not found"),
        3: Result("PARTIAL", "no verified quote for [1]"),
    }
    lines = annotate_claims(answer, results).splitlines()
    assert lines[0] == "Intro."
    assert lines[1] == "1. A [1]."
    assert "could not verify: quote not found" in lines[2]
    assert "only partly supported: no verified quote for [1]" in lines[3]


def test_annotate_shows_evidence_when_requested():
    answer = "Intro.\n1. A [1]."
    results = {1: Result("SUPPORTED", "", ((1, "the exact quote"),))}
    assert annotate_claims(answer, results) == answer
    shown = annotate_claims(answer, results, show_evidence=True).splitlines()
    assert shown[-1] == '      evidence [1]: "the exact quote"'


def test_annotate_shows_rejected_quotes_when_requested():
    answer = "Intro.\n1. A [1]."
    results = {
        1: Result(
            "UNVERIFIED",
            "the checker's quote was not found in the source",
            (),
            ((1, "this quote was fabricated"),),
        )
    }
    shown = annotate_claims(answer, results, show_evidence=True).splitlines()
    assert shown[-1] == '      rejected [1]: "this quote was fabricated"'


def test_summarize_verdicts_counts_every_category():
    results = {
        1: Result("SUPPORTED", ""),
        2: Result("PARTIAL", ""),
        3: Result("UNVERIFIED", ""),
        4: Result("UNSUPPORTED", ""),
    }
    assert summarize_verdicts(5, results) == (
        "Citation check: 1 supported, 1 partial, 1 unverified, 1 unsupported, 1 unchecked."
    )


def test_parse_judgements_accepts_claim_prefix_bullets_and_bold():
    reply = (
        'Claim 1|SUPPORTED|[1] "quote one here"\n'
        '- 2: **PARTIAL** | [1] "quote two here"\n'
        '**3**|UNSUPPORTED|NONE'
    )
    parsed = parse_judgements(reply)
    assert parsed[1] == Judgement("SUPPORTED", {1: "quote one here"})
    assert parsed[2] == Judgement("PARTIAL", {1: "quote two here"})
    assert parsed[3] == Judgement("UNSUPPORTED", {})


def test_parse_judgements_ignores_prose_lines():
    assert parse_judgements("Here is my analysis of the claims.") == {}


def test_apply_evidence_accepts_quote_from_full_text_excerpt():
    claims = ["1. Residual links help [1]."]
    excerpt = "In section four we show that skip pathways cut smoothing error sharply."
    judgements = {1: Judgement("SUPPORTED", {1: "skip pathways cut smoothing error sharply"})}
    without = apply_evidence(claims, SOURCES, judgements)[1]
    with_text = apply_evidence(
        claims, SOURCES, judgements, extra_text={SOURCES[0].url: excerpt}
    )[1]
    assert without.verdict == "UNVERIFIED"
    assert with_text.verdict == "SUPPORTED"
