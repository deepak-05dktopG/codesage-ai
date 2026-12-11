"""Agent workflow: apply a change to a new branch, validate it, and support safe diff checking."""

import logging
from pathlib import Path

from git import Repo
from git.exc import GitCommandError

logger = logging.getLogger(__name__)


class WorkflowError(Exception):
    """Raised when applying a change or running the workflow fails."""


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
