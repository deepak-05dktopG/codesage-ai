"""FastAPI entry point: routes only, all business logic lives in other modules."""

import logging

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import settings
from app.github_client import GitHubError
from app.indexer import IndexerError, index_repo, unindex_repo
from app.llm import LLMError
from app.retriever import RetrieverError, search
from app.workflow import WorkflowError, run_task

logger = logging.getLogger(__name__)

app = FastAPI(title=settings.app_name)


class IndexRequest(BaseModel):
    """Request body for POST /index."""
  
    repo_url: str = Field(min_length=10)
    repo_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class TaskRequest(BaseModel):
    """Request body for POST /tasks."""
    repo_url: str = Field(min_length=10)
    repo_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    task: str = Field(min_length=5)


@app.get("/health")
def health() -> dict[str, str]:
    """Return service status so callers (and Swagger) can verify the app is up."""
    return {"status": "ok"}

 
@app.post("/index", status_code=201)
def index(request: IndexRequest) -> dict[str, object]:
    """Clone and index a repository; returns the number of chunks stored."""
    try:
        stored = index_repo(request.repo_url, request.repo_id)
        return {"repo_id": request.repo_id, "chunks": stored}
    except IndexerError as exc:
        logger.error("Index endpoint failed: %s", exc)
        raise HTTPException(status_code=500, detail="Indexing failed") from exc


@app.delete("/index/{repo_id}", status_code=200)
def remove_index(repo_id: str, all: bool = Query(default=False)) -> dict[str, object]:
    """Delete a repo's chunks and local clone; requires the explicit all=true flag (destructive)."""
    if not all:
        raise HTTPException(status_code=400, detail="This is a destructive action; pass all=true to confirm.")
    try:
        deleted = unindex_repo(repo_id)
        if deleted == 0:
            return {"repo_id": repo_id, "deleted_chunks": 0, "note": "repo not found in index"}
        return {"repo_id": repo_id, "deleted_chunks": deleted}
    except IndexerError as exc:
        logger.error("Delete endpoint failed: %s", exc)
        raise HTTPException(status_code=500, detail="Deletion failed") from exc


@app.get("/search")
def search_code(
    query: str = Query(min_length=1),
    k: int = Query(default=5, ge=1, le=50),
    repo_id: str | None = Query(default=None),
) -> dict[str, list[dict]]:
    """Search the indexed code and return the top-k chunks with text and metadata."""
    try:
        return {"results": search(query, k, repo_id)}
    except RetrieverError as exc:
        logger.error("Search endpoint failed: %s", exc)
        raise HTTPException(status_code=500, detail="Search failed") from exc


@app.post("/tasks", status_code=201)
def create_task(request: TaskRequest) -> dict[str, object]:
    """Run the agent loop for a task: scaffold mode for from-scratch builds, edit mode for changes to indexed code."""
    try:
        return run_task(request.repo_url, request.repo_id, request.task)
    except (WorkflowError, GitHubError, LLMError) as exc:
        logger.error("Task endpoint failed: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc