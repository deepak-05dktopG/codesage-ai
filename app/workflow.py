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
from app.indexer import clone_repo, iter_indexable_files
from app.llm import LLMError, generate_change, generate_file, plan_scaffold
from app.retriever import search

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
MAX_SCAFFOLD_FILES = 15


class WorkflowError(Exception):
    """Raised when applying a change or running the workflow fails."""


class TestFailure(Exception):
    """Raised when the target repo's tests fail; carries the output for the LLM retry."""


def run_scaffold(repo_url: str, repo_id: str, task: str) -> dict[str, Any]:
    """Generate a set of new files for a from-scratch task and deliver them as a pull request."""
    repo_path = clone_repo(repo_url, repo_id)
    _reset_to_default(repo_path)
    if not _repo_has_commit(repo_path):
        raise WorkflowError("The target repository is completely empty; add at least one commit (e.g. a README) on GitHub before scaffolding.")
    plan = plan_scaffold(task)
    if len(plan["files"]) > MAX_SCAFFOLD_FILES:
        plan["files"] = plan["files"][:MAX_SCAFFOLD_FILES]
    logger.info("Scaffold plan: %s (%d files)", plan["summary"][:120], len(plan["files"]))
    branch = f"feature/scaffold-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    repo = Repo(repo_path.resolve())
    if repo.active_branch.name != branch:
        if branch not in [h.name for h in repo.heads]:
            repo.git.checkout("-b", branch)
        else:
            repo.git.checkout(branch)
    written: list[str] = []
    for i, entry in enumerate(plan["files"], 1):
        try:
            content = generate_file(task, entry["path"], entry["purpose"], plan["summary"], written)
            _create_file(repo_path, entry["path"], content, branch)
            written.append(f"{entry['path']} - {entry['purpose']}")
            logger.info("Scaffolded %d/%d: %s", i, len(plan["files"]), entry["path"])
        except (WorkflowError, LLMError) as exc:
            logger.warning("Skipped %s: %s", entry["path"], exc)
    if not written:
        raise WorkflowError("Scaffold failed: no files could be generated.")
    output = run_tests(repo_path)
    push_branch(repo_path, branch, repo_url)
    pr_body = f"Automated scaffold by codesage-ai.\n\nTask: {task}\n\nProject summary:\n{plan['summary']}\n\nFiles created:\n" + "\n".join(f"- {p}" for p in written)
    pr_url = create_pull_request(repo_url, branch, f"Scaffold: {task[:60]}", pr_body)
    return {"branch": branch, "files_created": len(written), "plan": plan["summary"], "tests": output, "pull_request": pr_url}


def _reset_to_default(repo_path: Path) -> None:
    """Ensure the clone sits clean on the remote default branch before scaffolding."""
    repo = Repo(repo_path.resolve())
    default = repo.remote("origin").refs.HEAD.reference.remote_head
    repo.git.fetch("--all", "--prune")
    repo.git.checkout(default)
    repo.git.reset("--hard", f"origin/{default}")


def _repo_has_commit(repo_path: Path) -> bool:
    """Check the repo has at least one commit; git cannot branch from an empty repository."""
    try:
        Repo(repo_path.resolve()).git.rev_parse("HEAD", verify=True)
        return True
    except GitCommandError:
        return False


def run_task(repo_url: str, repo_id: str, task: str) -> dict[str, Any]:
    """Run the agent loop for a task: scaffold mode for from-scratch or unindexed repos, edit mode otherwise."""
    repo_path = (settings.repos_dir / repo_id).resolve()
    if not (repo_path / ".git").exists():
        logger.info("Repo %s is not cloned yet; cloning fresh for scaffold mode", repo_id)
        return run_scaffold(repo_url, repo_id, task)
    chunks = search(task, k=5, repo_id=repo_id)
    if not chunks:
        logger.info("No indexed code relates to the task; routing to scaffold mode")
        return run_scaffold(repo_url, repo_id, task)
    branch = f"feature/agent-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    errors: list[str] = []
    repo_map, repo_paths = _build_repo_map(repo_path)
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            plan, changes = generate_change(task, chunks, previous_errors=errors, repo_map=repo_map, known_files=repo_paths)
        except LLMError as exc:
            errors.append(f"LLM planning failed: {exc}")
            logger.warning("Attempt %d failed at planning: %s", attempt, exc)
            continue
        logger.info("Attempt %d plan: %s (%d change(s))", attempt, plan[:200], len(changes))
        try:
            for i, change in enumerate(changes, 1):
                if change["mode"] == "create":
                    _create_file(repo_path, change["target_file"], change["new_code"], branch)
                elif change["mode"] == "delete":
                    _delete_file(repo_path, change["target_file"], branch)
                else:
                    target = repo_path / change["target_file"]
                    apply_change(repo_path, target, change["start_line"], change["end_line"], change["new_code"], branch)
                logger.info("Change %d/%d applied: %s %s", i, len(changes), change["mode"], change["target_file"])
        except WorkflowError as exc:
            errors.append(f"apply failed: {exc}")
            logger.warning("Attempt %d failed to apply: %s", attempt, exc)
            continue
        try:
            output = run_tests(repo_path)
            if not _branch_has_commits(repo_path, branch):
                raise WorkflowError("No new commits were produced on the branch; nothing to open a PR for.")
            push_branch(repo_path, branch, repo_url)
            pr_url = create_pull_request(repo_url, branch, f"Agent: {task[:60]}", f"Automated change by codesage-ai.\n\nPlan:\n{plan}\n\nPlease review.")
            return {"branch": branch, "attempt": attempt, "plan": plan, "changes_applied": len(changes), "tests": "passed", "pull_request": pr_url}
        except TestFailure as exc:
            errors.append(str(exc))
            logger.warning("Attempt %d failed tests: %s", attempt, str(exc)[:200])
    plan_summary = errors[-1][-2000:] if errors else "unknown"
    if "plan" in locals() and plan:
        plan_summary = plan
    return {"branch": branch, "attempt": MAX_RETRIES, "plan": plan_summary, "tests": "failed", "output": errors[-1][-2000:] if errors else "unknown"}


def _branch_has_commits(repo_path: Path, branch_name: str) -> bool:
    """Check that the branch has at least one commit not present on the remote default branch."""
    repo = Repo(repo_path.resolve())
    remote_ref = f"origin/{repo.active_branch.name}"  # the default branch the clone started on
    try:
        count = repo.git.rev_list(f"{remote_ref}..{branch_name}", "--count")
    except GitCommandError:
        return True  # cannot compare; let GitHub decide
    return count != "0"


def _build_repo_map(repo_path: Path, limit: int = 200) -> tuple[list[str], set[str]]:
    """Return (prompt listing with line counts, clean path set) so the LLM sees sizes and the validator matches exactly."""
    entries: list[str] = []
    paths: set[str] = set()
    for path in iter_indexable_files(repo_path):
        try:
            relative = path.relative_to(repo_path).as_posix()
            line_count = len(path.read_text(encoding="utf-8", errors="ignore").split("\n"))
        except (OSError, ValueError):
            continue
        entries.append(f"{relative} ({line_count} lines)")
        paths.add(relative)
        if len(entries) >= limit:
            break
    return entries, paths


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
