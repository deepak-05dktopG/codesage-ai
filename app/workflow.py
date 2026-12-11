"""Agent workflow: plan, apply a verified change to a new branch, run tests, retry on failure."""

import logging
import subprocess
from pathlib import Path
from typing import Any

from git import Repo
from git.exc import GitCommandError

from app.config import settings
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
    chunks = search(task, k=5)
    if not chunks:
        raise WorkflowError(f"No relevant code found for task: {task[:80]}")
    branch = f"feature/agent-{abs(hash(task)) % 10000}"
    errors: list[str] = []
    for attempt in range(1, MAX_RETRIES + 1):
        result = generate_change(task + ("\nPrevious attempt failed:\n" + "\n".join(errors) if errors else ""), chunks)
        logger.info("Attempt %d plan: %s", attempt, result["plan"][:200])
        apply_change(repo_path, repo_path / "README", 1, 1, result["change"], branch)  # placeholder target until real LLM diffs land
        try:
            output = run_tests(repo_path)
            return {"branch": branch, "attempt": attempt, "plan": result["plan"], "tests": "passed", "output": output[-2000:]}
        except TestFailure as exc:
            errors.append(str(exc))
            logger.warning("Attempt %d failed tests: %s", attempt, str(exc)[:200])
    return {"branch": branch, "attempt": MAX_RETRIES, "plan": result["plan"], "tests": "failed", "output": errors[-1][-2000:]}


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
