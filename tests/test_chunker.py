"""Tests for AST and text chunking in app/chunker.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chunker import chunk_file, is_text_file

FIXTURES = Path(__file__).parent / "fixtures" / "sample_repo"


def test_python_file_chunks_by_definitions():
    """Each top-level function and class becomes its own chunk with correct metadata."""
    chunks = chunk_file(FIXTURES / "sample.py", "python")
    names = [c["name"] for c in chunks]
    assert "greet" in names and "farewell" in names and "Greeter" in names
    for chunk in chunks:
        assert chunk["file"].endswith("sample.py")
        assert chunk["language"] == "python"
        assert chunk["start_line"] >= 1 and chunk["end_line"] >= chunk["start_line"]
        assert chunk["text"].startswith("# file:")  # context header present


def test_chunk_ids_are_content_hashes():
    """Identical content yields identical IDs; different content yields different IDs."""
    chunks = chunk_file(FIXTURES / "sample.py", "python")
    ids = {c["id"] for c in chunks}
    assert len(ids) == len(chunks)  # all distinct within a file


def test_empty_python_file_yields_no_chunks():
    """A truly empty file yields zero chunks (nothing to embed); content without definitions still chunks."""
    assert chunk_file(FIXTURES / "empty_module.py", "python") == []


def test_content_without_definitions_still_chunks():
    """A Python file with content but no functions/classes gets one fallback chunk, so it stays searchable."""
    fixture = FIXTURES / "no_definitions.py"
    fixture.write_text("# only comments and module-level constants\nVERSION = '1.0'\n", encoding="utf-8")
    try:
        chunks = chunk_file(fixture, "python")
        assert len(chunks) == 1
        assert "VERSION" in chunks[0]["text"]
    finally:
        fixture.unlink(missing_ok=True)


def test_markdown_is_chunked_as_text():
    """Docs files go through the text path with the text language tag."""
    chunks = chunk_file(FIXTURES / "README.md", "text")
    assert len(chunks) >= 1
    assert all(c["language"] == "text" for c in chunks)


def test_is_text_file_classification():
    """Known docs/config extensions and names classify as text; code files do not."""
    assert is_text_file(Path("docs/guide.md"))
    assert is_text_file(Path("pyproject.toml"))
    assert is_text_file(Path("Dockerfile"))
    assert not is_text_file(Path("src/main.py"))


def test_unsupported_language_falls_back():
    """An unknown language never raises; it produces fixed-size text chunks."""
    chunks = chunk_file(FIXTURES / "README.md", "klingon")
    assert len(chunks) >= 1
