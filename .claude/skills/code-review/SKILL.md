---
name: code-review
description: Use before committing changes to audit diffs against codesage-ai coding, security, and architecture rules.
---

# Pre-Commit Rule Audit

Inspect `git diff` (or the newly written code) against these checks:

- [ ] **Architecture:** No `chromadb` imports outside `app/store.py`; no business logic inside `app/main.py`.
- [ ] **Windows Safety:** `pathlib.Path` used instead of hardcoded `/` or `\`; file reads specify `encoding="utf-8", errors="ignore"`.
- [ ] **Code Quality:** All functions have type hints, a 1-line docstring, `logging` instead of `print`, and specific exception handling (no bare `except:`).
- [ ] **Security:** No hardcoded secrets, no logged tokens or full source files, and `.env.example` matches any new config variables in `app/config.py`.
- [ ] **Tests:** `pytest -q` passes cleanly.

Report only violations found with exact file/line fixes, or confirm the diff is clean and ready to commit.