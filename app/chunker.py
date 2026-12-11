"""AST-based chunking: splits source files into function/class chunks using tree-sitter."""

import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from tree_sitter import Parser
from tree_sitter_language_pack import get_language

logger = logging.getLogger(__name__)

# Languages we can parse with tree-sitter via tree-sitter-language-pack.
SUPPORTED_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".c": "c",
    ".cpp": "cpp",
    ".rs": "rust",
}

# AST node types that represent a whole function or class definition.
DEFINITION_TYPES = {"function_definition", "function_declaration", "method_definition", "class_definition", "class_declaration", "struct_specification"}

# Approximate embedding input limit in characters; oversized chunks get split with overlap.
MAX_CHUNK_CHARS = 6000
OVERLAP_CHARS = 200

# Non-code files worth indexing as plain text chunks (docs, configs, metadata).
TEXT_SUFFIXES = {".md", ".rst", ".txt", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".json", ".csv", ".env.example", ".dockerfile", ".cfg"}
TEXT_NAMES = {"dockerfile", "makefile", "license", "readme", "contributing", "changelog"}


def is_text_file(file_path: Path) -> bool:
    """Return True for documentation/config files that should be chunked as plain text."""
    return file_path.suffix.lower() in TEXT_SUFFIXES or file_path.stem.lower() in TEXT_NAMES


def chunk_file(file_path: Path, language: str) -> list[dict[str, Any]]:
    """Split one source file into function/class chunks, or text chunks for docs/configs."""
    text = _read_text(file_path)
    if is_text_file(file_path):
        return _fixed_size_chunks(text, file_path, "text")
    try:
        parser = Parser(get_language(language))
    except Exception as exc:
        logger.warning("Unsupported language %s for %s, using fixed-size fallback: %s", language, file_path, exc)
        return _fixed_size_chunks(text, file_path, language)

    try:
        tree = parser.parse(text.encode("utf-8"))
    except Exception as exc:
        logger.warning("tree-sitter failed to parse %s, using fixed-size fallback: %s", file_path, exc)
        return _fixed_size_chunks(text, file_path, language)
    chunks: list[dict[str, Any]] = []
    for node in _walk(tree.root_node):
        if node.type in DEFINITION_TYPES:
            chunk = _build_chunk(text, node, file_path, language)
            if chunk:
                chunks.append(chunk)
    if not chunks:
        logger.warning("No AST definitions found in %s, using fixed-size fallback", file_path)
        return _fixed_size_chunks(text, file_path, language)
    return chunks


def _walk(node: Any):
    """Yield every node in the tree depth-first so callers can filter by type."""
    yield node
    for child in node.children:
        yield from _walk(child)


def _build_chunk(text: str, node: Any, file_path: Path, language: str) -> dict[str, Any] | None:
    """Build one chunk dict from an AST node, or None if the node is empty."""
    start_byte, end_byte = node.start_byte, node.end_byte
    body = text[_byte_to_char(text, start_byte):_byte_to_char(text, end_byte)]
    if not body.strip():
        return None
    name = _node_name(node, text) or file_path.stem
    return _make_chunk(text=body, file_path=file_path, name=name, language=language, start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1)


def _make_chunk(text: str, file_path: Path, name: str, language: str, start_line: int, end_line: int, parent_id: str | None = None) -> dict[str, Any]:
    """Assemble a chunk dict with content-hash id, context header and required metadata."""
    chunk_id = hashlib.sha256(text.encode("utf-8")).hexdigest()
    header = f"# file: {file_path.as_posix()} | symbol: {name}"
    return {
        "id": chunk_id,
        "parent_id": parent_id,
        "text": f"{header}\n{text}",
        "file": str(file_path),
        "name": name,
        "language": language,
        "start_line": start_line,
        "end_line": end_line,
    }


def _fixed_size_chunks(text: str, file_path: Path, language: str, size: int = 2000) -> list[dict[str, Any]]:
    """Fall back to fixed-size overlapping chunks when AST parsing is unavailable or fails."""
    lines = text.split("\n")
    chunks: list[dict[str, Any]] = []
    step = max(1, size - 10)  # small line overlap keeps context across boundaries
    for i in range(0, len(lines), step):
        piece = "\n".join(lines[i:i + size])
        if piece.strip():
            chunks.append(_make_chunk(text=piece, file_path=file_path, name=file_path.stem, language=language, start_line=i + 1, end_line=i + len(lines[i:i + size])))
    return chunks


def _node_name(node: Any, text: str) -> str | None:
    """Extract the declared symbol name from a definition node, if present."""
    for child in node.children:
        if child.type in {"identifier", "name"}:
            return text[_byte_to_char(text, child.start_byte):_byte_to_char(text, child.end_byte)]
    return None


def _byte_to_char(text: str, byte_index: int) -> int:
    """Convert a UTF-8 byte offset in the parsed source into a character offset in the Python string."""
    return len(text.encode("utf-8")[:byte_index].decode("utf-8", errors="ignore"))


def _read_text(file_path: Path) -> str:
    """Read a file in text mode with tolerant decoding so odd encodings never crash indexing."""
    return file_path.read_text(encoding="utf-8", errors="ignore")
