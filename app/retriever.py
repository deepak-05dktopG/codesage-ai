"""Retrieval: exposes search(query, k) — hybrid vector + keyword search fused into one ranked list."""

import logging
from typing import Any

from app.store import get_collection

logger = logging.getLogger(__name__)

# Reciprocal rank fusion constant: higher values give lower-ranked lists more influence.
RRF_K = 60


class RetrieverError(Exception):
    """Raised when a search query fails."""


def search(query: str, k: int = 5, repo_id: str | None = None) -> list[dict[str, Any]]:
    """Return the top-k chunks matching the query after fusing vector and keyword results (k = total)."""
    if not query.strip():
        return []
    k = max(1, k)
    where = {"repo_id": repo_id} if repo_id else None
    try:
        vector_hits = _vector_search(query, k, where)
        keyword_hits = _keyword_search(query, k, where)
        return _fuse(vector_hits, keyword_hits, k)
    except RetrieverError:
        raise
    except Exception as exc:
        raise RetrieverError(f"Search failed for query '{query[:50]}': {exc}") from exc


def _vector_search(query: str, k: int, where: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Run a semantic similarity query, optionally scoped to one repo, and return hits."""
    result = get_collection().query(query_texts=[query], n_results=k, where=where, include=["documents", "metadatas", "distances"])
    hits: list[dict[str, Any]] = []
    for chunk_id, text, metadata, distance in zip(result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]):
        hits.append({"id": chunk_id, "text": text, "distance": distance, **metadata})
    return hits


def _keyword_search(query: str, k: int, where: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Find chunks whose text contains the query's exact terms, optionally scoped to one repo."""
    terms = [t for t in query.replace("(", " ").replace(")", " ").split() if len(t) >= 3]
    if not terms:
        return []
    result = get_collection().get(where=where, include=["documents", "metadatas"])
    hits: list[dict[str, Any]] = []
    for chunk_id, text, metadata in zip(result["ids"], result["documents"], result["metadatas"]):
        matched = sum(1 for term in terms if term.lower() in text.lower())
        if matched:
            hits.append({"id": chunk_id, "text": text, "matched_terms": matched, **metadata})
    hits.sort(key=lambda h: h["matched_terms"], reverse=True)
    return hits[:k]


def _fuse(vector_hits: list[dict[str, Any]], keyword_hits: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """Fuse two ranked lists with reciprocal rank fusion and return the top-k total results."""
    scores: dict[str, float] = {}
    fused: dict[str, dict[str, Any]] = {}
    for rank, hit in enumerate(vector_hits):
        scores[hit["id"]] = scores.get(hit["id"], 0.0) + 1.0 / (RRF_K + rank + 1)
        fused[hit["id"]] = hit
    for rank, hit in enumerate(keyword_hits):
        scores[hit["id"]] = scores.get(hit["id"], 0.0) + 1.0 / (RRF_K + rank + 1)
        fused.setdefault(hit["id"], hit)
    ranked_ids = sorted(scores, key=scores.get, reverse=True)
    return [fused[chunk_id] for chunk_id in ranked_ids[:k]]
