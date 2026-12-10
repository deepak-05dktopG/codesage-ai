"""FastAPI entry point: routes only, all business logic lives in other modules."""

from fastapi import FastAPI

from app.config import settings

app = FastAPI(title=settings.app_name)


@app.get("/health")
def health() -> dict[str, str]:
    """Return service status so callers (and Swagger) can verify the app is up."""
    return {"status": "ok"}
