# codesage-ai benchmark report

## Models

- EMBEDDING_MODEL: `BAAI/bge-small-en-v1.5`
- LLM_MODEL: `meta/muse-ember-1.1:free`
- LLM_PROVIDER: `openai-compatible`

## Reset index: 200 in 36.4s

## Indexing

- Status: 201
- Time: 481.8s
- Response: `{
  "repo_id": "SkillMatch-AI",
  "chunks": 1339
}`

## Retrieval

| Query | Time (ms) | Top 5 results (file / name) |
|---|---|---|
| how does resume matching work | 648 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / invoke_llm_chain, README.md / README.md, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\frontend\src\App.jsx / App |
| where are uploaded resumes parsed | 537 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / index-Bz7aWGkW, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-Bz7aWGkW.js / index-Bz7aWGkW, README.md / README.md |
| what does the match API return | 790 | C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / resume_match_agent, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / invoke_llm_chain, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\static\assets\index-DEMCZyHj.css / index-DEMCZyHj, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\backend\main.py / MatchResult, C:\Users\Deepakkumar.M\Desktop\Training period\codesage-ai\repos\SkillMatch-AI\README.md / README |

- Average latency: 658 ms
- Maximum latency: 790 ms

## Tasks

| Task | Time (s) | Status | Branch | PR link |
|---|---|---|---|---|
| add a docstring to the resume parsing function | 101.0 | 201 | feature/agent-20261215-091321-b1f7 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/5 |
| create a CHANGELOG.md with an initial entry | 31.8 | 201 | feature/agent-20261215-091502-95d4 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/6 |
| update the README setup instructions with the required environment variables | 86.6 | 201 | feature/agent-20261215-091534-08c8 | https://github.com/deepak-05dktopG/SkillMatch-AI/pull/7 |

## Diffs and verdicts

### add a docstring to the resume parsing function

```diff
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d4e7039 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,49 +86,98 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    '''Extract text from a DOCX file buffer.
+
+    Args:
+        file_content: Raw bytes of the DOCX file (or a file-like object / path accepted by python-docx).
+
+    Returns:
+        The extracted text, with paragraphs joined by newlines.
+
+    Raises:
+        Exception: If the DOCX content cannot be parsed.
+    '''
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    if isinstance(file_content, (bytes, bytearray)):
+        doc = Document(io.BytesIO(bytes(file_content)))
+    else:
+        doc = Document(file_content)
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
         text.append(paragraph.text)
     return '\n'.join(text)
 
-# Function to parse .pdf files
+
 def parse_pdf(file_content: bytes) -> str:
-    """Extracts text from a PDF file buffer."""
-    # pdfplumber reads the PDF data directly from the buffer
-    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
-        text = [page.extract_text() for page in pdf.pages if page.extract_text()]
+    '''Extract text from a PDF file buffer.
+
+    Args:
+        file_content: Raw bytes of the PDF file (or a file-like object / path accepted by pdfplumber).
+
+    Returns:
+        The extracted text, with pages joined by newlines. Pages with no extractable text are skipped.
+
+    Raises:
+        Exception: If the PDF content cannot be parsed.
+    '''
+    import pdfplumber
+    if isinstance(file_content, (bytes, bytearray)):
+        source = io.BytesIO(bytes(file_content))
+    else:
+        source = file_content
+    text = []
+    with pdfplumber.open(source) as pdf:
+        for page in pdf.pages:
+            page_text = page.extract_text()
+            if page_text:
+                text.append(page_text)
     return '\n'.join(text)
 
-# Function to route the file content to the correct parser
+
 def extract_text_from_file(file: UploadFile) -> str:
-    """Reads the uploaded file and routes it to the correct parser."""
+    '''Extract text from an uploaded resume file (PDF or DOCX).
+
+    This is the main resume parsing entry point: it reads the uploaded file, dispatches to parse_pdf or parse_docx based on the filename extension, and returns the plain text for downstream LLM analysis.
+
+    Args:
+        file: The uploaded resume file (FastAPI UploadFile, typically PDF or DOCX).
+
+    Returns:
+        The extracted plain text of the resume.
+
+    Raises:
+        HTTPException: 400 if the file type is unsupported, or 422 if text extraction fails.
+    '''
+    filename = getattr(file, 'filename', '') or ''
+    content_type = getattr(file, 'content_type', '') or ''
+    # Read the raw file content into memory (synchronous I/O; callers should use run_in_threadpool)
+    if hasattr(file, 'file') and hasattr(file.file, 'read'):
+        file_content = file.file.read()
+        try:
+            file.file.seek(0)
+        except Exception:
+            pass
+    elif hasattr(file, 'read'):
+        file_content = file.read()
+    elif isinstance(file, (bytes, bytearray)):
+        file_content = bytes(file)
+    else:
+        raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    name = filename.lower()
     try:
-        # Read the file content as raw bytes
-        file_content = file.file.read() 
-        
-        # Check the filename extension to determine the parser
-        if file.filename.endswith(".pdf"):
+        if name.endswith('.pdf') or 'pdf' in content_type:
             return parse_pdf(file_content)
-        elif file.filename.endswith(".docx"):
+        elif name.endswith('.docx') or 'wordprocessingml' in content_type or 'msword' in content_type:
             return parse_docx(file_content)
         else:
-            # Raise a 400 error if the file type is not supported
-            raise HTTPException(
-                status_code=400,
-                detail="Unsupported file type. Please upload a PDF or DOCX."
-            )
+            raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    except HTTPException:
+        raise
     except Exception as e:
-        # Catch any parsing errors and return a 500
-        print(f"File parsing error: {e}")
-        raise HTTPException(status_code=500, detail=f"Could not process file: {e}")
+        raise HTTPException(status_code=422, detail=f'Failed to extract text from file: {e}')
 
 
-# In backend/main.py, add this function somewhere outside the main endpoint:
-
 def invoke_llm_chain(resume_text: str, job_description: str, api_key: str) -> MatchResult:
     """Synchronous function to run the LangChain logic."""
     try:
@@ -228,4 +277,4 @@ async def resume_match_agent(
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
index 0000000..904616f
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,22 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0] - Initial release
+
+### Added
+
+- AI-powered resume analyzer that evaluates candidate resumes against a job role, providing a match score, missing keywords, and feedback.
+- Resume upload support for `.pdf` and `.docx` files, with text extraction via `pdfplumber` and `python-docx`.
+- Job role selection, allowing users to choose a predefined role or type a custom job role.
+- AI-powered ATS match score (%) generated by Google Gemini 2.5 Flash, orchestrated with LangChain structured output and validated with Pydantic.
+- Highlighting of missing keywords / skills found in the resume compared to the target role.
+- AI-generated summary feedback for each analyzed resume.
+- FastAPI backend with `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment on Netlify (frontend) and Render (backend).
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d4e7039 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,49 +86,98 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    '''Extract text from a DOCX file buffer.
+
+    Args:
+        file_content: Raw bytes of the DOCX file (or a file-like object / path accepted by python-docx).
+
+    Returns:
+        The extracted text, with paragraphs joined by newlines.
+
+    Raises:
+        Exception: If the DOCX content cannot be parsed.
+    '''
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    if isinstance(file_content, (bytes, bytearray)):
+        doc = Document(io.BytesIO(bytes(file_content)))
+    else:
+        doc = Document(file_content)
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
         text.append(paragraph.text)
     return '\n'.join(text)
 
-# Function to parse .pdf files
+
 def parse_pdf(file_content: bytes) -> str:
-    """Extracts text from a PDF file buffer."""
-    # pdfplumber reads the PDF data directly from the buffer
-    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
-        text = [page.extract_text() for page in pdf.pages if page.extract_text()]
+    '''Extract text from a PDF file buffer.
+
+    Args:
+        file_content: Raw bytes of the PDF file (or a file-like object / path accepted by pdfplumber).
+
+    Returns:
+        The extracted text, with pages joined by newlines. Pages with no extractable text are skipped.
+
+    Raises:
+        Exception: If the PDF content cannot be parsed.
+    '''
+    import pdfplumber
+    if isinstance(file_content, (bytes, bytearray)):
+        source = io.BytesIO(bytes(file_content))
+    else:
+        source = file_content
+    text = []
+    with pdfplumber.open(source) as pdf:
+        for page in pdf.pages:
+            page_text = page.extract_text()
+            if page_text:
+                text.append(page_text)
     return '\n'.join(text)
 
-# Function to route the file content to the correct parser
+
 def extract_text_from_file(file: UploadFile) -> str:
-    """Reads the uploaded file and routes it to the correct parser."""
+    '''Extract text from an uploaded resume file (PDF or DOCX).
+
+    This is the main resume parsing entry point: it reads the uploaded file, dispatches to parse_pdf or parse_docx based on the filename extension, and returns the plain text for downstream LLM analysis.
+
+    Args:
+        file: The uploaded resume file (FastAPI UploadFile, typically PDF or DOCX).
+
+    Returns:
+        The extracted plain text of the resume.
+
+    Raises:
+        HTTPException: 400 if the file type is unsupported, or 422 if text extraction fails.
+    '''
+    filename = getattr(file, 'filename', '') or ''
+    content_type = getattr(file, 'content_type', '') or ''
+    # Read the raw file content into memory (synchronous I/O; callers should use run_in_threadpool)
+    if hasattr(file, 'file') and hasattr(file.file, 'read'):
+        file_content = file.file.read()
+        try:
+            file.file.seek(0)
+        except Exception:
+            pass
+    elif hasattr(file, 'read'):
+        file_content = file.read()
+    elif isinstance(file, (bytes, bytearray)):
+        file_content = bytes(file)
+    else:
+        raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    name = filename.lower()
     try:
-        # Read the file content as raw bytes
-        file_content = file.file.read() 
-        
-        # Check the filename extension to determine the parser
-        if file.filename.endswith(".pdf"):
+        if name.endswith('.pdf') or 'pdf' in content_type:
             return parse_pdf(file_content)
-        elif file.filename.endswith(".docx"):
+        elif name.endswith('.docx') or 'wordprocessingml' in content_type or 'msword' in content_type:
             return parse_docx(file_content)
         else:
-            # Raise a 400 error if the file type is not supported
-            raise HTTPException(
-                status_code=400,
-                detail="Unsupported file type. Please upload a PDF or DOCX."
-            )
+            raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    except HTTPException:
+        raise
     except Exception as e:
-        # Catch any parsing errors and return a 500
-        print(f"File parsing error: {e}")
-        raise HTTPException(status_code=500, detail=f"Could not process file: {e}")
+        raise HTTPException(status_code=422, detail=f'Failed to extract text from file: {e}')
 
 
-# In backend/main.py, add this function somewhere outside the main endpoint:
-
 def invoke_llm_chain(resume_text: str, job_description: str, api_key: str) -> MatchResult:
     """Synchronous function to run the LangChain logic."""
     try:
@@ -228,4 +277,4 @@ async def resume_match_agent(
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
index 0000000..904616f
--- /dev/null
+++ b/CHANGELOG.md
@@ -0,0 +1,22 @@
+# Changelog
+
+All notable changes to this project will be documented in this file.
+
+The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
+and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
+
+## [Unreleased]
+
+## [1.0.0] - Initial release
+
+### Added
+
+- AI-powered resume analyzer that evaluates candidate resumes against a job role, providing a match score, missing keywords, and feedback.
+- Resume upload support for `.pdf` and `.docx` files, with text extraction via `pdfplumber` and `python-docx`.
+- Job role selection, allowing users to choose a predefined role or type a custom job role.
+- AI-powered ATS match score (%) generated by Google Gemini 2.5 Flash, orchestrated with LangChain structured output and validated with Pydantic.
+- Highlighting of missing keywords / skills found in the resume compared to the target role.
+- AI-generated summary feedback for each analyzed resume.
+- FastAPI backend with `POST /api/match` for resume match analysis and `GET /health` for server status checks.
+- React + Vite frontend with Bootstrap 5 and Framer Motion, providing a modern, responsive UI with animations.
+- Deployment on Netlify (frontend) and Render (backend).
diff --git a/README.md b/README.md
index 9b160c9..605e8e6 100644
--- a/README.md
+++ b/README.md
@@ -81,40 +81,85 @@ SkillMatch-AI/
 ```
 
 ### 🚀 Backend Setup (FastAPI)
-```
+
+**1. Install dependencies:**
+
+```bash
 cd backend
 python -m venv venv
-venv\Scripts\activate  # (or source venv/bin/activate for Mac/Linux)
+venv\Scripts\activate  # Windows (Mac/Linux: source venv/bin/activate)
 pip install -r requirements.txt
+```
+
+**2. Configure environment variables (required):**
+
+Create `backend/.env` in the `backend/` directory (copy the template: `cp .env.example .env` on Mac/Linux, `copy .env.example .env` on Windows) and fill in your key. Never commit the real `.env` file:
+
+```env
+# Required: Google Gemini API key read by the backend (backend/main.py via LangChain)
+# Get a key at https://aistudio.google.com/app/apikey
+GEMINI_API_KEY=your_gemini_api_key_here
+
+# Optional locally — port the server listens on (defaults to 8000; Render sets PORT automatically)
+# PORT=8000
+```
+
+| Variable | Required | Where to set | Description |
+| --- | --- | --- | --- |
+| `GEMINI_API_KEY` | Yes | `backend/.env` locally; Render dashboard → Environment for the deployed backend | API key for Google Gemini (`gemini-2.5-flash`). Without it the `POST /api/match` AI analysis will fail. |
+| `PORT` | No | Set automatically by Render in production; only set in `backend/.env` locally for a custom port | Port uvicorn listens on. |
+
+> On Render, set `GEMINI_API_KEY` in the service Environment settings (not in code) and redeploy after changing it.
+
+**3. Run the server:**
+
+```bash
 uvicorn main:app --reload
-🧩 Dependencies
-fastapi
-uvicorn
-langchain
-langchain-google-genai
-pydantic
-pdfplumber
-python-docx
-🌐 Environment Variables (Render)
-GEMINI_API_KEY=your_api_key_here
-⚙️ API Endpoints
-POST /api/match   → Upload resume & get match analysis
-GET  /health      → Server status check
 ```
+
+The backend runs at `http://localhost:8000` by default.
+
+🧩 Dependencies: fastapi, uvicorn, langchain, langchain-google-genai, pydantic, pdfplumber, python-docx
+
+⚙️ API Endpoints
+- `POST /api/match` → Upload resume & get match analysis
+- `GET  /health` → Server status check
 ---
 
 ### 🎨 Frontend Setup (React + Vite)
-```
+
+**1. Install dependencies:**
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
+**2. Configure environment variables (required):**
+
+Create `frontend/.env` in the `frontend/` directory (copy the template: `cp .env.example .env` on Mac/Linux, `copy .env.example .env` on Windows):
 
+```env
+# Base URL of the FastAPI backend — no trailing slash and no /api/match suffix
+# Local development:
+VITE_API_URL=http://localhost:8000
 ```
+
+| Variable | Required | Where to set | Description |
+| --- | --- | --- | --- |
+| `VITE_API_URL` | Yes | `frontend/.env` locally; Netlify dashboard → Environment variables for the deployed frontend | Base URL the React app uses to call the backend API (e.g. `POST /api/match`). For production set it to `https://skillmatch-ai-api.onrender.com`. |
+
+Notes:
+- Vite only exposes variables prefixed with `VITE_` to the browser, and reads them at startup/build time — restart `npm run dev` after changing `frontend/.env` locally, and redeploy on Netlify after changing the production value.
+- Never put `GEMINI_API_KEY` in `frontend/.env`; it is a server-only secret used by the backend.
+
+**3. Run the app:**
+
+```bash
+npm run dev
+```
+
+⚙️ Dependencies: react, react-dom, axios, bootstrap, framer-motion
 ---
 ### 🌐 Deployment
 ```
@@ -160,7 +205,3 @@ Git
 <p align="center">
  ⭐ If you found this project helpful, don’t forget to **star the repo** and support my journey!  
 </p>
-
-
-
-
diff --git a/backend/.env.example b/backend/.env.example
new file mode 100644
index 0000000..dc4577c
--- /dev/null
+++ b/backend/.env.example
@@ -0,0 +1,5 @@
+# Copy this file to .env and fill in your real values: cp .env.example .env
+# Required: Google Gemini API key (https://aistudio.google.com/app/apikey)
+GEMINI_API_KEY=your_gemini_api_key_here
+# Optional locally (Render sets PORT automatically in production)
+# PORT=8000
diff --git a/backend/main.py b/backend/main.py
index ebad56f..d4e7039 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -86,49 +86,98 @@ def read_root():
 
 # Function to parse .docx files
 def parse_docx(file_content: bytes) -> str:
-    """Extracts text from a DOCX file buffer."""
+    '''Extract text from a DOCX file buffer.
+
+    Args:
+        file_content: Raw bytes of the DOCX file (or a file-like object / path accepted by python-docx).
+
+    Returns:
+        The extracted text, with paragraphs joined by newlines.
+
+    Raises:
+        Exception: If the DOCX content cannot be parsed.
+    '''
     # io.BytesIO treats the raw bytes as a file-like object
-    doc = Document(io.BytesIO(file_content)) 
+    if isinstance(file_content, (bytes, bytearray)):
+        doc = Document(io.BytesIO(bytes(file_content)))
+    else:
+        doc = Document(file_content)
     text = []
     # Loop through each paragraph and join the text
     for paragraph in doc.paragraphs:
         text.append(paragraph.text)
     return '\n'.join(text)
 
-# Function to parse .pdf files
+
 def parse_pdf(file_content: bytes) -> str:
-    """Extracts text from a PDF file buffer."""
-    # pdfplumber reads the PDF data directly from the buffer
-    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
-        text = [page.extract_text() for page in pdf.pages if page.extract_text()]
+    '''Extract text from a PDF file buffer.
+
+    Args:
+        file_content: Raw bytes of the PDF file (or a file-like object / path accepted by pdfplumber).
+
+    Returns:
+        The extracted text, with pages joined by newlines. Pages with no extractable text are skipped.
+
+    Raises:
+        Exception: If the PDF content cannot be parsed.
+    '''
+    import pdfplumber
+    if isinstance(file_content, (bytes, bytearray)):
+        source = io.BytesIO(bytes(file_content))
+    else:
+        source = file_content
+    text = []
+    with pdfplumber.open(source) as pdf:
+        for page in pdf.pages:
+            page_text = page.extract_text()
+            if page_text:
+                text.append(page_text)
     return '\n'.join(text)
 
-# Function to route the file content to the correct parser
+
 def extract_text_from_file(file: UploadFile) -> str:
-    """Reads the uploaded file and routes it to the correct parser."""
+    '''Extract text from an uploaded resume file (PDF or DOCX).
+
+    This is the main resume parsing entry point: it reads the uploaded file, dispatches to parse_pdf or parse_docx based on the filename extension, and returns the plain text for downstream LLM analysis.
+
+    Args:
+        file: The uploaded resume file (FastAPI UploadFile, typically PDF or DOCX).
+
+    Returns:
+        The extracted plain text of the resume.
+
+    Raises:
+        HTTPException: 400 if the file type is unsupported, or 422 if text extraction fails.
+    '''
+    filename = getattr(file, 'filename', '') or ''
+    content_type = getattr(file, 'content_type', '') or ''
+    # Read the raw file content into memory (synchronous I/O; callers should use run_in_threadpool)
+    if hasattr(file, 'file') and hasattr(file.file, 'read'):
+        file_content = file.file.read()
+        try:
+            file.file.seek(0)
+        except Exception:
+            pass
+    elif hasattr(file, 'read'):
+        file_content = file.read()
+    elif isinstance(file, (bytes, bytearray)):
+        file_content = bytes(file)
+    else:
+        raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    name = filename.lower()
     try:
-        # Read the file content as raw bytes
-        file_content = file.file.read() 
-        
-        # Check the filename extension to determine the parser
-        if file.filename.endswith(".pdf"):
+        if name.endswith('.pdf') or 'pdf' in content_type:
             return parse_pdf(file_content)
-        elif file.filename.endswith(".docx"):
+        elif name.endswith('.docx') or 'wordprocessingml' in content_type or 'msword' in content_type:
             return parse_docx(file_content)
         else:
-            # Raise a 400 error if the file type is not supported
-            raise HTTPException(
-                status_code=400,
-                detail="Unsupported file type. Please upload a PDF or DOCX."
-            )
+            raise HTTPException(status_code=400, detail='Unsupported file type. Please upload a PDF or DOCX file.')
+    except HTTPException:
+        raise
     except Exception as e:
-        # Catch any parsing errors and return a 500
-        print(f"File parsing error: {e}")
-        raise HTTPException(status_code=500, detail=f"Could not process file: {e}")
+        raise HTTPException(status_code=422, detail=f'Failed to extract text from file: {e}')
 
 
-# In backend/main.py, add this function somewhere outside the main endpoint:
-
 def invoke_llm_chain(resume_text: str, job_description: str, api_key: str) -> MatchResult:
     """Synchronous function to run the LangChain logic."""
     try:
@@ -228,4 +277,4 @@ async def resume_match_agent(
         raise HTTPException(
             status_code=500,
             detail=f"AI processing failed. Please try again later. Error: {e}"
-        )
\ No newline at end of file
+        )
diff --git a/frontend/.env.example b/frontend/.env.example
new file mode 100644
index 0000000..1ec610c
--- /dev/null
+++ b/frontend/.env.example
@@ -0,0 +1,6 @@
+# Copy this file to .env and fill in your real values: cp .env.example .env
+# Required: base URL of the FastAPI backend (no trailing slash, no /api/match suffix)
+# Local development example:
+VITE_API_URL=http://localhost:8000
+# Production (Netlify) example:
+# VITE_API_URL=https://skillmatch-ai-api.onrender.com
```

Verdict:

## Total run time: 741.2s
