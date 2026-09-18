import os
import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    PROJECT_NAME: str = "Multi-Document Intelligence Assistant"
    API_V1_STR: str = "/api/v1"

    # GenAI keys — loaded from .env
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    # Signs session tokens — auto-generated and persisted to .env on first run
    # if not already set, so restarting the server doesn't log everyone out.
    SECRET_KEY: str = ""

    # DB & Storage
    DATABASE_URL: str = "sqlite:///./database.db"
    CHROMA_DB_PATH: str = "./chroma_db"

    # Pipeline Settings
    PII_REDACTION_ENABLED: bool = True
    SEMANTIC_DUP_THRESHOLD: float = 0.92

    # Retrieval Settings
    RERANK_ENABLED: bool = True
    BM25_K1: float = 1.5
    BM25_B: float = 0.75

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

if not settings.SECRET_KEY:
    # First run with no SECRET_KEY set — generate one and persist it to .env so
    # existing session tokens keep working across restarts instead of forcing
    # every user to log in again each time the server is restarted.
    settings.SECRET_KEY = secrets.token_hex(32)
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
    try:
        with open(env_path, "a", encoding="utf-8") as f:
            f.write(f"\nSECRET_KEY={settings.SECRET_KEY}\n")
        print(f"[Config] Generated a new SECRET_KEY and saved it to {env_path}")
    except Exception as e:
        print(f"[Config] Generated a SECRET_KEY for this run but could not persist it to .env: {e}")
