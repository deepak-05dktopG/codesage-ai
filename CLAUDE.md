# Claude Instructions: codesage-ai
 
## Project overview
codesage-ai is an AI-driven code assistant. Given a user request (new feature or issue fix), it:
1. Indexes a GitHub repository into a vector database (ChromaDB).
2. Retrieves the most relevant code for the request.
3. Uses an LLM to plan and generate a small code change on a new branch.
4. Runs tests and opens a pull request for human review.

Developer context: Windows, fresher-friendly code, step-by-step and easy to verify.

## Tech stack
- Python 3.11+, FastAPI, Uvicorn
- ChromaDB (vector store, local persistent client in `chroma_db/`)
- tree-sitter (via `tree-sitter-language-pack`) for AST-based chunking
- sentence-transformers for local embeddings
- GitPython and PyGithub for clone, branch and pull request
- pytest for tests

## Setup notes (Windows)
- Cloned repos can exceed the 260-character path limit. Enable long paths before cloning:
  `git config --global core.longpaths true`
- The LLM provider and model come from `.env` and are read in `app/config.py`. `app/llm.py` must stay provider-agnostic.
- Detailed edge-case rules live in `.claude/rules/` (indexing, retrieval, safe diff application). Follow them for those modules.

## Folder structure
- `app/main.py`: FastAPI endpoints only. No business logic.
- `app/config.py`: reads settings from `.env`.
- `app/indexer.py`: clone repo and run the index pipeline.
- `app/chunker.py`: tree-sitter chunking (one chunk per function or class).
- `app/store.py`: all ChromaDB reads and writes.
- `app/retriever.py`: exposes `search(query, k)`.
- `app/workflow.py`: plan, edit, test, pull request flow.
- `app/github_client.py`: branch and pull request operations.
- `app/llm.py`: all LLM calls.
- `tests/`: pytest tests.     
- `repos/`: cloned target repos (git-ignored).
- `chroma_db/`: vector data (git-ignored).


## Core design rules
- Retrieval must stay behind one function: `search(query: str, k: int) -> list[dict]`. Other modules never call ChromaDB directly. This lets us swap the vector DB later (pgvector, Qdrant).
- Chunk code by function or class using tree-sitter. Fixed-size splitting is a fallback for unsupported languages and for files tree-sitter fails to parse (log a warning).
- Split chunks that exceed the embedding model's input limit into overlapping pieces, keeping the parent chunk ID in each piece's metadata.
- Re-indexing upserts chunk metadata (line numbers may change for the same content hash); it never silently skips existing IDs.
- Every chunk stores: `id` (hash of content), `text` (the code), and metadata: `file`, `name`, `language`, `start_line`, `end_line`.
- Prefix each chunk's text with a short context header (file path, class name) before embedding.
- Use the content hash as the chunk ID so unchanged code is never re-embedded.
- Use hybrid retrieval: vector search plus keyword search for exact names. `k` is the total number of fused results, not per method.
- Prefer whole-function replacement by stored line range over fuzzy unified diffs; if a unified diff is used, validate with `git apply --check` first, and count each failed regeneration toward the 3-retry limit.
- The LLM receives retrieved code text, never raw vectors.
- Before editing, always read the full target files, not only the retrieved chunks.
- Generate small diffs. Never rewrite whole files.
- Never push to `main`. Always work on a new branch and open a pull request.
- Always run tests after a change. If tests fail, send the error back to the LLM, with a maximum of 3 retries.
- Do not index `.git`, `.venv`, `node_modules`, build output, lock files, binaries or `.env`.

## Coding standards
- Write simple, readable, production-minded code. No over-engineered abstractions.
- Use type hints on all function signatures.
- Keep functions short and single-purpose.
- Add a one-line docstring to each function explaining what it does and why.
- Use clear names: `chunk_file`, `index_repo`, `search`.
- Use `pathlib` for paths (Windows-safe). Do not hardcode `/` or `\`.
- Open files with `encoding="utf-8", errors="ignore"`, in text mode, splitting on `"\n"` only so chunk line numbers stay consistent.
- Handle errors with specific exceptions and clear messages. No bare `except:`.
- Use the `logging` module, not `print`, in application code.
- Validate API input with Pydantic models.

## Security

- Never hardcode secrets, tokens or API keys. Read them from `.env` through `app/config.py`.
- Never commit `.env`. Keep `.env.example` updated with variable names only.
- Do not log secrets or full source files.
- Use a fine-grained GitHub token limited to the target repo.
- Do not send company code to any LLM or embedding API that is not approved.

## API conventions (FastAPI)
- Use REST naming: `POST /index`, `GET /search`, `POST /tasks`, `GET /health`.
- Return JSON with clear status codes (200, 201, 400, 404, 500).
- Destructive endpoints must require an explicit parameter (for example `all=true`).
- Every endpoint must work in Swagger UI at `/docs`.

## Testing and verification
- Run the app: `uvicorn app.main:app --reload`
- Run tests: `pytest -q`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `curl http://127.0.0.1:8000/health`
- After writing a function, also give a quick way to test it (curl, a pytest case, or a short Python snippet) and the expected output.
- Check the vector store with `collection.count()`, and confirm retrieval by querying a function known to exist and checking that it appears in the top 5.

## Git conventions
- Branches: `feature/<name>`, `fix/<name>`, `docs/<name>`.
- Commit messages use Conventional Commits: `feat(scope): ...`, `fix(scope): ...`, `docs: ...`, `chore: ...`, `test: ...`.
- One working step equals one commit. Never commit broken code.

## How to respond
- Explain concepts in simple, clear English.
- Break tasks into small steps and wait for confirmation before the next stage.
- Briefly explain why a pattern, query or fix is used.
- Do not add dependencies or files beyond the task.
- When there is a better production alternative, mention it in one or two lines.


***You have to reply briefly and concise way instead of over explain until i ask***