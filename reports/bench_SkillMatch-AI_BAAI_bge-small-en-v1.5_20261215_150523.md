# codesage-ai benchmark report

## Models

- EMBEDDING_MODEL: `BAAI/bge-small-en-v1.5`
- LLM_MODEL: `meta/muse-ember-1.1:free`
- LLM_PROVIDER: `openai-compatible`

## Reset index: 200 in 35.8s

## Indexing

- Status: 201
- Time: 435.9s
- Response: `{
  "repo_id": "SkillMatch-AI",
  "chunks": 1339
}`

## Retrieval

| Query | Time (ms) | Top 5 results (file / name) |
|---|---|---|
| how does resume matching work | 391 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / invoke_llm_chain, README.md / README.md, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\frontend\src\App.jsx / App |
| where are uploaded resumes parsed | 295 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / index-Bz7aWGkW, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / index-Bz7aWGkW, README.md / README.md |
| what does the match API return | 310 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / invoke_llm_chain, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-DEMCZyHj.css / index-DEMCZyHj, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / MatchResult, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README |

- Average latency: 332 ms
- Maximum latency: 391 ms

## Tasks

| Task | Time (s) | Status | Branch | PR link |
|---|---|---|---|---|
| add a docstring to the resume parsing function | 62.1 | 201 | feature/agent-20261215-093235-0f03 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/8 |
| create a CHANGELOG.md with an initial entry | 24.5 | 201 | feature/agent-20261215-093337-9542 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/9 |
| update the README setup instructions with the required environment variables | 81.5 | 201 | feature/agent-20261215-093402-c0a9 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/10 |

## Diffs and verdicts

### add a docstring to the resume parsing function

```diff
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d49bdf0 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,31 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx`` and
+    joins the text of every paragraph into a single string. This is
+    part of the resume parsing pipeline (used via
+    ``extract_text_from_file``) before the extracted text is passed
+    to the LLM matching chain in ``resume_match_agent``.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX resume file,
+            as read from the ``UploadFile`` in the request.
+
+    Returns:
+        The extracted resume text, with paragraph texts joined by
+        newline characters. Returns an empty string if the document
+        contains no paragraphs.
+
+    Raises:
+        Exception: Propagated from ``python-docx`` if ``file_content``
+            is not a valid DOCX file. Callers are expected to handle
+            this (e.g. ``resume_match_agent`` converts it to an
+            HTTP 500 response).
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +250,4 @@ async def resume_match_agent(
         raise HTTPException(
             status_code=500,
             detail=f"AI processing failed. Please try again later. Error: {e}"
-        )
\ No newline at end of file
+        )
```

Verdict:

### create a CHANGELOG.md with an initial entry

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
new file mode 100644
index 0000000..029c982
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,21 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0]
+
+### Added
+
+- Initial release of SkillMatch AI, an AI-powered resume analyzer that evaluates candidate resumes against job roles.
+- Resume upload for `.pdf` and `.docx` files, with text extraction using `pdfplumber` and `python-docx`.
+- Ability to choose a predefined job role or enter a custom job role.
+- AI-powered ATS match score (%), highlighting of missing keywords/skills, and AI-generated summary feedback.
+- Resume analysis powered by Google Gemini 2.5 Flash via LangChain structured output, with Pydantic-validated responses.
+- FastAPI backend exposing `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment of the frontend on Netlify and the backend on Render.
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d49bdf0 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,31 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx`` and
+    joins the text of every paragraph into a single string. This is
+    part of the resume parsing pipeline (used via
+    ``extract_text_from_file``) before the extracted text is passed
+    to the LLM matching chain in ``resume_match_agent``.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX resume file,
+            as read from the ``UploadFile`` in the request.
+
+    Returns:
+        The extracted resume text, with paragraph texts joined by
+        newline characters. Returns an empty string if the document
+        contains no paragraphs.
+
+    Raises:
+        Exception: Propagated from ``python-docx`` if ``file_content``
+            is not a valid DOCX file. Callers are expected to handle
+            this (e.g. ``resume_match_agent`` converts it to an
+            HTTP 500 response).
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +250,4 @@ async def resume_match_agent(
         raise HTTPException(
             status_code=500,
             detail=f"AI processing failed. Please try again later. Error: {e}"
-        )
\ No newline at end of file
+        )
```

Verdict:

### update the README setup instructions with the required environment variables

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
new file mode 100644
index 0000000..029c982
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,21 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0]
+
+### Added
+
+- Initial release of SkillMatch AI, an AI-powered resume analyzer that evaluates candidate resumes against job roles.
+- Resume upload for `.pdf` and `.docx` files, with text extraction using `pdfplumber` and `python-docx`.
+- Ability to choose a predefined job role or enter a custom job role.
+- AI-powered ATS match score (%), highlighting of missing keywords/skills, and AI-generated summary feedback.
+- Resume analysis powered by Google Gemini 2.5 Flash via LangChain structured output, with Pydantic-validated responses.
+- FastAPI backend exposing `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment of the frontend on Netlify and the backend on Render.
diff --git a/README.md b/README.md
index 9b160c9..dfda28c 100644
--- a/README.md
+++ b/README.md
@@ -68,62 +68,104 @@ SkillMatch-AI/
 │   ├── models/                # Pydantic schemas
 │   ├── utils/                 # Resume parsing functions
 │   ├── requirements.txt
+│   ├── .env.example           # Copy to .env and set GEMINI_API_KEY
 │   └── ...
 │
 ├── frontend/
 │   ├── src/                   # React components
 │   ├── public/                # Static assets
-│   ├── .env                   # API URL config
+│   ├── .env.example           # Copy to .env and set VITE_API_URL
 │   ├── vite.config.js
 │   └── package.json
 │
 └── README.md
 ```
 
+### 🔑 Required Environment Variables (at a glance)
+
+| Variable | Used by | Required | Local example | Production |
+| --- | --- | --- | --- | --- |
+| `GEMINI_API_KEY` | Backend (FastAPI / Gemini) | Yes | `GEMINI_API_KEY=your_api_key_here` in `backend/.env` | Set in Render dashboard (Backend service → Environment) |
+| `VITE_API_URL` | Frontend (React + Vite) | Yes | `VITE_API_URL=http://localhost:8000` in `frontend/.env` | Set in Netlify dashboard to `https://skillmatch-ai-api.onrender.com` |
+
+> Never commit a real `.env` file or API key. Commit only `.env.example` with placeholder values. Restart the backend after changing `backend/.env`, and restart/rebuild the frontend after changing `frontend/.env` (Vite reads env vars at startup/build time).
+
 ### 🚀 Backend Setup (FastAPI)
-```
+
+```bash
 cd backend
 python -m venv venv
-venv\Scripts\activate  # (or source venv/bin/activate for Mac/Linux)
+venv\Scripts\activate  # Windows — or: source venv/bin/activate (Mac/Linux)
 pip install -r requirements.txt
-uvicorn main:app --reload
-🧩 Dependencies
-fastapi
-uvicorn
-langchain
-langchain-google-genai
-pydantic
-pdfplumber
-python-docx
-🌐 Environment Variables (Render)
+```
+
+Create `backend/.env` (copy the example, then fill in your key):
+
+```bash
+cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
+```
+
+```ini
+# backend/.env
 GEMINI_API_KEY=your_api_key_here
-⚙️ API Endpoints
-POST /api/match   → Upload resume & get match analysis
-GET  /health      → Server status check
 ```
+
+- `GEMINI_API_KEY` (**required**) — Google Gemini API key used by the backend to call the AI model. Get one at https://aistudio.google.com/app/apikey . Without it the `/api/match` endpoint cannot run.
+- `PORT` (optional, production only) — Render injects `PORT` automatically; locally just pass `--port 8000` to uvicorn as shown below.
+
+Run the backend:
+
+```bash
+uvicorn main:app --reload --port 8000
+```
+
+🧩 Dependencies: `fastapi`, `uvicorn`, `langchain`, `langchain-google-genai`, `pydantic`, `pdfplumber`, `python-docx` (see `backend/requirements.txt`).
+
+⚙️ API Endpoints
+
+- `POST /api/match` → Upload resume & get match analysis
+- `GET  /health` → Server status check
+
 ---
 
 ### 🎨 Frontend Setup (React + Vite)
-```
+
+```bash
 cd frontend
 npm install
-🧾 Create .env file in frontend:
-VITE_API_URL= your backend api
-▶️ Run the app:
-nom run dev
-⚙️ Dependencies
-react, react-dom, axios, bootstrap, framer-motion
+```
+
+Create `frontend/.env` (copy the example, then point it at your backend):
 
+```bash
+cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
 ```
----
-### 🌐 Deployment
+
+```ini
+# frontend/.env — local development
+VITE_API_URL=http://localhost:8000
 ```
-| Platform       | Purpose  | URL                                                                              |
-| -------------- | -------- | -------------------------------------------------------------------------------- |
-| 💻 **Netlify** | Frontend | [https://skillmatch-ai.netlify.app](https://skillmatch-ai.netlify.app)           |
-| ⚙️ **Render**  | Backend  |                                                                                  |
 
+- `VITE_API_URL` (**required**) — Base URL of the FastAPI backend, with no trailing slash. Use `http://localhost:8000` for local development and `https://skillmatch-ai-api.onrender.com` for the deployed site. Only variables prefixed with `VITE_` are exposed to the browser, so never put secrets (such as `GEMINI_API_KEY`) in the frontend `.env`.
+
+Run the app:
+
+```bash
+npm run dev
 ```
+
+⚙️ Dependencies: `react`, `react-dom`, `axios`, `bootstrap`, `framer-motion` (see `frontend/package.json`).
+
+---
+
+### 🌐 Deployment
+
+| Platform | Purpose | URL | Environment variables |
+| --- | --- | --- | --- |
+| 💻 **Netlify** | Frontend | [https://skillmatch-ai.netlify.app](https://skillmatch-ai.netlify.app) | `VITE_API_URL=https://skillmatch-ai-api.onrender.com` |
+| ⚙️ **Render** | Backend | [https://skillmatch-ai-api.onrender.com](https://skillmatch-ai-api.onrender.com) | `GEMINI_API_KEY=<your_gemini_api_key>` |
+
+Set the variables above in the Render/Netlify dashboards (not in a committed `.env`), then redeploy/rebuild so the new values take effect — especially for `VITE_API_URL`, which Vite embeds at build time.
 ---
 ### 📦 Requirement  
 ```
@@ -160,7 +202,3 @@ Git
 <p align="center">
  ⭐ If you found this project helpful, don’t forget to **star the repo** and support my journey!  
 </p>
-
-
-
-
diff --git a/backend/.env.example b/backend/.env.example
new file mode 100644
index 0000000..4e5b2aa
--- /dev/null
+++ b/backend/.env.example
@@ -0,0 +1,6 @@
+# Copy this file to .env and fill in your real key:  cp .env.example .env
+# Never commit your real .env or API key.
+# Required: Google Gemini API key — get one at https://aistudio.google.com/app/apikey
+GEMINI_API_KEY=your_gemini_api_key_here
+# Optional locally (Render injects PORT automatically in production):
+# PORT=8000
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d49bdf0 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,31 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx`` and
+    joins the text of every paragraph into a single string. This is
+    part of the resume parsing pipeline (used via
+    ``extract_text_from_file``) before the extracted text is passed
+    to the LLM matching chain in ``resume_match_agent``.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX resume file,
+            as read from the ``UploadFile`` in the request.
+
+    Returns:
+        The extracted resume text, with paragraph texts joined by
+        newline characters. Returns an empty string if the document
+        contains no paragraphs.
+
+    Raises:
+        Exception: Propagated from ``python-docx`` if ``file_content``
+            is not a valid DOCX file. Callers are expected to handle
+            this (e.g. ``resume_match_agent`` converts it to an
+            HTTP 500 response).
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +250,4 @@ async def resume_match_agent(
         raise HTTPException(
             status_code=500,
             detail=f"AI processing failed. Please try again later. Error: {e}"
-        )
\ No newline at end of file
+        )
diff --git a/frontend/.env.example b/frontend/.env.example
new file mode 100644
index 0000000..8973ac6
--- /dev/null
+++ b/frontend/.env.example
@@ -0,0 +1,6 @@
+# Copy this file to .env and adjust for your environment:  cp .env.example .env
+# Never commit your real .env. Only VITE_-prefixed variables are exposed to the browser.
+# Required: base URL of the FastAPI backend, no trailing slash.
+# Local development:
+VITE_API_URL=http://localhost:8000
+# Production (Netlify): VITE_API_URL=https://skillmatch-ai-api.onrender.com
```

Verdict:

## Total run time: 641.5s
