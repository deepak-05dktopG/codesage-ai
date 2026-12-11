"""GitHub operations: push the agent branch and open a pull request for human review."""

import logging
from pathlib import Path

from git import Repo
from github import Github, GithubException

from app.config import settings

logger = logging.getLogger(__name__)


class GitHubError(Exception):
    """Raised when pushing or opening a pull request fails."""


def push_branch(repo_path: Path, branch_name: str, repo_url: str) -> str:
    """Push branch_name to origin using the token from config; returns the push URL (token stripped)."""
    repo = Repo(repo_path.resolve())
    if not settings.github_token:
        raise GitHubError("GITHUB_TOKEN is empty in .env; cannot push.")    # Push straight to the token URL as a one-off credential, never written to the remote config.
    push_url = repo_url.replace("https://", f"https://x-access-token:{settings.github_token}@")
    try:
        repo.git.push(push_url, f"{branch_name}:{branch_name}")
    except Exception as exc:
        raise GitHubError(f"Failed to push branch {branch_name} (check token validity and repo permissions)") from exc
    logger.info("Pushed branch %s to origin", branch_name)
    return f"https://github.com/{_repo_slug(repo_url)}/tree/{branch_name}"


def create_pull_request(repo_url: str, branch_name: str, title: str, body: str) -> str:
    """Open a PR from branch_name into the repo's default branch; returns the PR URL."""
    if not settings.github_token:
        raise GitHubError("GITHUB_TOKEN is empty in .env; cannot open a pull request.")
    try:
        gh = Github(settings.github_token)
        repo = gh.get_repo(_repo_slug(repo_url))
        comparison = repo.compare(repo.default_branch, branch_name)
        if comparison.total_commits == 0:
            raise GitHubError(f"Branch {branch_name} has no commits ahead of {repo.default_branch}; nothing to review.")
        pr = repo.create_pull(title=title, body=body, head=branch_name, base=repo.default_branch)
    except GithubException as exc:
        raise GitHubError(f"Failed to create pull request: {exc.data}") from exc
    logger.info("Opened pull request: %s", pr.html_url)
    return pr.html_url


def _repo_slug(repo_url: str) -> str:
    """Extract owner/name from an HTTPS or SSH GitHub URL so PyGithub can find the repo."""
    slug = repo_url.removeprefix("https://github.com/").removeprefix("git@github.com:")
    return slug.removesuffix(".git")
