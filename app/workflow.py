"""Agent workflow: plan, apply a verified change to a new branch, run tests, retry on failure."""

import logging
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from git import Repo
from git.exc import GitCommandError

from app.config import settings
from app.github_client import create_pull_request, push_branch
from app.indexer import iter_indexable_files
from app.llm import generate_change
from app.retriever import search

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


class WorkflowError(Exception):
    """Raised when applying a change or running the workflow fails."""


class TestFailure(Exception):
    """Raised when the target repo's tests fail; carries the output for the LLM retry."""


def run_task(repo_url: str, repo_id: str, task: str) -> dict[str, Any]:
    """Run the full loop: retrieve, plan, apply, test — retrying up to MAX_RETRIES on test failure."""
    repo_path = (settings.repos_dir / repo_id).resolve()
    if not (repo_path / ".git").exists():
        raise WorkflowError(f"Repo {repo_id} is not cloned/indexed yet; call /index first.")
    chunks = search(task, k=5, repo_id=repo_id)
    if not chunks:
        raise WorkflowError(f"No relevant code found for task: {task[:80]}")
    branch = f"feature/agent-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    errors: list[str] = []
    repo_map = _build_repo_map(repo_path)
    for attempt in range(1, MAX_RETRIES + 1):
        result = generate_change(task, chunks, previous_errors=errors, repo_map=repo_map)
        logger.info("Attempt %d plan: %s", attempt, result["plan"][:200])
        try:
            if result["mode"] == "create":
                _create_file(repo_path, result["target_file"], result["new_code"], branch)
            elif result["mode"] == "delete":
                _delete_file(repo_path, result["target_file"], branch)
            else:
                target = repo_path / result["target_file"]
                apply_change(repo_path, target, result["start_line"], result["end_line"], result["new_code"], branch)
        except WorkflowError as exc:
            errors.append(f"apply failed: {exc}")
            logger.warning("Attempt %d failed to apply: %s", attempt, exc)
            continue
        try:
            output = run_tests(repo_path)
            if not _branch_has_commits(repo_path, branch):
                raise WorkflowError("No new commits were produced on the branch; nothing to open a PR for.")
            push_branch(repo_path, branch, repo_url)
            pr_url = create_pull_request(repo_url, branch, f"Agent: {task[:60]}", f"Automated change by codesage-ai.\n\nPlan:\n{result['plan']}\n\nPlease review.")
            return {"branch": branch, "attempt": attempt, "plan": result["plan"], "tests": "passed", "pull_request": pr_url}
        except TestFailure as exc:
            errors.append(str(exc))
            logger.warning("Attempt %d failed tests: %s", attempt, str(exc)[:200])
    return {"branch": branch, "attempt": MAX_RETRIES, "plan": result.get("plan", ""), "tests": "failed", "output": errors[-1][-2000:] if errors else "unknown"}


def _branch_has_commits(repo_path: Path, branch_name: str) -> bool:
    """Check that the branch has at least one commit not present on the remote default branch."""
    repo = Repo(repo_path.resolve())
    remote_ref = f"origin/{repo.active_branch.name}"  # the default branch the clone started on
    try:
        count = repo.git.rev_list(f"{remote_ref}..{branch_name}", "--count")
    except GitCommandError:
        return True  # cannot compare; let GitHub decide
    return count != "0"


def _build_repo_map(repo_path: Path, limit: int = 200) -> list[str]:
    """List repo files (relative paths + line counts) so the LLM can choose real targets, including new ones."""
    entries: list[str] = []
    for path in iter_indexable_files(repo_path):
        try:
            relative = path.relative_to(repo_path).as_posix()
            line_count = len(path.read_text(encoding="utf-8", errors="ignore").split("\n"))
        except (OSError, ValueError):
            continue
        entries.append(f"{relative} ({line_count} lines)")
        if len(entries) >= limit:
            break
    return entries


def _create_file(repo_path: Path, relative_path: str, content: str, branch_name: str) -> str:
    """Write a brand-new file and commit it on the agent branch; refuses to overwrite existing files."""
    repo = Repo(repo_path.resolve())
    target = (repo_path / relative_path).resolve()
    if not target.is_relative_to(repo_path):
        raise WorkflowError(f"Refusing to create file outside the repo: {relative_path}")
    if target.exists():
        raise WorkflowError(f"Cannot create {relative_path}: it already exists (use edit mode).")
    if repo.is_dirty(untracked_files=False):
        raise WorkflowError(f"Repo at {repo_path} has uncommitted changes; refusing to create files on top.")
    if branch_name not in [h.name for h in repo.heads]:
        repo.git.checkout("-b", branch_name)
    else:
        repo.git.checkout(branch_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.rstrip("\n") + "\n", encoding="utf-8")
    repo.git.add(target.relative_to(repo.working_dir).as_posix())
    repo.git.commit("-m", f"feat: create {relative_path}")
    logger.info("Created new file %s on branch %s", relative_path, branch_name)
    return branch_name


def _delete_file(repo_path: Path, relative_path: str, branch_name: str) -> str:
    """Remove a file and commit the deletion on the agent branch, refusing when the file is still referenced."""
    repo = Repo(repo_path.resolve())
    target = (repo_path / relative_path).resolve()
    if not target.is_relative_to(repo_path):
        raise WorkflowError(f"Refusing to delete file outside the repo: {relative_path}")
    if not target.is_file():
        raise WorkflowError(f"Cannot delete {relative_path}: it does not exist in the repo.")
    referencing = _find_references(repo_path, relative_path)
    if referencing:
        raise WorkflowError(f"Cannot delete {relative_path}: it is still referenced in {', '.join(referencing[:5])}. Update those files first, then delete it.")
    if repo.is_dirty(untracked_files=False):
        raise WorkflowError(f"Repo at {repo_path} has uncommitted changes; refusing to delete files on top.")
    if branch_name not in [h.name for h in repo.heads]:
        repo.git.checkout("-b", branch_name)
    else:
        repo.git.checkout(branch_name)
    repo.git.rm(relative_path)
    repo.git.commit("-m", f"chore: delete {relative_path}")
    logger.info("Deleted file %s on branch %s", relative_path, branch_name)
    return branch_name


def _find_references(repo_path: Path, relative_path: str) -> list[str]:
    """Find repo files that mention the doomed file's module or stem, so deletions never orphan imports."""
    stem = Path(relative_path).stem
    referencing: list[str] = []
    for path in iter_indexable_files(repo_path):
        candidate = path.relative_to(repo_path).as_posix()
        if candidate == relative_path:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if stem in content:
            referencing.append(candidate)
    return referencing


def run_tests(repo_path: Path) -> str:
    """Run pytest inside the target repo; return output on pass, raise TestFailure with output on fail."""
    if not any(repo_path.rglob("test_*.py")) and not (repo_path / "tests").exists():
        logger.warning("No tests found in %s; treating as pass", repo_path)
        return "no tests found"
    result = subprocess.run(["pytest", "-q", "--no-header", "-x"], cwd=repo_path, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="ignore")
    output = (result.stdout or "") + (result.stderr or "")
    if result.returncode == 5:  # pytest: no tests collected
        logger.warning("pytest collected no tests in %s; treating as pass", repo_path)
        return output or "no tests collected"
    if result.returncode != 0:
        raise TestFailure(output[-4000:])
    return output


def apply_change(repo_path: Path, target_file: Path, start_line: int, end_line: int, new_text: str, branch_name: str) -> str:
    """Replace lines start_line..end_line in target_file with new_text on a new branch; returns the branch name."""
    repo = Repo(repo_path.resolve())
    target_file = target_file.resolve()
    if not target_file.is_relative_to(repo.working_dir):
        raise WorkflowError(f"{target_file} is not inside the repo at {repo.working_dir}.")
    if repo.is_dirty(untracked_files=False):
        raise WorkflowError(f"Repo at {repo_path} has uncommitted changes; refusing to apply changes on top.")
    if branch_name not in [h.name for h in repo.heads]:
        repo.git.checkout("-b", branch_name)
    else:
        repo.git.checkout(branch_name)

    relative = target_file.relative_to(repo.working_dir).as_posix()
    lines = _read_lines(target_file)
    if start_line < 1 or end_line > len(lines) or start_line > end_line + 1:
        raise WorkflowError(f"Line range {start_line}-{end_line} is outside file {target_file} ({len(lines)} lines).")
    updated = lines[: start_line - 1] + new_text.split("\n") + lines[end_line:]
    # Strip trailing blank lines, then end with exactly one newline (keeps git diff --check happy).
    target_file.write_text("\n".join(updated).rstrip("\n") + "\n", encoding="utf-8")

    diff = repo.git.diff()
    if not diff.strip():
        logger.info("No effective change on %s after applying; nothing to commit", relative)
        return branch_name  # re-run on an already-applied change: nothing to do
    try:
        repo.git.diff("--check")  # rejects whitespace errors / conflict markers in our edit
        repo.git.add(relative)
        repo.git.commit("-m", f"feat: apply agent change to {target_file.name}")
    except GitCommandError as exc:
        repo.git.checkout("--", relative)  # discard the bad change before raising
        raise WorkflowError(f"Change to {relative} failed validation, reverted: {exc}") from exc
    logger.info("Applied change to %s on branch %s", relative, branch_name)
    return branch_name


def check_llm_diff(repo_path: Path, diff_text: str) -> None:
    """Validate an LLM-supplied unified diff against the committed state with git apply --check (rule 7)."""
    repo = Repo(repo_path.resolve())
    if not diff_text.strip():
        raise WorkflowError("LLM produced an empty diff.")
    if not diff_text.endswith("\n"):
        diff_text += "\n"  # git patches must end with a newline
    patch_file = Path(repo.git_dir) / "codesage_check.patch"
    try:
        patch_file.write_text(diff_text, encoding="utf-8")
        repo.git.apply("--check", str(patch_file))
    except GitCommandError as exc:
        raise WorkflowError(f"LLM diff failed git apply --check: {exc}") from exc
    finally:
        patch_file.unlink(missing_ok=True)


def _read_lines(target_file: Path) -> list[str]:
    """Read a file in text mode and split on newlines only, so line numbers stay consistent."""
    return target_file.read_text(encoding="utf-8", errors="ignore").split("\n")
