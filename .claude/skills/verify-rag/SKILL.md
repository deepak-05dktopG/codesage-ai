---
name: verify-rag
description: Use when verifying ChromaDB indexing, chunk metadata integrity, or top-5 retrieval quality in codesage-ai.
---

# RAG & Vector Store Verification

Run or provide a lightweight verification check covering these three checks:

1. **Store Count:** Inspect ChromaDB via `app/store.py` (`collection.count()`) to confirm chunks were persisted in `chroma_db/` and re-indexing unchanged files does not duplicate IDs.
2. **Metadata Check:** Verify a sample stored item contains `file`, `name`, `language`, `start_line`, and `end_line`, and that `text` begins with the file/class context prefix.
3. **Top-5 Retrieval Check:** Call `search(query="<known_function_name>", k=5)` from `app/retriever.py` and assert that the expected file and function name appear in the top 5 results.

Output a pass/fail summary with exact commands the developer can run locally.