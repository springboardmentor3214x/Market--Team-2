import os
import secrets
from typing import List
from dotenv import load_dotenv

# Safely target project .env only
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
env_path = os.path.join(project_root, ".env")
if os.path.exists(env_path):
    try:
        load_dotenv(dotenv_path=env_path)
    except Exception:
        pass


def _load_secret_key() -> str:
    env_secret = os.getenv("SECRET_KEY", "").strip()
    if env_secret:
        return env_secret
    if os.getenv("ENVIRONMENT", "development").lower() == "production":
        raise RuntimeError("SECRET_KEY environment variable must be set in production.")
    # Ephemeral per-process fallback for local development/testing only (never hardcoded)
    return secrets.token_urlsafe(32)


def _load_cors_origins() -> List[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip() and origin.strip() != "*"]
    return [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def normalize_database_url(raw_url: str) -> str:
    """Normalize cloud provider postgres:// URLs for SQLAlchemy 2.0 compatibility."""
    cleaned = (raw_url or "").strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg2://" + cleaned[len("postgres://") :]
    return cleaned


class Settings:
    PROJECT_NAME: str = "Market Research AI"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    # JWT Settings
    SECRET_KEY: str = _load_secret_key()
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

    # Database Settings
    DATABASE_URL: str = normalize_database_url(
        os.getenv(
            "DATABASE_URL",
            "sqlite:///./stock_research_db.sqlite",
        )
    )

    # Market Data API Keys (loaded from environment; never hardcoded)
    ALPHA_VANTAGE_API_KEY: str = os.getenv("ALPHA_VANTAGE_API_KEY", "")

    # Optional LLM Narrative Synthesis Settings (Module 8; disabled when key is unset)
    REPORT_LLM_PROVIDER: str = os.getenv("REPORT_LLM_PROVIDER", "").strip().lower()
    REPORT_LLM_MODEL: str = os.getenv("REPORT_LLM_MODEL", "").strip()
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()

    # Authorized Frontend CORS Origins (no wildcard "*")
    CORS_ORIGINS: List[str] = _load_cors_origins()
    CORS_ORIGIN_REGEX: str = os.getenv("CORS_ORIGIN_REGEX", "").strip()


settings = Settings()
