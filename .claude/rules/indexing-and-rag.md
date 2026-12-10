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
- **AST Chunking:** Use `tree-sitter-language-pack` to split by function or class. Use fixed-size splitting as a fallback for unsupported languages, and also when tree-sitter fails to parse a file — log a warning and chunk that file by fixed size instead of failing the index run.
- **Line Numbers:** Read files in text mode with `encoding="utf-8", errors="ignore"` and split on `"\n"` only, so chunk `start_line`/`end_line` stay consistent with what editors show.
- **Very Large Functions:** If a chunk exceeds the embedding model's input limit, split it into overlapping pieces. Keep the parent chunk's ID in each piece's metadata (e.g., `parent_id`) so pieces can be traced back.
- **Chunk Schema & IDs:** Store `id` (SHA-256 content hash), `text`, and metadata (`file`, `name`, `language`, `start_line`, `end_line`).
- **Re-index Upserts:** Because `id` is a content hash, re-indexing must **upsert** existing IDs (refresh `start_line`, `end_line`, `file`) — never skip them. A moved function keeps its ID but gets new line numbers.
- **Embedding Reuse:** Skip re-embedding only when both ID and content are unchanged; still upsert metadata either way.
- **Context Header:** Prefix each chunk's text with file path and class/symbol context before generating local `sentence-transformers` embeddings.
- **Hybrid Search:** Combine vector similarity search with keyword matching for exact function/class names. `k` is the **total** number of results returned after fusing both result sets (not `k` per method). Fuse with reciprocal rank fusion or weighted scores.