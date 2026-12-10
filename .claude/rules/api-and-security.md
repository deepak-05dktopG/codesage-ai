---
paths:
  - "app/main.py"
  - "app/config.py"
  - ".env.example"
---

# API & Security Rules

- **Endpoints:** Use REST naming: `POST /index`, `GET /search`, `POST /tasks`, `GET /health`.
- **Thin Routes:** `app/main.py` only parses Pydantic requests, calls service functions, and returns JSON with clear HTTP status codes (`200`, `201`, `400`, `404`, `500`).
- **Destructive Actions:** Require an explicit query/body flag (e.g., `all=true`) before deleting index data or cloned repos.
- **Swagger UI:** Ensure every endpoint has typed request/response models so `/docs` works out of the box.
- **Secrets & Logs:** Load tokens/keys exclusively via `app/config.py` from `.env`. Keep `.env.example` updated with variable names only. Never log secrets, API keys, or full source file contents.
- **GitHub Token & Privacy:** Require a fine-grained GitHub token scoped only to the target repository. Only send code to approved LLM/embedding providers.