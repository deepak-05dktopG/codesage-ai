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

| # | File | Function | What happens | Library used and why |
|---|------|----------|--------------|----------------------|
| 1 | `app/indexer.py` | `index_repo()` | Orchestrates: clone, pull latest, walk files, chunk, store, prune stale chunks | Pure Python. This is only a coordinator: it calls the other functions in the right order, so no external library is needed here |
| 2 | `app/indexer.py` | `clone_repo()` | Clones to `repos/<repo_id>` (or reuses the existing clone) | **GitPython**. A Python wrapper around the `git` command. Cloning means downloading a full copy of a GitHub repo, and GitPython lets us run that command from Python code and read its errors |
| 3 | `app/indexer.py` | `pull_latest()` | Resets the clone to the remote default branch so re-index reflects upstream merges | **GitPython** again. "Remote default branch" is whatever branch GitHub shows by default (usually `main`). We fetch and hard-reset so the local copy exactly matches what is on GitHub |
| 4 | `app/indexer.py` | `iter_indexable_files()` | Walks the repo, skipping `.git`, `.venv`, binaries, lock files | **pathlib** (built into Python). pathlib is Python's modern way to handle file paths safely on any OS; on Windows it stops us from hardcoding `\` or `/` |
| 5 | `app/chunker.py` | `chunk_file()` | Splits each file into chunks (see below) | **tree-sitter** + **tree-sitter-language-pack**. tree-sitter is a real code parser: it reads source code and builds a syntax tree, so it knows exactly where each function starts and ends. The language pack ships ready-made grammar files for 400+ languages, so one library handles Python, Java, Go, Rust and so on |
| 6 | `app/chunker.py` | `is_text_file()` | Docs and configs (`README`, YAML, TOML...) become text chunks | Pure Python. Just checks the file ending against a list we defined; no library needed |
| 7 | `app/chunker.py` | `_fixed_size_chunks()` | Fallback for unsupported languages and parse failures | Pure Python. Splits the file every N lines so that files the parser cannot handle are still searchable instead of being silently skipped |
| 8 | `app/indexer.py` | `_file_summary_chunk()` | One small "repo map" chunk per file, so the LLM can discover any file | **hashlib** (built-in). hashlib computes the SHA-256 hash we use as the chunk's unique ID, so identical content always gets the same ID |
| 9 | `app/store.py` | `add_chunks()` | Upserts into ChromaDB by content-hash ID (never duplicates) | **ChromaDB**. An open-source vector database. Its `upsert` command means "insert new, or update if the ID already exists". Text is embedded by the model you set in `.env` (see row 10), not by a built-in default |
| 10 | `app/store.py` | `get_collection()` | The **only** place in the codebase that opens ChromaDB | **ChromaDB `PersistentClient`** (database saved on disk in `chroma_db/`, so the index survives restarts) + **sentence-transformers** through Chroma's `SentenceTransformerEmbeddingFunction`. The embedding model comes strictly from `EMBEDDING_MODEL` in `.env`; if it is missing or invalid the store raises an error instead of silently using a default, because the index and every query must be embedded by the same model |
| 11 | `app/store.py` | `get_repo_chunk_index()` | Snapshots `{file: [chunk_ids]}` so re-indexing can detect deleted files | **ChromaDB** metadata filter (`get(where=...)`). Asks the database for only the chunks of one repo, without loading their text |
| 12 | `app/store.py` | `delete_ids()` | Prunes ghost chunks of files removed from the repo | **ChromaDB** `delete(ids=...)`. Removes chunks by their exact IDs |
| 13 | `app/indexer.py` | `unindex_repo()` | Full delete: removes the repo's chunks and its local clone | **shutil** (built-in) for deleting the folder tree, plus ChromaDB for the chunks |
| 14 | `app/store.py` | `delete_repo_chunks()` | Deletes every chunk belonging to one repo (the CRUD "D") | **ChromaDB** metadata filter. Finds all chunks tagged with that `repo_id` and deletes them |

### Retrieval (per task)

| # | File | Function | What happens | Library used and why |
|---|------|----------|--------------|----------------------|
| 15 | `app/retriever.py` | `search()` | **The only retrieval entry point.** Hybrid search, k = total fused results | Pure Python coordinator. It calls the two search methods below and merges them |
| 16 | `app/retriever.py` | `_vector_search()` | Semantic similarity via embeddings | **ChromaDB** `query()`. Semantic means "by meaning": the query text is converted into a vector (a long list of numbers), and the database returns the chunks whose vectors point in a similar direction. This finds code that means the same thing even if no words match |
| 17 | `app/retriever.py` | `_keyword_search()` | Exact-term matching (finds precise identifiers) | **ChromaDB** `get()` + plain Python string matching. Vector search alone is fuzzy, so this pass looks for the literal words from the query inside chunk text, which reliably finds exact function or class names |
| 18 | `app/retriever.py` | `_fuse()` | Reciprocal-rank fusion of both result lists | Pure Python. RRF is a small scoring formula: each result earns points based on its position in each list, and results found by both methods rise to the top |

### Agent loop (per task)

| # | File | Function | What happens | Library used and why |
|---|------|----------|--------------|----------------------|
| 19 | `app/workflow.py` | `run_task()` | **The router:** scaffold mode when the repo is not indexed yet or no indexed code relates to the task, edit mode otherwise | Pure Python. Decides which path the task takes based on whether retrieval found related code |
| 20 | `app/workflow.py` | `_build_repo_map()` | Returns the file listing (for the LLM) plus exact paths (for validation) | **pathlib**. Walks the files and reads just enough of each to count lines |
| 21 | `app/llm.py` | `generate_change()` | Asks the LLM; returns a plan plus a LIST of changes, each `{mode, target_file, start_line, end_line, new_code}` | **httpx**. A library for sending HTTP requests. LLM providers (Groq, OpenRouter, OpenAI...) are reached over HTTP, so we POST our prompt to their API URL. httpx is used instead of the `requests` library because it also supports async and has cleaner timeouts |
| 22 | `app/llm.py` | `_parse_change_response()` | Validates every change: real file, sane line range, safe path | **json** (built-in). The LLM is instructed to answer in JSON; this checks the answer is valid JSON and every field is sensible before we touch any file |
| 23 | `app/workflow.py` | `apply_change()` | Edit mode: replaces the exact line range on a new branch (never fuzzy diffs) | **GitPython**. Creates the branch, and stages/commits the edited file. We edit by line numbers (which we know from the chunk metadata) instead of applying LLM-written patches, because patches fail when surrounding lines differ |
| 24 | `app/workflow.py` | `_create_file()` | Create mode: writes a brand-new file, refuses overwrites | **pathlib** for writing the file, **GitPython** for the branch and commit |
| 25 | `app/workflow.py` | `_delete_file()` | Delete mode: `git rm` + commit, refuses while the file is still referenced | **GitPython** (`git rm`). git rm both deletes the file and records the deletion for the next commit |
| 26 | `app/workflow.py` | `_find_references()` | Scans the repo for imports of a doomed file (the deletion blast-radius check) | **pathlib**. Reads every indexable file and searches for the doomed file's name, so we never delete something other files still import |
| 27 | `app/workflow.py` | `run_tests()` | Runs `pytest` inside the target repo | **subprocess** (built-in). subprocess runs an external program (the target repo's pytest) as a separate process and captures its output, which is how we learn if tests passed or failed |
| 28 | `app/workflow.py` | `_branch_has_commits()` | Guarantees the PR will have a real diff | **GitPython** (`git rev-list --count`). Counts commits on the agent branch that are not on the default branch; zero means nothing to review |
| 29 | `app/github_client.py` | `push_branch()` | Pushes the branch (token used in memory only, never stored) | **GitPython** with the token placed in the push URL. Pushing uploads the local branch commits to GitHub. We build the push URL in memory so the token never lands in the repo's config file |
| 30 | `app/github_client.py` | `create_pull_request()` | Opens the PR against the repo's default branch | **PyGithub**. A library wrapping the GitHub REST API. After the branch is on GitHub, this calls the "create pull request" API endpoint with our token |

### Scaffold mode (from-scratch builds, same `POST /tasks` door)

| # | File | Function | What happens | Library used and why |
|---|------|----------|--------------|----------------------|
| 31 | `app/workflow.py` | `run_scaffold()` | Generates a whole project: plan, then one file per LLM call, then tests and PR | Pure Python coordinator for the steps below |
| 32 | `app/workflow.py` | `_reset_to_default()` | Puts the clone clean on the remote default branch before scaffolding | **GitPython** (fetch, checkout, hard reset) |
| 33 | `app/workflow.py` | `_repo_has_commit()` | Refuses scaffolding a completely empty repository (git cannot branch from nothing) | **GitPython** (`rev-parse --verify` checks that any commit exists) |
| 34 | `app/llm.py` | `plan_scaffold()` | Architecture-first: ordered file list with purposes, max 15 files, paths validated | **httpx** → LLM in JSON mode. Asking for a file *list* first keeps each LLM response small and reliable |
| 35 | `app/llm.py` | `generate_file()` | Generates one file's full content, aware of the files already written | **httpx** → LLM. One file per call, so no single response is big enough to hit token limits |
| 36 | `app/llm.py` | `_json_llm_call()` | Shared JSON-mode call to any OpenAI-compatible provider | **httpx** + **json**. "JSON mode" is an API option that forces the model to answer with valid JSON |

### API layer

| File | Endpoints | Library used and why |
|------|-----------|----------------------|
| `app/main.py` | `POST /index`, `DELETE /index/{repo_id}?all=true`, `GET /search`, `POST /tasks`, `GET /health` | **FastAPI** builds the HTTP endpoints from plain Python functions and generates the Swagger docs page automatically; **Pydantic** (used by FastAPI) checks every request body's types and patterns before our code runs; **Uvicorn** is the server program that actually listens on port 8000 |
| `app/config.py` | All settings from `.env`. The only module that touches secrets | **pydantic-settings** reads the `.env` file once, checks types, and fills defaults for anything missing; **python-dotenv** is the underlying `.env` file loader |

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
| `EMBEDDING_MODEL` | Any Hugging Face sentence-transformers model, e.g. `all-MiniLM-L6-v2` (fast) or `BAAI/bge-small-en-v1.5` (accurate). Mandatory: the app refuses to run without it and never falls back to a default, because index and query embeddings must come from the same model. If you change it, delete `chroma_db/` and re-index |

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

All through the same `POST /tasks` endpoint; the agent picks edit mode or scaffold mode automatically.

Edit mode (code related to the task already exists in the repo):

- "Add input validation to the signup function"
- "Fix the bug where an expired token is not refreshed"
- "Add a rate limiter to the public endpoints"
- "Rename `fetch_data` to `fetch_records` and update all callers in this file"
- "Delete `deprecated_helper.py`, it is no longer used"
- "Add docstrings to every public function in `utils.py`"

Scaffold mode (from-scratch builds; routed automatically when no indexed code relates to the task):

- "Create a React.js todo list application with components, state management and styling"
- "Create a Python CLI weather app with tests and a README"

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

- The index is a snapshot. Re-index after the repo changes on GitHub (re-indexing pulls the latest and prunes chunks of deleted files)
- Changing `EMBEDDING_MODEL` requires deleting `chroma_db/` and re-indexing; vectors from different models cannot be mixed
- Keyword search scans the full collection (fine for a few thousand chunks; swap in a real text index at scale)
- Target repos need Python tests for the retry loop to have teeth
- Scaffold mode cannot start from a completely empty repository; add one commit (e.g. a README) on GitHub first
- No background jobs yet: a long task holds its HTTP request open
