"""Vector store: the only module allowed to talk to ChromaDB directly."""

import logging
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "code_chunks"


class StoreError(Exception):
    """Raised when reading or writing the vector store fails."""


def get_collection() -> Any:
    """Open (or create) the persistent code_chunks collection in chroma_db/."""
    try:
        client = chromadb.PersistentClient(path=str(settings.chroma_db_dir), settings=ChromaSettings(anonymized_telemetry=False))
        return client.get_or_create_collection(name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
    except Exception as exc:
        raise StoreError(f"Failed to open ChromaDB collection: {exc}") from exc


def add_chunks(chunks: list[dict[str, Any]]) -> int:
    """Upsert chunks by content-hash id; returns how many were written."""
    if not chunks:
        return 0
    collection = get_collection()
    collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[{k: c[k] for k in ("file", "name", "language", "start_line", "end_line", "parent_id") if c.get(k) is not None} for c in chunks],
    )
    logger.info("Upserted %d chunks into %s", len(chunks), COLLECTION_NAME)
    return len(chunks)


def count() -> int:
    """Return the total number of stored chunks (used by verification checks)."""
    return get_collection().count()


def get_by_id(chunk_id: str) -> dict[str, Any] | None:
    """Fetch one chunk by id, or None if it is not stored."""
    result = get_collection().get(ids=[chunk_id], include=["documents", "metadatas"])
    if not result["ids"]:
        return None
    return {"id": result["ids"][0], "text": result["documents"][0], "metadata": result["metadatas"][0]}
