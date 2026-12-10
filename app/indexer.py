"""Indexing pipeline: clones a GitHub repo, chunks its source files and stores them."""

import logging
from pathlib import Path
from typing import Callable

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError, NoSuchPathError

from app.chunker import SUPPORTED_LANGUAGES, chunk_file
from app.config import settings
from app.store import add_chunks

logger = logging.getLogger(__name__)

# Directories and file patterns we never index, per project rules.
EXCLUDED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", "chroma_db"}
EXCLUDED_SUFFIXES = {".lock", ".env", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".exe", ".dll", ".so", ".bin", ".whl", ".pyc"}
EXCLUDED_NAMES = {"package-lock.json", "yarn.lock", "poetry.lock", "Pipfile.lock", ".env", ".gitignore", ".DS_Store"}


class IndexerError(Exception):
    """Raised when cloning or indexing a repository fails."""


def index_repo(repo_url: str, repo_id: str) -> int:
    """Clone (or reuse) a repo, chunk every supported source file and store the chunks; returns total stored."""
    repo_path = clone_repo(repo_url, repo_id)
    total = 0
    for file_path in _iter_source_files(repo_path):
        language = SUPPORTED_LANGUAGES.get(file_path.suffix)
        if not language:
            logger.warning("Unsupported language for %s, using fixed-size fallback", file_path)
        try:
            chunks = chunk_file(file_path, language or file_path.suffix.lstrip(".") or "text")
        except Exception as exc:
            logger.warning("Skipping %s: chunking failed: %s", file_path, exc)
            continue
        total += add_chunks(chunks)
    logger.info("Indexed repo %s: %d chunks stored", repo_id, total)
    return total


def _iter_source_files(repo_path: Path):
    """Yield every file in the repo that passes the exclusion rules, as pathlib paths."""
    for path in repo_path.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.suffix in EXCLUDED_SUFFIXES or path.name in EXCLUDED_NAMES:
            continue
        yield path


def clone_repo(repo_url: str, repo_id: str, progress: Callable[[str], None] | None = None) -> Path:
    """Clone repo_url into repos/<repo_id>, or return the existing path to avoid re-downloading."""
    dest: Path = settings.repos_dir / repo_id
    if dest.exists() and (dest / ".git").exists():
        logger.info("Repo %s already cloned at %s", repo_id, dest)
        return dest
    try:
        settings.repos_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Cloning %s into %s", repo_url, dest)
        Repo.clone_from(repo_url, dest)
        return dest
    except (GitCommandError, InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise IndexerError(f"Failed to clone {repo_url}: {exc}") from exc
