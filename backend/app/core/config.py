from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    PROJECT_NAME: str = "Multi-Document Intelligence Assistant"
    API_V1_STR: str = "/api/v1"

    # GenAI keys — loaded from .env
    GEMINI_API_KEY: str = ""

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
