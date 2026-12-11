"""Central configuration: reads all settings from .env so no other module touches environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from .env with type validation."""

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "codesage-ai"
    github_token: str = ""

    # LLM: any OpenAI-compatible provider (groq, openai, deepseek, ollama, ...).
    llm_provider: str = "mock"  # mock | openai-compatible | anthropic
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_api_key: str = ""
    llm_max_context_chars: int = 24000  # cap on retrieved code sent per request

    embedding_model: str = "all-MiniLM-L6-v2"
    repos_dir: Path = BASE_DIR / "repos"
    chroma_db_dir: Path = BASE_DIR / "chroma_db"


settings = Settings()
