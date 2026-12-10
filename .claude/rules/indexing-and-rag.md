---
paths:
  - "app/indexer.py"
  - "app/chunker.py"
  - "app/store.py"
  - "app/retriever.py"
---

# Indexing & Retrieval Rules

- **Strict Boundary:** Only `app/store.py` may interact with ChromaDB. All retrieval goes through `search(query: str, k: int) -> list[dict]` in `app/retriever.py` so the vector DB can be swapped later (`pgvector`, Qdrant).
- **Exclusions:** Skip `.git`, `.venv`, `node_modules`, build outputs, lock files, binaries, and `.env` during indexing.
- **AST Chunking:** Use `tree-sitter-language-pack` to split by function or class. Use fixed-size splitting only as a fallback for unsupported languages.
- **Chunk Schema & IDs:** Store `id` (SHA-256 content hash so unchanged code is never re-embedded), `text`, and metadata (`file`, `name`, `language`, `start_line`, `end_line`).
- **Context Header:** Prefix each chunk's text with file path and class/symbol context before generating local `sentence-transformers` embeddings.
- **Hybrid Search:** Combine vector similarity search with keyword matching for exact function/class names.