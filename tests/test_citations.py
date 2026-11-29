from researchos.agents.citations import (
    Judgement,
    annotate_claims,
    apply_evidence,
    cited_numbers,
    extract_claims,
    normalize,
    parse_judgements,
    quote_in_text,
    renumber_citations,
    summarize_verdicts,
)
from researchos.models import Paper


def make_papers(count: int) -> list[Paper]:
    return [Paper(f"T{n}", ["Au"], "abstract", f"http://x/{n}") for n in range(1, count + 1)]


ABSTRACT = (
    "We propose residual connections and identity mapping within the "
    "aggregation process for recommendation models."
)
SOURCES = [
    Paper("Recsys GNN", ["A"], ABSTRACT, "http://x/1"),
    Paper("Other", ["B"], "Completely different words appear here today.", "http://x/2"),
]
GOOD_QUOTE = "residual connections and identity mapping within the aggregation process"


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


def test_parse_judgements_reads_valid_lines_and_ignores_noise():
    reply = (
        '1|SUPPORTED|BROAD|"a quote here"\n'
        "2 | partial | narrow | another quote\n"
        "noise here\n"
        "3|UNSUPPORTED|BROAD|NONE"
    )
    assert parse_judgements(reply) == {
        1: Judgement("SUPPORTED", "BROAD", "a quote here"),
        2: Judgement("PARTIAL", "NARROW", "another quote"),
        3: Judgement("UNSUPPORTED", "BROAD", ""),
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
    assert not quote_in_text("residual connections", ABSTRACT)


def test_apply_evidence_accepts_verified_broad_support():
    claims = ["1. Residual links help [1]."]
    judgements = {1: Judgement("SUPPORTED", "BROAD", GOOD_QUOTE)}
    assert apply_evidence(claims, SOURCES, judgements) == {1: ("SUPPORTED", "")}


def test_apply_evidence_downgrades_narrow_scope_to_partial():
    claims = ["1. Residual links help [1]."]
    judgements = {1: Judgement("SUPPORTED", "NARROW", GOOD_QUOTE)}
    verdict, reason = apply_evidence(claims, SOURCES, judgements)[1]
    assert verdict == "PARTIAL"
    assert "narrower" in reason


def test_apply_evidence_rejects_fabricated_quote():
    claims = ["1. Residual links help [1]."]
    judgements = {1: Judgement("SUPPORTED", "BROAD", "this sentence was never in the abstract")}
    assert apply_evidence(claims, SOURCES, judgements) == {
        1: ("UNSUPPORTED", "quote not found in cited source")
    }


def test_apply_evidence_rejects_quote_from_uncited_source():
    claims = ["1. Residual links help [2]."]  # cites source 2, quote is from source 1
    judgements = {1: Judgement("SUPPORTED", "BROAD", GOOD_QUOTE)}
    verdict, _ = apply_evidence(claims, SOURCES, judgements)[1]
    assert verdict == "UNSUPPORTED"


def test_apply_evidence_keeps_unsupported_and_skips_missing_judgements():
    claims = ["1. A [1].", "2. B [1]."]
    judgements = {1: Judgement("UNSUPPORTED", "BROAD", "")}
    assert apply_evidence(claims, SOURCES, judgements) == {1: ("UNSUPPORTED", "")}


def test_annotate_flags_only_weak_claims():
    answer = "Intro.\n1. A [1].\n2. B [2]."
    verdicts = {1: ("SUPPORTED", ""), 2: ("UNSUPPORTED", "wrong domain")}
    lines = annotate_claims(answer, verdicts).splitlines()
    assert lines[0] == "Intro."
    assert lines[1] == "1. A [1]."
    assert "NOT supported" in lines[2]
    assert "wrong domain" in lines[2]


def test_annotate_partial_without_reason():
    result = annotate_claims("1. A [1].", {1: ("PARTIAL", "")})
    assert result.endswith("(check: only partly supported by the cited source)")


def test_summarize_verdicts_counts_unchecked_claims():
    verdicts = {1: ("SUPPORTED", ""), 2: ("PARTIAL", ""), 3: ("UNSUPPORTED", "")}
    assert summarize_verdicts(4, verdicts) == (
        "Citation check: 1 supported, 1 partial, 1 unsupported, 1 unchecked."
    )
