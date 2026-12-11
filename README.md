# codesage-ai

**An AI coding agent that opens pull requests.**

Give it a GitHub repository and a task in plain English, like "add a retry mechanism to the API client" or "fix the bug where expired tokens aren't refreshed", and codesage-ai reads the codebase, plans a change, writes it on a new branch, runs the tests, and opens a pull request for human review.

It never pushes to `main`. It never rewrites whole files. It always leaves a diff a human can review.

---

## Why this instead of a plain LLM agent

Most AI coding agents read files live and explore with grep. codesage-ai indexes the repo first and retrieves semantically. Here is how they compare on what matters:

| Test | codesage-ai (vector RAG) | Agent without vector DB (reads/greps live) |
|---|---|---|
| "Add pagination to the users endpoint" on a 500-file repo | One retrieval, one LLM call. Finds the right files even though "pagination" appears nowhere in their names | Many exploration round trips; often misses the serializer and touches only the route |
| "Find where we validate JWT tokens and add expiry logging" | Semantic search finds the auth module even if no file or function mentions "jwt" | Depends on grep keywords; fails if the code says `verify_credentials()` |
| Cost per task on a large repo | Low: a few thousand tokens in one call | High: 5 to 15 exploration calls, context resent each time |
| Free-tier usability (Groq/OpenRouter limits) | Comfortable: 1 to 3 LLM calls per task | Burns the daily quota on file exploration, often without finishing |
| Line numbers are always current | No: the index is a snapshot, re-index after upstream changes | Yes: reads the live file at task time |
| Cross-file changes (edit caller and callee) | Weak on its own; retrieval picks one target at a time | Strong: the agent can follow references across files |
| Setup before the first useful task | Required: clone, chunk, embed (minutes) | None |
| Small repo, one quick fix | Overkill: indexing is not worth it | Better: just read the files |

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

| # | File | Function | What happens |
|---|------|----------|--------------|
| 1 | `app/indexer.py` | `index_repo()` | Orchestrates: clone, walk files, chunk, store |
| 2 | `app/indexer.py` | `clone_repo()` | Clones to `repos/<repo_id>` (or reuses the existing clone) |
| 3 | `app/indexer.py` | `iter_indexable_files()` | Walks the repo, skipping `.git`, `.venv`, binaries, lock files |
| 4 | `app/chunker.py` | `chunk_file()` | Splits each file into chunks (see below) |
| 5 | `app/chunker.py` | `is_text_file()` | Docs and configs (`README`, YAML, TOML...) become text chunks |
| 6 | `app/chunker.py` | `_fixed_size_chunks()` | Fallback for unsupported languages and parse failures |
| 7 | `app/indexer.py` | `_file_summary_chunk()` | One small "repo map" chunk per file, so the LLM can discover any file |
| 8 | `app/store.py` | `add_chunks()` | Upserts into ChromaDB by content-hash ID (never duplicates) |
| 9 | `app/store.py` | `get_collection()` | The **only** place in the codebase that opens ChromaDB |

### Retrieval (per task)

| # | File | Function | What happens |
|---|------|----------|--------------|
| 10 | `app/retriever.py` | `search()` | **The only retrieval entry point.** Hybrid search, k = total fused results |
| 11 | `app/retriever.py` | `_vector_search()` | Semantic similarity via embeddings |
| 12 | `app/retriever.py` | `_keyword_search()` | Exact-term matching (finds precise identifiers) |
| 13 | `app/retriever.py` | `_fuse()` | Reciprocal-rank fusion of both result lists |

### Agent loop (per task)

| # | File | Function | What happens |
|---|------|----------|--------------|
| 14 | `app/workflow.py` | `run_task()` | The full loop: retrieve, plan, apply, test, retry, PR |
| 15 | `app/workflow.py` | `_build_repo_map()` | Lists every file so the LLM picks real paths (or proposes new ones) |
| 16 | `app/llm.py` | `generate_change()` | Asks the LLM; returns strict JSON: `{mode, target_file, plan, start_line, end_line, new_code}` |
| 17 | `app/llm.py` | `_parse_change_response()` | Validates the answer: real file, sane line range, safe path |
| 18 | `app/workflow.py` | `apply_change()` | Replaces the exact line range on a new branch (never fuzzy diffs) |
| 19 | `app/workflow.py` | `_create_file()` | Create-mode: writes a brand-new file, refuses overwrites |
| 20 | `app/workflow.py` | `run_tests()` | Runs `pytest` inside the target repo |
| 21 | `app/workflow.py` | `_branch_has_commits()` | Guarantees the PR will have a real diff |
| 22 | `app/github_client.py` | `push_branch()` | Pushes the branch (token used in memory only, never stored) |
| 23 | `app/github_client.py` | `create_pull_request()` | Opens the PR against the repo's default branch |

### API layer

| File | Endpoints |
|------|-----------|
| `app/main.py` | `POST /index`, `GET /search`, `POST /tasks`, `GET /health` |
| `app/config.py` | All settings from `.env`. The only module that touches secrets |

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
