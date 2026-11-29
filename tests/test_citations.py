from researchos.agents.citations import (
    annotate_claims,
    cited_numbers,
    extract_claims,
    parse_verdicts,
    renumber_citations,
    summarize_verdicts,
)
from researchos.models import Paper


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


def test_parse_verdicts_reads_valid_lines_and_ignores_noise():
    reply = "1|SUPPORTED|states it\n2 | partial | broader claim\nnoise here\n3|UNSUPPORTED"
    assert parse_verdicts(reply) == {
        1: ("SUPPORTED", "states it"),
        2: ("PARTIAL", "broader claim"),
        3: ("UNSUPPORTED", ""),
    }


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
