---
paths:
  - "app/workflow.py"
  - "app/llm.py"
  - "app/github_client.py"
---

# Agent Workflow & Git Rules

- **Context Before Edit:** Always read the full target file(s) from `repos/` before asking the LLM for edits—never edit from retrieved chunks alone. Send retrieved code text to the LLM, never raw vectors.
- **Minimal Diffs:** Instruct the LLM to produce small, targeted diffs. Reject or avoid full-file rewrites.
- **Safe Diff Application:** Prefer replacing a whole function or chunk using its stored `start_line`/`end_line` range (the chunk already has exact coordinates) over applying fuzzy unified diffs. If a unified diff is used, validate it with `git apply --check` before committing. If the check fails, regenerate the change; each regeneration counts toward the 3-retry limit.
- **Test-Retry Loop:** Run `pytest -q` automatically after applying a change. If tests fail, feed the error output back to the LLM and retry up to 3 times before aborting.
- **Git Hygiene:** Never push to `main`. Create a branch named `feature/<name>`, `fix/<name>`, or `docs/<name>`, commit using Conventional Commits (`feat(scope): ...`, `fix(scope): ...`, `test: ...`), and open a PR via PyGithub for human review.