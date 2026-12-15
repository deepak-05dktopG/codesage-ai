"""Indexing pipeline: clones a GitHub repo, chunks its source files and stores them."""

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Any, Callable

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError, NoSuchPathError
 
from app.chunker import SUPPORTED_LANGUAGES, chunk_file, is_text_file
from app.config import settings
from app.store import add_chunks, delete_ids, delete_repo_chunks, get_repo_chunk_index

logger = logging.getLogger(__name__)

# Directories and file patterns we never index, per project rules.
EXCLUDED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", "chroma_db"}
EXCLUDED_SUFFIXES = {".lock", ".env", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".exe", ".dll", ".so", ".bin", ".whl", ".pyc"}
EXCLUDED_NAMES = {"package-lock.json", "yarn.lock", "poetry.lock", "Pipfile.lock", ".env", ".gitignore", ".DS_Store"}


class IndexerError(Exception):
    """Raised when cloning or indexing a repository fails."""


def index_repo(repo_url: str, repo_id: str, refresh: bool = True) -> int:
    """Clone (or reuse) a repo, chunk every supported source file and store the chunks; prunes chunks of deleted files."""
    repo_path = clone_repo(repo_url, repo_id)
    if refresh:
        pull_latest(repo_path)
    stale_index = get_repo_chunk_index(repo_id)  # {file: [chunk_ids]} snapshot before the walk
    total = 0
    seen_files: set[str] = set()
    for file_path in _iter_source_files(repo_path):
        relative = file_path.relative_to(repo_path).as_posix()
        seen_files.add(relative)
        language = SUPPORTED_LANGUAGES.get(file_path.suffix)
        if not language and not is_text_file(file_path):
            logger.warning("Unsupported language for %s, using fixed-size fallback", file_path)
        try:
            chunks = chunk_file(file_path, language or "text")
        except Exception as exc:
            logger.warning("Skipping %s: chunking failed: %s", file_path, exc)
            continue
        for chunk in chunks:
            chunk["repo_id"] = repo_id
        summary = _file_summary_chunk(file_path, repo_path)
        if summary:
            summary["repo_id"] = repo_id
            chunks.append(summary)
        total += add_chunks(chunks)
    ghosts: list[str] = []
    for file_path, chunk_ids in stale_index.items():
        if file_path not in seen_files:
            ghosts.extend(chunk_ids)
    pruned = delete_ids(ghosts)
    logger.info("Indexed repo %s: %d chunks stored, %d stale chunks pruned", repo_id, total, pruned)
    return total


def unindex_repo(repo_id: str) -> int:
    """Remove a repository entirely: its stored chunks and its local clone; returns chunks deleted."""
    deleted = delete_repo_chunks(repo_id)
    repo_path = settings.repos_dir / repo_id
    if repo_path.exists():
        shutil.rmtree(repo_path, ignore_errors=True)
        logger.info("Removed local clone at %s", repo_path)
    else:
        logger.info("No local clone found for repo %s", repo_id)
    return deleted


def _file_summary_chunk(file_path: Path, repo_path: Path) -> dict[str, Any] | None:
    """Build one small 'repo map' chunk per file (path + first lines) so the LLM can discover any file."""
    try:
        relative = file_path.relative_to(repo_path).as_posix()
        lines = file_path.read_text(encoding="utf-8", errors="ignore").split("\n")
    except (OSError, ValueError):
        return None
    preview = "\n".join(lines[:20])[:800]
    text = f"File listing entry: {relative} ({len(lines)} lines). First lines:\n{preview}"
    chunk_id = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {"id": chunk_id, "parent_id": None, "text": text, "file": relative, "name": file_path.name, "language": "map", "start_line": 1, "end_line": min(20, len(lines))}


def pull_latest(repo_path: Path) -> None:
    """Update the local clone from the remote default branch so indexing reflects upstream merges."""
    repo = Repo(repo_path.resolve())
    default = repo.remote("origin").refs.HEAD.reference.remote_head  # e.g. 'main' or 'master'
    repo.git.fetch("--all", "--prune")
    repo.git.checkout(default)
    repo.git.reset("--hard", f"origin/{default}")  # local clones are disposable; remote state is truth
    logger.info("Reset %s to origin/%s", repo_path.name, default)


def iter_indexable_files(repo_path: Path):
    """Public alias: yield every file in the repo that passes the exclusion rules."""
    return _iter_source_files(repo_path)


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
