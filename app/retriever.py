"""Retrieval: exposes search(query, k) — the only entry point callers use to query the index."""

import logging
from typing import Any

from app.store import get_collection

logger = logging.getLogger(__name__)


class RetrieverError(Exception):
    """Raised when a search query fails."""


def search(query: str, k: int = 5) -> list[dict[str, Any]]:
    """Return the top-k chunks matching the query, each with text and metadata (never raw vectors)."""
    if not query.strip():
        return []
    k = max(1, k)
    try:
        result = get_collection().query(query_texts=[query], n_results=k, include=["documents", "metadatas", "distances"])
    except Exception as exc:
        raise RetrieverError(f"Search failed for query '{query[:50]}': {exc}") from exc
    hits: list[dict[str, Any]] = []
    for chunk_id, text, metadata, distance in zip(result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]):
        hits.append({"id": chunk_id, "text": text, "distance": distance, **metadata})
    return hits
