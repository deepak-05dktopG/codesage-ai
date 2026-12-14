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
    """Upsert chunks by content-hash id, deduplicating identical content; returns how many were written."""
    if not chunks:
        return 0
    by_id: dict[str, dict[str, Any]] = {c["id"]: c for c in chunks}
    collection = get_collection()
    collection.upsert(
        ids=list(by_id),
        documents=[c["text"] for c in by_id.values()],
        metadatas=[{k: c[k] for k in ("file", "name", "language", "start_line", "end_line", "parent_id", "repo_id") if c.get(k) is not None} for c in by_id.values()],
    )
    logger.info("Upserted %d chunks into %s", len(by_id), COLLECTION_NAME)
    return len(by_id)


def count() -> int:
    """Return the total number of stored chunks (used by verification checks)."""
    return get_collection().count()


def get_by_id(chunk_id: str) -> dict[str, Any] | None:
    """Fetch one chunk by id, or None if it is not stored."""
    result = get_collection().get(ids=[chunk_id], include=["documents", "metadatas"])
    if not result["ids"]:
        return None
    return {"id": result["ids"][0], "text": result["documents"][0], "metadata": result["metadatas"][0]}


def delete_repo_chunks(repo_id: str) -> int:
    """Delete every stored chunk belonging to one repository; returns how many were removed."""
    collection = get_collection()
    result = collection.get(where={"repo_id": repo_id}, include=[])
    ids = result["ids"]
    if not ids:
        logger.info("No stored chunks found for repo %s", repo_id)
        return 0
    collection.delete(ids=ids)
    logger.info("Deleted %d chunks for repo %s", len(ids), repo_id)
    return len(ids)


def get_repo_chunk_index(repo_id: str) -> dict[str, list[str]]:
    """Return {file_path: [chunk_ids]} for one repository, used to detect stale chunks on re-index."""
    result = get_collection().get(where={"repo_id": repo_id}, include=["metadatas"])
    index: dict[str, list[str]] = {}
    for chunk_id, metadata in zip(result["ids"], result["metadatas"]):
        index.setdefault(metadata.get("file", ""), []).append(chunk_id)
    return index


def delete_ids(chunk_ids: list[str]) -> int:
    """Delete specific chunks by id; returns how many were removed."""
    if not chunk_ids:
        return 0
    get_collection().delete(ids=chunk_ids)
    logger.info("Deleted %d stale chunks", len(chunk_ids))
    return len(chunk_ids)
