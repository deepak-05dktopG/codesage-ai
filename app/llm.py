"""LLM layer: all model calls live here behind a provider-agnostic interface."""

import json
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# The LLM must answer with exactly this JSON shape; anything else is a protocol error.
RESPONSE_SCHEMA_HINT = """Respond with ONLY a JSON object (no markdown fences, no prose) with keys:
  "plan": one short paragraph describing the overall approach,
  "changes": a non-empty LIST of change objects, each with keys:
    "mode": "edit" to change an existing file, "create" to make a new file, or "delete" to remove a file,
    "target_file": relative path of the file (must appear in the context or repo map),
    "start_line": integer first line to replace (edit mode only, else 0),
    "end_line": integer last line to replace (edit mode only, else 0),
    "new_code": the complete replacement code (edit), full new file content (create), or empty string (delete).
Use multiple change objects in "changes" when the task needs several edits, e.g. deleting a file AND removing its imports, or updating several files at once. Order the list in the sequence they should be applied."""


class LLMError(Exception):
    """Raised when an LLM call fails or the provider is unknown."""


SCAFFOLD_PLAN_HINT = """You are planning a brand-new project scaffold. Respond with ONLY a JSON object (no prose) with keys:
  "summary": one short paragraph describing the project you will build,
  "files": a LIST of file objects, each with:
    "path": relative file path (e.g. "src/app.js", "README.md"),
    "purpose": one sentence describing what this file contains.
Order files so dependencies come first (configs and entry points before the modules that use them). Maximum 15 files. Include a README.md."""


def plan_scaffold(task: str) -> dict[str, Any]:
    """Ask the LLM for an ordered list of files to create for a from-scratch task; returns {'summary', 'files'}."""
    prompt = f"Task: {task}\n\n{SCAFFOLD_PLAN_HINT}"
    data = _json_llm_call(prompt)
    if "summary" not in data or "files" not in data or not isinstance(data["files"], list) or not data["files"]:
        raise LLMError("Scaffold plan response must contain 'summary' and a non-empty 'files' list.")
    validated: list[dict[str, str]] = []
    for i, f in enumerate(data["files"][:15], 1):
        if not isinstance(f.get("path"), str) or not f["path"] or ".." in f["path"] or f["path"].startswith(("/", "\\")):
            raise LLMError(f"Scaffold file {i} has an unsafe path: {f.get('path')!r}")
        validated.append({"path": f["path"], "purpose": f.get("purpose", "")})
    return {"summary": data["summary"], "files": validated}


def generate_file(task: str, path: str, purpose: str, summary: str, written_files: list[str]) -> str:
    """Generate the full content of one new file, aware of the files already written in this scaffold run."""
    listing = "\n".join(written_files) if written_files else "(none yet)"
    prompt = (
        f"You are building a new project. Overall project: {summary}\n"
        f"Current task: {task}\n\n"
        f"Files already written in this project:\n{listing}\n\n"
        f"Write the COMPLETE content of the file '{path}'.\n"
        f"What this file must contain: {purpose}\n"
        f"Keep imports consistent with the files listed above. Respond with ONLY the raw file content, no markdown fences, no explanations."
    )
    data = _json_llm_call(prompt, {"content": "the complete file content as a string"})
    content = data.get("content", "")
    if not content.strip():
        raise LLMError(f"LLM returned empty content for {path}.")
    return content


def _json_llm_call(prompt: str, extra_shape: dict[str, str] | None = None) -> dict[str, Any]:
    """Call the configured OpenAI-compatible provider expecting a JSON object; shared by scaffold helpers."""
    if not settings.llm_api_key and "groq.com" not in settings.llm_base_url:
        raise LLMError("LLM_API_KEY is empty in .env; cannot call the LLM.")
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    body = {"model": settings.llm_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2, "response_format": {"type": "json_object"}}
    try:
        response = httpx.post(f"{settings.llm_base_url}/chat/completions", headers=headers, json=body, timeout=120)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as exc:
        raise LLMError(f"LLM API returned {exc.response.status_code}: {exc.response.text[:300]}") from exc
    except (httpx.HTTPError, KeyError, IndexError) as exc:
        raise LLMError(f"LLM API call failed: {exc}") from exc
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM returned invalid JSON: {content[:200]}") from exc


def generate_change(task: str, context_chunks: list[dict[str, Any]], previous_errors: list[str] | None = None, repo_map: list[str] | None = None, known_files: set[str] | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Ask the configured LLM for a plan and a list of targeted code changes; returns (plan, changes)."""
    provider = settings.llm_provider.lower()
    prompt = _build_prompt(task, context_chunks, previous_errors or [], repo_map or [])
    validation_files = {c["file"] for c in context_chunks} | (known_files or set())
    if provider == "mock":
        return _mock_generate(task, context_chunks)
    if provider == "openai-compatible":
        return _openai_compatible_generate(prompt, validation_files)
    if provider == "anthropic":
        return _anthropic_generate(prompt, validation_files)
    raise LLMError(f"Unknown LLM provider: {provider!r}. Set LLM_PROVIDER to a supported value.")


def _build_prompt(task: str, context_chunks: list[dict[str, Any]], previous_errors: list[str], repo_map: list[str]) -> str:
    """Assemble the user prompt: task, numbered context chunks, the repo file listing, and prior failures."""
    budget = settings.llm_max_context_chars
    parts: list[str] = []
    for i, chunk in enumerate(context_chunks, 1):
        if budget <= 0:
            break
        body = chunk["text"][:budget]
        budget -= len(body)
        parts.append(f"[{i}] file: {chunk['file']} lines {chunk['start_line']}-{chunk['end_line']}:\n{body}")
    file_list = "\n".join(repo_map) if repo_map else "(file listing unavailable)"
    error_block = ""
    if previous_errors:
        error_block = "\n\nPrevious attempts failed with these errors (change your approach accordingly):\n" + "\n".join(previous_errors[-2:])
    return (
        f"You are a careful software engineer working on an existing repository.\n\n"
        f"Task: {task}\n\nRetrieved code context:\n\n" + "\n\n".join(parts) +
        f"\n\nAll files in the repository (target_file must be exactly one of these relative paths, you may create new files too):\n{file_list}{error_block}\n\n{RESPONSE_SCHEMA_HINT}"
    )


def _parse_change_response(raw: str, known_files: set[str]) -> list[dict[str, Any]]:
    """Parse and validate the LLM's JSON answer into a list of change dicts; raises LLMError on any mismatch."""
    if not isinstance(raw, str):
        raise LLMError(f"LLM returned {type(raw).__name__} instead of a JSON string.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM returned invalid JSON: {raw[:200]}") from exc
    if "plan" not in data or "changes" not in data:
        raise LLMError("LLM response missing required keys: 'plan' and 'changes'.")
    if not isinstance(data["changes"], list) or not data["changes"]:
        raise LLMError("LLM response 'changes' must be a non-empty list.")
    validated: list[dict[str, Any]] = []
    for i, change in enumerate(data["changes"], 1):
        for key in ("mode", "target_file", "new_code"):
            if key not in change:
                raise LLMError(f"Change {i} missing required key: {key}")
        if change["mode"] not in ("edit", "create", "delete"):
            raise LLMError(f"Change {i} has unknown mode: {change['mode']!r}")
        if known_files and change["target_file"] not in known_files and change["mode"] != "create":
            raise LLMError(f"Change {i} chose file {change['target_file']!r} which is not in the repository.")
        if not isinstance(change["target_file"], str) or ".." in change["target_file"] or change["target_file"].startswith(("/", "\\")):
            raise LLMError(f"Change {i} returned an unsafe target_file path: {change['target_file']!r}")
        if change["mode"] == "edit":
            if not isinstance(change["start_line"], int) or not isinstance(change["end_line"], int) or change["start_line"] < 1 or change["end_line"] < change["start_line"] - 1:
                raise LLMError(f"Change {i} returned an invalid line range.")
        validated.append(change)
    return validated


def _openai_compatible_generate(prompt: str, known_files: set[str]) -> tuple[str, list[dict[str, Any]]]:
    """Call any OpenAI-compatible chat completions endpoint (Groq, OpenAI, DeepSeek, Ollama...)."""
    if not settings.llm_api_key and "groq.com" not in settings.llm_base_url:
        raise LLMError("LLM_API_KEY is empty in .env; cannot call the LLM.")
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    body = {"model": settings.llm_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2, "response_format": {"type": "json_object"}}
    try:
        response = httpx.post(f"{settings.llm_base_url}/chat/completions", headers=headers, json=body, timeout=120)
        response.raise_for_status()
        payload = response.json()
        message = payload["choices"][0]["message"]
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            # Refusals, reasoning-only replies, or truncation can all surface as None/empty content.
            finish = payload["choices"][0].get("finish_reason", "unknown")
            raise LLMError(f"LLM returned no usable content (finish_reason={finish}, keys={list(message.keys())}).")
    except httpx.HTTPStatusError as exc:
        raise LLMError(f"LLM API returned {exc.response.status_code}: {exc.response.text[:300]}") from exc
    except (httpx.HTTPError, KeyError, IndexError) as exc:
        raise LLMError(f"LLM API call failed: {exc}") from exc
    parsed = _parse_change_response(content, known_files)
    return "", parsed


def _anthropic_generate(prompt: str, known_files: set[str]) -> tuple[str, list[dict[str, Any]]]:
    """Call the Anthropic API with the task and retrieved code text (never raw vectors)."""
    try:
        import anthropic
    except ImportError as exc:
        raise LLMError("Provider 'anthropic' selected but the 'anthropic' package is not installed.") from exc
    client = anthropic.Anthropic()
    message = client.messages.create(model=settings.llm_model, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
    parsed = _parse_change_response(message.content[0].text, known_files)
    return "", parsed


def _mock_generate(task: str, context_chunks: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Return a deterministic fake change so the workflow can be tested without an API key."""
    first = context_chunks[0] if context_chunks else {"file": "README.md", "start_line": 1, "end_line": 1}
    plan = f"MOCK PLAN for task: {task[:80]}"
    return plan, [{
        "mode": "edit",
        "target_file": first.get("file", "README.md"),
        "start_line": first.get("start_line", 1),
        "end_line": first.get("end_line", 1),
        "new_code": "MOCK CHANGE: no real edit generated (provider=mock).",
    }]