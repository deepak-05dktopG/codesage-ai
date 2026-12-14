# codesage-ai

**An AI coding agent that opens pull requests.**

Give it a GitHub repository and a task in plain English, like "add a retry mechanism to the API client" or "fix the bug where expired tokens aren't refreshed", and codesage-ai reads the codebase, plans a change, writes it on a new branch, runs the tests, and opens a pull request for human review.

It never pushes to `main`. It never rewrites whole files. It always leaves a diff a human can review.

---

## Why this instead of a plain LLM agent

Most AI coding agents read files live and explore with grep. codesage-ai indexes the repo first and retrieves semantically. Here is how they compare on what matters:

| Test | codesage-ai (vector RAG) | Agent without vector DB (reads/greps live) |
|---|---|---|
| Find the right files on a 500-file repo ("add pagination to the users endpoint") | **1 search + 1 LLM call**, finds files even when the words aren't in their names | **5 to 15 exploration calls**, often misses files whose names don't match |
| Semantic queries ("find where JWT tokens are validated") | **Found**, even if the code says `verify_credentials()` | **Missed**, grep needs literal keywords |
| LLM calls per task | **1 to 3** | **5 to 15** |
| Cost per task (large repo) | **Low** (~$0.02 paid / free tier OK) | **10 to 30x higher** (context resent every step) |
| Free-tier (Groq/OpenRouter) daily quota | **Comfortable**, tasks finish within limits | **Burned** on exploration, tasks may not finish |
| Line numbers always current | **No**, index is a snapshot, needs re-index | **Yes**, reads live files |
| Cross-file changes (caller + callee together) | **Weak**, one target at a time | **Strong**, follows references across files |
| Setup before first task | **Minutes** (clone, chunk, embed) | **None** |
| Best fit | **Many tasks on the same repo** | **One-off fixes on small repos** |

In short: RAG pays once at index time to make every future task cheap and semantic. That wins when users ask many tasks against the same repo, which is exactly what this product is for. The live-read approach wins for one-off fixes on small repos.

---

## What it does

```
You:  "add an installation section to the readme"

      +----------+   +---------+   +--------+   +---------+
      |  clone   |-->  chunk  |-->  embed  |-->  store  |   (once, per repo)
      +----------+   +---------+   +--------+   +---------+

      +----------+   +-------+   +----------+   +--------+   +------+   +------+
      | retrieve |-->  LLM   |-->  validate  |-->  apply  |-->  test |-->  PR  |   (per task)
      +----------+   +-------+   +----------+   +--------+   +------+   +------+
```

The agent doesn't read the whole repository. It indexes it once into a vector database, then for every task it retrieves only the handful of code chunks relevant to your request, so a task costs one LLM call, not a tree of file exploration.

---

## End-to-end workflow (file and function)

The whole system, in the order a task actually flows. If you want to understand the codebase, read in this order.

### Indexing (once per repo)

| # | File | Function | What happens | Library / package |
|---|------|----------|--------------|-------------------|
| 1 | `app/indexer.py` | `index_repo()` | Orchestrates: clone, pull latest, walk files, chunk, store, prune stale chunks | our code |
| 2 | `app/indexer.py` | `clone_repo()` | Clones to `repos/<repo_id>` (or reuses the existing clone) | **GitPython** (`git clone` wrapper) |
| 3 | `app/indexer.py` | `pull_latest()` | Resets the clone to the remote default branch so re-index reflects upstream merges | GitPython (`git fetch/reset`) |
| 4 | `app/indexer.py` | `iter_indexable_files()` | Walks the repo, skipping `.git`, `.venv`, binaries, lock files | **pathlib** (stdlib) |
| 5 | `app/chunker.py` | `chunk_file()` | Splits each file into chunks (see below) | **tree-sitter** + **tree-sitter-language-pack** (AST parsing, 400+ grammars) |
| 6 | `app/chunker.py` | `is_text_file()` | Docs and configs (`README`, YAML, TOML...) become text chunks | our rule table |
| 7 | `app/chunker.py` | `_fixed_size_chunks()` | Fallback for unsupported languages and parse failures | our code |
| 8 | `app/indexer.py` | `_file_summary_chunk()` | One small "repo map" chunk per file, so the LLM can discover any file | **hashlib** (stdlib, SHA-256 IDs) |
| 9 | `app/store.py` | `add_chunks()` | Upserts into ChromaDB by content-hash ID (never duplicates) | **ChromaDB** (vector DB; auto-embeds documents) |
| 10 | `app/store.py` | `get_collection()` | The **only** place in the codebase that opens ChromaDB | ChromaDB `PersistentClient` |
| 11 | `app/store.py` | `get_repo_chunk_index()` | Snapshots `{file: [chunk_ids]}` so re-indexing can detect deleted files | ChromaDB `get(where=...)` |
| 12 | `app/store.py` | `delete_ids()` | Prunes ghost chunks of files removed from the repo | ChromaDB `delete(ids=...)` |
| 13 | `app/indexer.py` | `unindex_repo()` | Full delete: removes the repo's chunks and its local clone | **shutil** (stdlib rmtree) + ChromaDB |
| 14 | `app/store.py` | `delete_repo_chunks()` | Deletes every chunk belonging to one repo (the CRUD "D") | ChromaDB metadata filter |

### Retrieval (per task)

| # | File | Function | What happens | Library / package |
|---|------|----------|--------------|-------------------|
| 15 | `app/retriever.py` | `search()` | **The only retrieval entry point.** Hybrid search, k = total fused results | our code |
| 16 | `app/retriever.py` | `_vector_search()` | Semantic similarity via embeddings | ChromaDB `query(query_texts=...)` |
| 17 | `app/retriever.py` | `_keyword_search()` | Exact-term matching (finds precise identifiers) | ChromaDB `get()` + pure Python matching |
| 18 | `app/retriever.py` | `_fuse()` | Reciprocal-rank fusion of both result lists | pure Python (RRF algorithm) |

### Agent loop (per task)

| # | File | Function | What happens | Library / package |
|---|------|----------|--------------|-------------------|
| 19 | `app/workflow.py` | `run_task()` | **The router:** scaffold mode for from-scratch or unrelated tasks, edit mode otherwise | our code |
| 20 | `app/workflow.py` | `_build_repo_map()` | Returns the file listing (for the LLM) plus exact paths (for validation) | pathlib |
| 21 | `app/llm.py` | `generate_change()` | Asks the LLM; returns a plan plus a LIST of changes, each `{mode, target_file, start_line, end_line, new_code}` | **httpx** (HTTP client) → any OpenAI-compatible API |
| 22 | `app/llm.py` | `_parse_change_response()` | Validates every change: real file, sane line range, safe path | **json** (stdlib) |
| 23 | `app/workflow.py` | `apply_change()` | Edit mode: replaces the exact line range on a new branch (never fuzzy diffs) | GitPython (`git diff/commit`) |
| 24 | `app/workflow.py` | `_create_file()` | Create mode: writes a brand-new file, refuses overwrites | pathlib + GitPython |
| 25 | `app/workflow.py` | `_delete_file()` | Delete mode: `git rm` + commit, refuses while the file is still referenced | GitPython |
| 26 | `app/workflow.py` | `_find_references()` | Scans the repo for imports of a doomed file (the deletion blast-radius check) | pathlib |
| 27 | `app/workflow.py` | `run_tests()` | Runs `pytest` inside the target repo | **subprocess** (stdlib) |
| 28 | `app/workflow.py` | `_branch_has_commits()` | Guarantees the PR will have a real diff | GitPython (`rev-list`) |
| 29 | `app/github_client.py` | `push_branch()` | Pushes the branch (token used in memory only, never stored) | GitPython + token URL |
| 30 | `app/github_client.py` | `create_pull_request()` | Opens the PR against the repo's default branch | **PyGithub** (GitHub REST API) |

### Scaffold mode (from-scratch builds, same `POST /tasks` door)

| # | File | Function | What happens | Library / package |
|---|------|----------|--------------|-------------------|
| 31 | `app/workflow.py` | `run_scaffold()` | Generates a whole project: plan, then one file per LLM call, then tests and PR | our code |
| 32 | `app/workflow.py` | `_reset_to_default()` | Puts the clone clean on the remote default branch before scaffolding | GitPython |
| 33 | `app/workflow.py` | `_repo_has_commit()` | Refuses scaffolding a completely empty repository (git cannot branch from nothing) | GitPython (`rev-parse --verify`) |
| 34 | `app/llm.py` | `plan_scaffold()` | Architecture-first: ordered file list with purposes, max 15 files, paths validated | httpx → LLM (JSON mode) |
| 35 | `app/llm.py` | `generate_file()` | Generates one file's full content, aware of the files already written | httpx → LLM (JSON mode) |
| 36 | `app/llm.py` | `_json_llm_call()` | Shared JSON-mode call to any OpenAI-compatible provider | httpx + json |

### API layer

| File | Endpoints | Library / package |
|------|-----------|-------------------|
| `app/main.py` | `POST /index`, `DELETE /index/{repo_id}?all=true`, `GET /search`, `POST /tasks`, `GET /health` | **FastAPI** + **Pydantic** (typed models, validation) served by **Uvicorn** |
| `app/config.py` | All settings from `.env`. The only module that touches secrets | **pydantic-settings** + **python-dotenv** |

---

## The guardrails

These rules are enforced in code, not just documentation:

- **Only `store.py` talks to ChromaDB.** Swap to pgvector or Qdrant by editing one file
- **Content-hash chunk IDs.** Unchanged code is never re-embedded; moved code gets its line numbers updated
- **Whole-chunk replacement over fuzzy diffs.** Edits land at exact line ranges; anything the LLM produces is validated first
- **Tests or it doesn't ship.** Test failures feed back to the LLM, max 3 attempts, then it gives up honestly
- **Never touches `main`.** Every change lands on a timestamped `feature/agent-*` branch, behind a PR
- **Path safety.** `pathlib` everywhere, `repo_id` pattern-validated against traversal, LLM-proposed paths checked
- **Secrets stay in `.env`.** Tokens never logged, never written to git remotes, never committed

---

## Quickstart

```powershell
# 1. Enable long paths (Windows), clone, enter
git config --global core.longpaths true
git clone <this-repo> codesage-ai
cd codesage-ai

# 2. Virtual environment + dependencies
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 3. Configure
copy .env.example .env        # then fill in the values (see below)

# 4. Run
uvicorn app.main:app --reload
# Swagger UI: http://127.0.0.1:8000/docs
```

### Filling in `.env`

| Variable | Where to get it |
|----------|-----------------|
| `GITHUB_TOKEN` | github.com, Settings, Developer settings, Fine-grained tokens. Only your target repos, Contents + Pull requests: Read and write |
| `LLM_PROVIDER` | `openai-compatible` (works with Groq, OpenRouter, OpenAI, Ollama...) or `mock` for testing without any API |
| `LLM_BASE_URL` | Groq: `https://api.groq.com/openai/v1` - OpenRouter: `https://openrouter.ai/api/v1` |
| `LLM_MODEL` | Groq: `llama-3.3-70b-versatile` - OpenRouter free: `qwen/qwen3-coder:free` |
| `LLM_API_KEY` | Your provider's console (Groq: console.groq.com, OpenRouter: openrouter.ai/keys) |

### First task, end to end

```jsonc
// POST /index
{ "repo_url": "https://github.com/you/your-repo.git", "repo_id": "your-repo" }

// GET /search?query=retry+logic&k=3&repo_id=your-repo

// POST /tasks
{
  "repo_url": "https://github.com/you/your-repo.git",
  "repo_id": "your-repo",
  "task": "add a retry with exponential backoff to the API client"
}
// -> 201 { "branch": "feature/agent-...", "tests": "passed", "pull_request": "https://github.com/you/your-repo/pull/1" }
```

### Example tasks that work well

- "Add input validation to the signup function"
- "Fix the bug where an expired token is not refreshed"
- "Add a rate limiter to the public endpoints"
- "Rename `fetch_data` to `fetch_records` and update all callers in this file"
- "Create a CONTRIBUTING.md explaining how to submit changes"
- "Add docstrings to every public function in `utils.py`"

---

## Project layout

```
app/
├── main.py          # FastAPI routes only, no business logic
├── config.py        # Settings from .env, no other module touches secrets
├── indexer.py       # Clone + pipeline orchestration
├── chunker.py       # tree-sitter AST chunking + text fallbacks
├── store.py         # All ChromaDB access lives here
├── retriever.py     # search(query, k), the only retrieval door
├── llm.py           # Provider-agnostic LLM calls
├── workflow.py      # The agent loop: plan, apply, test, PR
└── github_client.py # Push + PR with token-in-memory auth
tests/               # pytest
repos/               # cloned repos (git-ignored)
chroma_db/           # vector data (git-ignored, rebuildable)
```

## Known limits (honest list)

- The index is a snapshot. Re-index after the repo changes on GitHub
- Keyword search scans the full collection (fine for a few thousand chunks; swap in a real text index at scale)
- Target repos need Python tests for the retry loop to have teeth
- No background jobs yet: a long task holds its HTTP request open
