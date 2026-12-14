"""LLM layer: all model calls live here behind a provider-agnostic interface."""

import json
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# The LLM must answer with exactly this JSON shape; anything else is a protocol error.
RESPONSE_SCHEMA_HINT = """Respond with ONLY a JSON object (no markdown fences, no prose) with keys:
  "mode": "edit" to change an existing file, "create" to make a new file, or "delete" to remove a file,
  "target_file": relative path of the file to edit, create or delete (must appear in the context or repo map),
  "plan": one short paragraph describing the change,
  "start_line": integer first line to replace (edit mode only, else 0),
  "end_line": integer last line to replace (edit mode only, else 0),
  "new_code": the complete replacement code (edit), full new file content (create), or empty string (delete)."""


class LLMError(Exception):
    """Raised when an LLM call fails or the provider is unknown."""


def generate_change(task: str, context_chunks: list[dict[str, Any]], previous_errors: list[str] | None = None, repo_map: list[str] | None = None) -> dict[str, Any]:
    """Ask the configured LLM for a targeted code change; returns a validated change dict."""
    provider = settings.llm_provider.lower()
    prompt = _build_prompt(task, context_chunks, previous_errors or [], repo_map or [])
    known_files = {c["file"] for c in context_chunks} | set(repo_map or [])
    if provider == "mock":
        return _mock_generate(task, context_chunks)
    if provider == "openai-compatible":
        return _openai_compatible_generate(prompt, known_files)
    if provider == "anthropic":
        return _anthropic_generate(prompt, known_files)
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
        f"\n\nAll files in the repository (you may create new files too):\n{file_list}{error_block}\n\n{RESPONSE_SCHEMA_HINT}"
    )


def _parse_change_response(raw: str, known_files: set[str]) -> dict[str, Any]:
    """Parse and validate the LLM's JSON answer against the known file list; raises LLMError on any mismatch."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM returned invalid JSON: {raw[:200]}") from exc
    for key in ("mode", "target_file", "plan", "new_code"):
        if key not in data:
            raise LLMError(f"LLM response missing required key: {key}")
    if data["mode"] not in ("edit", "create", "delete"):
        raise LLMError(f"LLM returned unknown mode: {data['mode']!r}")
    if known_files and data["target_file"] not in known_files and data["mode"] != "create":
        raise LLMError(f"LLM chose file {data['target_file']!r} which is not in the repository.")
    if not isinstance(data["target_file"], str) or ".." in data["target_file"] or data["target_file"].startswith(("/", "\\")):
        raise LLMError(f"LLM returned an unsafe target_file path: {data['target_file']!r}")
    if data["mode"] == "edit":
        if not isinstance(data["start_line"], int) or not isinstance(data["end_line"], int) or data["start_line"] < 1 or data["end_line"] < data["start_line"] - 1:
            raise LLMError("LLM returned an invalid line range.")
    return data


def _openai_compatible_generate(prompt: str, known_files: set[str]) -> dict[str, Any]:
    """Call any OpenAI-compatible chat completions endpoint (Groq, OpenAI, DeepSeek, Ollama...)."""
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
    return _parse_change_response(content, known_files)


def _anthropic_generate(prompt: str, known_files: set[str]) -> dict[str, Any]:
    """Call the Anthropic API with the task and retrieved code text (never raw vectors)."""
    try:
        import anthropic
    except ImportError as exc:
        raise LLMError("Provider 'anthropic' selected but the 'anthropic' package is not installed.") from exc
    client = anthropic.Anthropic()
    message = client.messages.create(model=settings.llm_model, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
    return _parse_change_response(message.content[0].text, known_files)


def _mock_generate(task: str, context_chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a deterministic fake change so the workflow can be tested without an API key."""
    first = context_chunks[0] if context_chunks else {"file": "README.md", "start_line": 1, "end_line": 1}
    return {
        "mode": "edit",
        "target_file": first.get("file", "README.md"),
        "plan": f"MOCK PLAN for task: {task[:80]}",
        "start_line": first.get("start_line", 1),
        "end_line": first.get("end_line", 1),
        "new_code": "MOCK CHANGE: no real edit generated (provider=mock).",
    }