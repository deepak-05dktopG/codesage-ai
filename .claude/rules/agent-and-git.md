---
paths:
  - "app/workflow.py"
  - "app/llm.py"
  - "app/github_client.py"
---

# Agent Workflow & Git Rules

- **Context Before Edit:** Always read the full target file(s) from `repos/` before asking the LLM for edits—never edit from retrieved chunks alone. Send retrieved code text to the LLM, never raw vectors.
- **Minimal Diffs:** Instruct the LLM to produce small, targeted diffs. Reject or avoid full-file rewrites.
- **Test-Retry Loop:** Run `pytest -q` automatically after applying a change. If tests fail, feed the error output back to the LLM and retry up to 3 times before aborting.
- **Git Hygiene:** Never push to `main`. Create a branch named `feature/<name>`, `fix/<name>`, or `docs/<name>`, commit using Conventional Commits (`feat(scope): ...`, `fix(scope): ...`, `test: ...`), and open a PR via PyGithub for human review.