# codesage-ai benchmark report

## Models

- EMBEDDING_MODEL: `all-MiniLM-L6-v2`
- LLM_MODEL: `meta/muse-ember-1.1:free`
- LLM_PROVIDER: `openai-compatible`

## Reset index: 200 in 34.0s

## Indexing

- Status: 201
- Time: 177.1s
- Response: `{
  "repo_id": "SkillMatch-AI",
  "chunks": 1339
}`

## Retrieval

| Query | Time (ms) | Top 5 results (file / name) |
|---|---|---|
| how does resume matching work | 1144 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\frontend\src\App.jsx / App, README.md / README.md, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / invoke_llm_chain |
| where are uploaded resumes parsed | 417 | README.md / README.md, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / index-Bz7aWGkW, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / extract_text_from_file |
| what does the match API return | 793 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / MatchResult, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-DEMCZyHj.css / index-DEMCZyHj, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / Mh |

- Average latency: 785 ms
- Maximum latency: 1144 ms

## Tasks

| Task | Time (s) | Status | Branch | PR link |
|---|---|---|---|---|
| add a docstring to the resume parsing function | 52.8 | 201 | feature/agent-20261215-072402-70ea | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/2 |
| create a CHANGELOG.md with an initial entry | 21.2 | 201 | feature/agent-20261215-072455-004e | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/3 |
| update the README setup instructions with the required environment variables | 69.8 | 201 | feature/agent-20261215-072517-8a34 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/4 |

## Diffs and verdicts

### add a docstring to the resume parsing function

```diff
diff --git a/backend/main.py b/backend/main.py
index ebad56f..16054f2 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,34 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx``,
+    collecting the text of every paragraph in document order. This
+    is the DOCX branch of the resume-parsing step used before the
+    extracted text is passed to the LLM matching chain.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX file, as read
+            from the ``UploadFile`` by ``extract_text_from_file``.
+
+    Returns:
+        The extracted resume text, with paragraphs joined by newline
+        characters. Returns an empty string if the document contains
+        no paragraphs.
+
+    Raises:
+        docx.opc.exceptions.PackageNotFoundError: If ``file_content``
+            is not a valid DOCX (ZIP) package.
+        ValueError: If the underlying document cannot be parsed.
+
+    Note:
+        Only body paragraphs are extracted; tables, headers, footers,
+        and text boxes are ignored, which is sufficient for the
+        downstream resume-matching step.
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +253,4 @@ async def resume_match_agent(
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
index 0000000..fb42b66
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,26 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0] - Initial Release
+
+### Added
+
+- Resume upload support for `.pdf` and `.docx` files, with text extraction using `pdfplumber` and `python-docx`.
+- Ability to choose a predefined job role or enter a custom job description.
+- AI-powered ATS match analysis using Google Gemini 2.5 Flash via LangChain with structured Pydantic output.
+- Match score (0-100) evaluating how well a resume aligns with a job description.
+- Missing keywords/skills detection (5-10 items) for skills present in the job description but absent from the resume.
+- Learning links for each missing skill, prioritizing free, high-quality courses (e.g., W3Schools, freeCodeCamp, edX, official documentation) with a Google search fallback.
+- Concise AI-generated summary feedback in a friendly, encouraging career-coach tone.
+- FastAPI backend with `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment of the frontend on Netlify and the backend on Render.
+
+[Unreleased]: https://github.com/deepak-05dktopG/SkillMatch-AI/compare/v1.0.0...HEAD
+[1.0.0]: https://github.com/deepak-05dktopG/SkillMatch-AI/releases/tag/v1.0.0
diff --git a/backend/main.py b/backend/main.py
index ebad56f..16054f2 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,34 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx``,
+    collecting the text of every paragraph in document order. This
+    is the DOCX branch of the resume-parsing step used before the
+    extracted text is passed to the LLM matching chain.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX file, as read
+            from the ``UploadFile`` by ``extract_text_from_file``.
+
+    Returns:
+        The extracted resume text, with paragraphs joined by newline
+        characters. Returns an empty string if the document contains
+        no paragraphs.
+
+    Raises:
+        docx.opc.exceptions.PackageNotFoundError: If ``file_content``
+            is not a valid DOCX (ZIP) package.
+        ValueError: If the underlying document cannot be parsed.
+
+    Note:
+        Only body paragraphs are extracted; tables, headers, footers,
+        and text boxes are ignored, which is sufficient for the
+        downstream resume-matching step.
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +253,4 @@ async def resume_match_agent(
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
index 0000000..fb42b66
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,26 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0] - Initial Release
+
+### Added
+
+- Resume upload support for `.pdf` and `.docx` files, with text extraction using `pdfplumber` and `python-docx`.
+- Ability to choose a predefined job role or enter a custom job description.
+- AI-powered ATS match analysis using Google Gemini 2.5 Flash via LangChain with structured Pydantic output.
+- Match score (0-100) evaluating how well a resume aligns with a job description.
+- Missing keywords/skills detection (5-10 items) for skills present in the job description but absent from the resume.
+- Learning links for each missing skill, prioritizing free, high-quality courses (e.g., W3Schools, freeCodeCamp, edX, official documentation) with a Google search fallback.
+- Concise AI-generated summary feedback in a friendly, encouraging career-coach tone.
+- FastAPI backend with `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment of the frontend on Netlify and the backend on Render.
+
+[Unreleased]: https://github.com/deepak-05dktopG/SkillMatch-AI/compare/v1.0.0...HEAD
+[1.0.0]: https://github.com/deepak-05dktopG/SkillMatch-AI/releases/tag/v1.0.0
diff --git a/README.md b/README.md
index 9b160c9..b4a176c 100644
--- a/README.md
+++ b/README.md
@@ -81,40 +81,73 @@ SkillMatch-AI/
 ```
 
 ### 🚀 Backend Setup (FastAPI)
-```
+
+```bash
 cd backend
 python -m venv venv
-venv\Scripts\activate  # (or source venv/bin/activate for Mac/Linux)
+venv\Scripts\activate  # Windows
+# source venv/bin/activate  # macOS/Linux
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
+#### Backend environment variables (required)
+
+Create a `.env` file in `backend/` (see `backend/.env.example`); never commit it:
+
+```env
+# Required: Google Gemini API key from https://aistudio.google.com/app/apikey
 GEMINI_API_KEY=your_api_key_here
-⚙️ API Endpoints
-POST /api/match   → Upload resume & get match analysis
-GET  /health      → Server status check
+# Optional locally: Render sets PORT automatically (see backend/Procfile); locally uvicorn defaults to 8000.
+# PORT=8000
 ```
+
+| Variable | Required | Description |
+| --- | --- | --- |
+| `GEMINI_API_KEY` | Yes | API key for Google Gemini via LangChain (`langchain-google-genai`). Required for `POST /api/match`; get a key at https://aistudio.google.com/app/apikey |
+| `PORT` | No (deployment) | Port bound on Render via `backend/Procfile`: `uvicorn main:app --host 0.0.0.0 --port $PORT`. Leave unset locally and use `--reload` (defaults to 8000). |
+
+On Render, set `GEMINI_API_KEY` in the service Environment settings instead of using a `.env` file.
+
+```bash
+uvicorn main:app --reload  # http://localhost:8000
+```
+
+🧩 Dependencies: `fastapi`, `uvicorn`, `langchain`, `langchain-google-genai`, `pydantic`, `pdfplumber`, `python-docx`
+
+⚙️ API Endpoints
+
+- `POST /api/match` → Upload resume & get match analysis
+- `GET /health` → Server status check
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
 
+#### Frontend environment variables (required)
+
+Create a `.env` file in `frontend/` (see `frontend/.env.example`); never commit it. Vite only exposes variables prefixed with `VITE_`:
+
+```env
+# Required: base URL of the FastAPI backend, with no trailing slash
+VITE_API_URL=http://localhost:8000
 ```
+
+| Variable | Required | Description |
+| --- | --- | --- |
+| `VITE_API_URL` | Yes | Base URL of the FastAPI backend the React app calls. Use `http://localhost:8000` locally, or your deployed backend URL (e.g. `https://skillmatch-ai-api.onrender.com`) in production. |
+
+On Netlify, set `VITE_API_URL` in the site Environment settings and redeploy. Vite bakes env vars in at build time, so restart `npm run dev` locally (or redeploy) after changing them.
+
+```bash
+npm run dev
+```
+
+⚙️ Dependencies: `react`, `react-dom`, `axios`, `bootstrap`, `framer-motion`
 ---
 ### 🌐 Deployment
 ```
@@ -160,7 +193,3 @@ Git
 <p align="center">
  ⭐ If you found this project helpful, don’t forget to **star the repo** and support my journey!  
 </p>
-
-
-
-
diff --git a/backend/.env.example b/backend/.env.example
new file mode 100644
index 0000000..a0a494d
--- /dev/null
+++ b/backend/.env.example
@@ -0,0 +1,5 @@
+# Copy this file to .env in the backend directory and fill in your values. Never commit .env.
+# Required: Google Gemini API key from https://aistudio.google.com/app/apikey
+GEMINI_API_KEY=your_api_key_here
+# Optional: Render sets PORT automatically (see Procfile); locally uvicorn defaults to 8000.
+# PORT=8000
diff --git a/backend/main.py b/backend/main.py
index ebad56f..16054f2 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,9 +86,34 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    """Extract text from a DOCX resume file.
+
+    Parses the raw bytes of a ``.docx`` file using ``python-docx``,
+    collecting the text of every paragraph in document order. This
+    is the DOCX branch of the resume-parsing step used before the
+    extracted text is passed to the LLM matching chain.
+
+    Args:
+        file_content: Raw bytes of the uploaded DOCX file, as read
+            from the ``UploadFile`` by ``extract_text_from_file``.
+
+    Returns:
+        The extracted resume text, with paragraphs joined by newline
+        characters. Returns an empty string if the document contains
+        no paragraphs.
+
+    Raises:
+        docx.opc.exceptions.PackageNotFoundError: If ``file_content``
+            is not a valid DOCX (ZIP) package.
+        ValueError: If the underlying document cannot be parsed.
+
+    Note:
+        Only body paragraphs are extracted; tables, headers, footers,
+        and text boxes are ignored, which is sufficient for the
+        downstream resume-matching step.
+    """
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    doc = Document(io.BytesIO(file_content))
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
@@ -228,4 +253,4 @@ async def resume_match_agent(
         raise HTTPException(
             status_code=500,
             detail=f"AI processing failed. Please try again later. Error: {e}"
-        )
\ No newline at end of file
+        )
diff --git a/frontend/.env.example b/frontend/.env.example
new file mode 100644
index 0000000..6404693
--- /dev/null
+++ b/frontend/.env.example
@@ -0,0 +1,6 @@
+# Copy this file to .env in the frontend directory and fill in your values. Never commit .env.
+# Required: base URL of the FastAPI backend, with no trailing slash.
+# Local development example:
+VITE_API_URL=http://localhost:8000
+# Production example:
+# VITE_API_URL=https://skillmatch-ai-api.onrender.com
```

Verdict:

## Total run time: 358.0s
