"""Benchmark: runs the full index/search/task cycle in-process and writes a Markdown report for manual quality review."""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402

# --- Benchmark settings ---
REPO_URL = "https://github.com/deepak-05dktopG/SkillMatch-AI"
REPO_ID = "SkillMatch-AI"
K = 5
QUERIES = [
    "how does resume matching work",
    "where are uploaded resumes parsed",
    "what does the match API return",
]

TASKS = [
    "add a docstring to the resume parsing function",
    "create a CHANGELOG.md with an initial entry",
    "update the README setup instructions with the required environment variables",
]
RESET_INDEX = True
# --------------------------

REPORTS_DIR = Path(__file__).parent / "reports"


def timed_call(fn, *args, **kwargs):
    """Run a function and return (result, elapsed_seconds)."""
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, time.perf_counter() - start


def git_diff(repo_dir: Path, branch: str) -> str:
    """Return the diff of the given branch against the default branch, or an error note."""
    try:
        result = subprocess.run(
            ["git", "diff", f"origin/main...{branch}"],
            cwd=repo_dir, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="ignore",
        )
        diff = result.stdout.strip()
        return diff if diff else f"(no diff shown for {branch}; check the PR)"
    except Exception as exc:
        return f"(could not get diff: {exc})"


def main() -> None:
    """Run the benchmark steps in order and write the Markdown report."""
    REPORTS_DIR.mkdir(exist_ok=True)
    lines: list[str] = []
    add = lines.append
    run_start = time.perf_counter()

    # Step 1: models from .env (names only, never values, so no secrets leak).
    add("# codesage-ai benchmark report")
    add("")
    add("## Models")
    add("")
    add(f"- EMBEDDING_MODEL: `{settings.embedding_model}`")
    add(f"- LLM_MODEL: `{settings.llm_model}`")
    add(f"- LLM_PROVIDER: `{settings.llm_provider}`")
    add("")

    client = TestClient(app)

    # Step 2: optional fresh index so the timings measure a clean build.
    if RESET_INDEX:
        resp, seconds = timed_call(client.delete, f"/index/{REPO_ID}", params={"all": "true"})
        add(f"## Reset index: {resp.status_code} in {seconds:.1f}s")
        add("")

    # Step 3: indexing.
    resp, index_seconds = timed_call(client.post, "/index", json={"repo_url": REPO_URL, "repo_id": REPO_ID})
    add("## Indexing")
    add("")
    add(f"- Status: {resp.status_code}")
    add(f"- Time: {index_seconds:.1f}s")
    add(f"- Response: `{json.dumps(resp.json(), indent=2)}`")
    add("")

    # Step 4: retrieval latency and results.
    add("## Retrieval")
    add("")
    add(f"| Query | Time (ms) | Top {K} results (file / name) |")
    add("|---|---|---|")
    latencies: list[float] = []
    for query in QUERIES:
        resp, seconds = timed_call(client.get, "/search", params={"query": query, "k": K, "repo_id": REPO_ID})
        latencies.append(seconds * 1000)
        if resp.status_code == 200:
            tops = ", ".join(f"{r.get('file', '?')} / {r.get('name', '?')}" for r in resp.json().get("results", []))
        else:
            tops = f"ERROR {resp.status_code}"
        add(f"| {query} | {seconds * 1000:.0f} | {tops} |")
    if latencies:
        add("")
        add(f"- Average latency: {sum(latencies) / len(latencies):.0f} ms")
        add(f"- Maximum latency: {max(latencies):.0f} ms")
    add("")

    # Step 5: agent tasks, each on its own branch with its diff recorded.
    add("## Tasks")
    add("")
    add("| Task | Time (s) | Status | Branch | PR link |")
    add("|---|---|---|---|---|")
    task_diffs: list[tuple[str, str]] = []
    for task in TASKS:
        resp, seconds = timed_call(client.post, "/tasks", json={"repo_url": REPO_URL, "repo_id": REPO_ID, "task": task})
        if resp.status_code == 201:
            body = resp.json()
            branch, pr = body.get("branch", "?"), body.get("pull_request", "none")
        else:
            branch, pr = "-", f"FAILED {resp.status_code}: {resp.text[:200]}"
        add(f"| {task} | {seconds:.1f} | {resp.status_code} | {branch} | {pr} |")
        task_diffs.append((task, git_diff(Path("repos") / REPO_ID, branch) if branch != "-" else "(no branch)"))
    add("")

    # Step 6: per-task diffs with a manual verdict line.
    add("## Diffs and verdicts")
    add("")
    for task, diff in task_diffs:
        add(f"### {task}")
        add("")
        add("```diff")
        add(diff)
        add("```")
        add("")
        add("Verdict:")
        add("")

    # Step 7: total wall-clock time.
    add(f"## Total run time: {time.perf_counter() - run_start:.1f}s")
    add("")

    model_slug = settings.embedding_model.replace("/", "_")
    report_path = REPORTS_DIR / f"bench_{REPO_ID}_{model_slug}_{datetime.now():%Y%m%d_%H%M%S}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report written to: {report_path}")


if __name__ == "__main__":
    main()
