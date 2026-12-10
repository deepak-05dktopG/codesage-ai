"""Central configuration: reads all settings from .env so no other module touches environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from .env with type validation."""

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "codesage-ai"
    github_token: str = ""
    llm_provider: str = "mock"
    llm_model: str = ""
    embedding_model: str = "all-MiniLM-L6-v2"
    repos_dir: Path = BASE_DIR / "repos"
    chroma_db_dir: Path = BASE_DIR / "chroma_db"


settings = Settings()
