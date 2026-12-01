import pytest

from researchos.processing.chunking import (
    Chunk,
    parse_chunks,
    section_tag,
    split_chunks,
)


def test_parse_chunks_tags_each_section():
    text = (
        "Abstract\n"
        "We study graph smoothing.\n"
        "1 Introduction\n"
        "Smoothing matters.\n"
        "2 Method\n"
        "We add residual paths.\n"
        "3 Experiments\n"
        "It works on Cora.\n"
        "4 Conclusion\n"
        "We conclude.\n"
    )
    chunks = parse_chunks(text)
    assert [chunk.section for chunk in chunks] == [
        "abstract",
        "other",
        "method",
        "experiments",
        "conclusion",
    ]
    assert [chunk.index for chunk in chunks] == [0, 1, 2, 3, 4]
    assert chunks[2].heading == "2 method"


def test_section_tag_prefers_results_over_a_method_word():
    assert section_tag("evaluation methodology") == "experiments"
    assert section_tag("related work: approaches") == "other"
    assert section_tag("the proposed model") == "method"
    assert section_tag("") == "other"


def test_chunks_respect_the_size_limit():
    text = "Method\n" + " ".join(["word"] * 300)
    chunks = parse_chunks(text, size=200, overlap=30)
    assert chunks
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert chunks[0].section == "method"


def test_consecutive_chunks_share_an_overlap():
    words = [f"w{i}" for i in range(200)]
    text = " ".join(words)
    chunks = split_chunks(text, size=100, overlap=40)
    assert len(chunks) > 1
    # A word-aligned suffix of one chunk is the prefix of the next.
    first = chunks[0].split(" ")
    second = chunks[1].split(" ")
    shared = 0
    for length in range(1, min(len(first), len(second)) + 1):
        if first[-length:] == second[:length]:
            shared = length
    assert shared >= 2
    assert second[shared] not in first
    # Nothing is lost at the end of the document.
    assert words[-1] in chunks[-1]


def test_split_chunks_tolerates_an_overlap_larger_than_the_chunk():
    chunks = split_chunks(" ".join(["word"] * 50), size=20, overlap=500)
    assert chunks
    assert all(len(chunk) <= 20 for chunk in chunks)
    assert len(chunks) < 50  # still advances instead of looping forever


def test_parse_chunks_drops_the_bibliography():
    body = "Method\n" + "graph smoothing " * 40
    text = body + "\nReferences\n[1] A paper about smoothing.\n"
    chunks = parse_chunks(text)
    assert chunks
    assert all("[1] A paper" not in chunk.text for chunk in chunks)


def test_parse_chunks_of_empty_text_is_empty():
    assert parse_chunks("") == []


def test_split_chunks_rejects_a_nonpositive_size():
    with pytest.raises(ValueError):
        split_chunks("some text", size=0)


def test_chunk_is_frozen():
    chunk = Chunk(index=0, section="method", heading="method", text="x")
    with pytest.raises(Exception):
        chunk.text = "y"
