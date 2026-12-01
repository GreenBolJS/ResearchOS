"""Stage two of full-text retrieval: hybrid ranking over section-tagged chunks.

Stage one is `researchos.processing.chunking.parse_chunks`. This module scores
every chunk of every downloaded paper with a blend of BM25 (lexical) and dense
sentence embeddings, multiplies by a section weight, and keeps the best passages
per paper.

The dense side uses sentence-transformers; `all-MiniLM-L6-v2` is the default
because it is small and runs on CPU. Tests inject a fake embedder, and a run
without the model or its dependencies degrades to BM25-only with a warning
instead of failing.
"""

import re
import sys
from dataclasses import dataclass
from typing import Protocol, Sequence

import requests

from researchos.processing.chunking import (
    CHUNK_CHARS,
    CHUNK_OVERLAP,
    Chunk,
    parse_chunks,
)

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
BM25_WEIGHT = 0.5
DENSE_WEIGHT = 0.5
PREVIEW_CHARS = 120

# Multipliers, not addends: a method chunk must be clearly better on text
# similarity to outrank an unrelated one, but ties break toward evidence.
SECTION_MULTIPLIERS = {
    "method": 1.30,
    "experiments": 1.25,
    "conclusion": 1.05,
    "other": 1.00,
    "abstract": 0.90,
}

TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    """Anything that can turn texts into vectors."""

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        ...


class SentenceTransformerEmbedder:
    """Lazy sentence-transformers wrapper; the model loads on first encode()."""

    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL):
        self.model_name = model_name
        self._model = None

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vectors = self._model.encode(
            list(texts), normalize_embeddings=True, show_progress_bar=False
        )
        return [[float(value) for value in vector] for vector in vectors]


def default_embedder() -> Embedder:
    """The embedder used when the caller does not inject one."""
    return SentenceTransformerEmbedder()


@dataclass(frozen=True)
class ScoredChunk:
    """One chunk with the scores that ranked it; serialized into run logs."""

    paper_url: str
    chunk: Chunk
    bm25: float
    dense: float
    section_multiplier: float
    score: float

    def to_dict(self) -> dict:
        return {
            "paper": self.paper_url,
            "chunk": self.chunk.index,
            "section": self.chunk.section,
            "heading": self.chunk.heading,
            "bm25": round(self.bm25, 4),
            "dense": round(self.dense, 4),
            "section_multiplier": self.section_multiplier,
            "score": round(self.score, 4),
            "preview": self.chunk.text[:PREVIEW_CHARS],
        }


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity of two vectors, 0.0 when either has no length."""
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (norm_a**0.5 * norm_b**0.5)


def _overlap_scores(
    corpus: Sequence[Sequence[str]], query: Sequence[str]
) -> list[float]:
    """Distinct keyword overlap, normalized to 0..1."""
    wanted = set(query)
    counts = [float(len(wanted & set(tokens))) for tokens in corpus]
    top = max(counts) if counts else 0.0
    if top <= 0.0:
        return [0.0] * len(corpus)
    return [count / top for count in counts]


def lexical_scores(corpus: Sequence[Sequence[str]], query: Sequence[str]) -> list[float]:
    """BM25 scores normalized to 0..1 across the corpus.

    BM25 IDF is unreliable on very small corpora: with one or two chunks every
    term appears in every document, IDF turns negative, and BM25 saturates to
    zero even for a perfect match. Negative scores are clamped, and when the
    whole corpus collapses to zero the lexical side falls back to distinct
    keyword overlap so a short paper can still be ranked. Without rank-bm25
    installed the same overlap score is used.
    """
    if not corpus or not query:
        return [0.0] * len(corpus)
    try:
        from rank_bm25 import BM25Okapi
    except ImportError:  # pragma: no cover - dependency is declared
        return _overlap_scores(corpus, query)

    raw = [
        float(score)
        for score in BM25Okapi([list(tokens) for tokens in corpus]).get_scores(
            list(query)
        )
    ]
    top = max(raw) if raw else 0.0
    if top <= 0.0:
        return _overlap_scores(corpus, query)
    return [max(0.0, score) / top for score in raw]


def dense_scores(chunks: Sequence[Chunk], question: str, embedder: Embedder | None) -> list[float]:
    """Cosine similarity per chunk, clamped at zero; zeros when embedding fails."""
    if embedder is None or not chunks:
        return [0.0] * len(chunks)
    try:
        vectors = embedder.encode([question] + [chunk.text for chunk in chunks])
    except (ImportError, OSError, RuntimeError, ValueError, requests.RequestException) as error:
        print(
            f"Warning: dense retrieval unavailable ({error}); using BM25 only",
            file=sys.stderr,
        )
        return [0.0] * len(chunks)
    if not vectors:
        return [0.0] * len(chunks)
    query_vector, chunk_vectors = vectors[0], vectors[1:]
    return [max(0.0, cosine(query_vector, vector)) for vector in chunk_vectors]


def resolve_embedder(embedder: Embedder | None) -> Embedder | None:
    """Use the injected embedder, else the default one; None means BM25 only."""
    if embedder is not None:
        return embedder
    try:
        return default_embedder()
    except (ImportError, OSError, RuntimeError) as error:  # pragma: no cover
        print(f"Warning: dense retrieval unavailable ({error}); using BM25 only", file=sys.stderr)
        return None


def hybrid_passages(
    texts: dict[str, str],
    question: str,
    count: int,
    size: int = CHUNK_CHARS,
    overlap: int = CHUNK_OVERLAP,
    embedder: Embedder | None = None,
    include_abstract: bool = False,
) -> tuple[dict[str, list[Chunk]], list[ScoredChunk]]:
    """Rank chunks from every paper and return up to `count` per paper.

    Returns ({paper url: chunks in document order}, every scored chunk). The
    scored rows include chunks that lost, so a run log can show why a passage
    was chosen. Chunks with no lexical or semantic signal score 0 and are never
    returned.
    """
    paper_order: list[str] = []
    candidates: list[tuple[str, Chunk]] = []
    for url, text in texts.items():
        for chunk in parse_chunks(text, size, overlap):
            if chunk.section == "abstract" and not include_abstract:
                continue  # the abstract is already part of the source text
            if url not in paper_order:
                paper_order.append(url)
            candidates.append((url, chunk))
    if not candidates:
        return {}, []

    corpus = [tokenize(chunk.text) for _, chunk in candidates]
    lexical = lexical_scores(corpus, tokenize(question))
    dense = dense_scores([chunk for _, chunk in candidates], question, resolve_embedder(embedder))

    scored: list[ScoredChunk] = []
    for (url, chunk), bm25, similarity in zip(candidates, lexical, dense):
        multiplier = SECTION_MULTIPLIERS.get(chunk.section, 1.0)
        score = (BM25_WEIGHT * bm25 + DENSE_WEIGHT * similarity) * multiplier
        scored.append(
            ScoredChunk(
                paper_url=url,
                chunk=chunk,
                bm25=bm25,
                dense=similarity,
                section_multiplier=multiplier,
                score=score,
            )
        )

    chosen: dict[str, list[Chunk]] = {}
    for url in paper_order:
        ranked = sorted(
            (row for row in scored if row.paper_url == url),
            key=lambda row: (-row.score, row.chunk.index),
        )
        kept = [row.chunk for row in ranked if row.score > 0][:count]
        if kept:
            chosen[url] = sorted(kept, key=lambda chunk: chunk.index)
    return chosen, scored
