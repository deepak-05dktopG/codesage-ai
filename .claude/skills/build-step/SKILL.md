---
name: build-step
description: Use when building a new module, endpoint, or function in codesage-ai step-by-step with verification and fresher-friendly explanations.
---

# Step-by-Step Build & Verify Workflow

Follow these steps whenever implementing a new function or module:

1. **Explain the Goal & Pattern (2–3 sentences):** State what this step builds and why the chosen design pattern is used in simple English. Mention any better production alternative in 1–2 lines if applicable.
2. **Write Minimal, Clean Code:** Implement only the requested function/module using `pathlib.Path`, type hints, 1-line docstrings, `logging`, and specific exceptions. Do not add unrequested files or packages.
3. **Provide Immediate Verification:** Give one fast command (`curl`, a `pytest` test case, or a `python -c "..."` one-liner) and show the exact expected output so the user can verify it on Windows right away.
4. **Suggest Commit & Pause:** Suggest a Conventional Commit message (e.g., `feat(chunker): add tree-sitter python parser`) and ask for confirmation before moving to the next step.