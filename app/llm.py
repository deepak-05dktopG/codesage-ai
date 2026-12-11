"""LLM layer: all model calls live here behind a provider-agnostic interface."""

import logging
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Raised when an LLM call fails or the provider is unknown."""


def generate_change(task: str, context_chunks: list[dict[str, Any]]) -> dict[str, str]:
    """Ask the configured LLM for a plan and a code change; returns {'plan', 'change'} strings."""
    provider = settings.llm_provider.lower()
    if provider == "mock":
        return _mock_generate(task, context_chunks)
    if provider == "anthropic":
        return _anthropic_generate(task, context_chunks)
    raise LLMError(f"Unknown LLM provider: {provider!r}. Set LLM_PROVIDER in .env to a supported value.")


def _mock_generate(task: str, context_chunks: list[dict[str, Any]]) -> dict[str, str]:
    """Return a deterministic fake response so the workflow can be built and tested without an API key."""
    first_file = context_chunks[0]["file"] if context_chunks else "unknown"
    return {
        "plan": f"MOCK PLAN for task: {task[:80]}. Would edit {first_file} based on {len(context_chunks)} retrieved chunks.",
        "change": f"MOCK CHANGE: no real edit generated (provider=mock).",
    }


def _anthropic_generate(task: str, context_chunks: list[dict[str, Any]]) -> dict[str, str]:
    """Call the Anthropic API with the task and retrieved code text (never raw vectors)."""
    try:
        import anthropic
    except ImportError as exc:
        raise LLMError("Provider 'anthropic' selected but the 'anthropic' package is not installed.") from exc
    if not settings.llm_model:
        raise LLMError("LLM_MODEL is empty in .env; set it, e.g. claude-sonnet-5-5.")
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment via .env handling in config
    context_text = "\n\n---\n\n".join(f"{c['file']} (lines {c['start_line']}-{c['end_line']}):\n{c['text']}" for c in context_chunks)
    message = client.messages.create(
        model=settings.llm_model,
        max_tokens=2000,
        messages=[{"role": "user", "content": f"Task: {task}\n\nRelevant code:\n{context_text}\n\nProvide a short plan, then the code change."}],
    )
    body = message.content[0].text
    plan, _, change = body.partition("CHANGE:")
    return {"plan": plan.strip(), "change": change.strip() or body.strip()}
