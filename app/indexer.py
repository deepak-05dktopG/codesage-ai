"""Indexing pipeline: clones a GitHub repo locally so it can be chunked and stored."""

import logging
from pathlib import Path
from typing import Callable

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError, NoSuchPathError

from app.config import settings

logger = logging.getLogger(__name__)


class IndexerError(Exception):
    """Raised when cloning or indexing a repository fails."""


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
