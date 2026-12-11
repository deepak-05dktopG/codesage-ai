"""FastAPI entry point: routes only, all business logic lives in other modules."""

import logging

from fastapi import FastAPI, HTTPException, Query

from app.config import settings
from app.retriever import RetrieverError, search

logger = logging.getLogger(__name__)

app = FastAPI(title=settings.app_name)


@app.get("/health")
def health() -> dict[str, str]:
    """Return service status so callers (and Swagger) can verify the app is up."""
    return {"status": "ok"}


@app.get("/search")
def search_code(
    query: str = Query(min_length=1),
    k: int = Query(default=5, ge=1, le=50),
) -> dict[str, list[dict]]:
    """Search the indexed code and return the top-k chunks with text and metadata."""
    try:
        return {"results": search(query, k)}
    except RetrieverError as exc:
        logger.error("Search endpoint failed: %s", exc)
        raise HTTPException(status_code=500, detail="Search failed") from exc