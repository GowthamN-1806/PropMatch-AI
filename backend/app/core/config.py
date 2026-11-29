"""Application settings powered by Pydantic v2 and pydantic-settings."""

from functools import lru_cache
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DATA_DIR = (
    REPO_ROOT / "data"
    if (REPO_ROOT / "data" / "indexes" / "property.faiss").exists()
    else BACKEND_DIR / "data"
)


class Settings(BaseSettings):
    """Centralized, environment-driven configuration for PropMatch AI."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "PropMatch AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    API_PREFIX: str = "/api"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://propmatch-ai-frontend.vercel.app",
        ]
    )
    ENABLE_STARTUP_WARMUP: bool = True

    DATABASE_URL: str = "sqlite:///./propmatch.db"

    # Gemini configuration (repr=False prevents accidental log exposure of keys).
    GEMINI_API_KEY: str | None = Field(default=None, repr=False)
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0.0, le=120.0)
    GEMINI_MAX_RETRIES: int = Field(default=1, ge=0, le=3)
    GEMINI_TEMPERATURE: float = Field(default=0.1, ge=0.0, le=0.2)

    # Semantic embeddings & FAISS retrieval configuration.
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_BATCH_SIZE: int = 64
    MIN_SQL_SURVIVORS: int = Field(default=3, ge=1, le=50)

    # M8 Hybrid Ranking default weights & threshold (configurable).
    RANKING_WEIGHT_SEMANTIC: float = Field(default=0.30, ge=0.0, le=1.0)
    RANKING_WEIGHT_BUDGET: float = Field(default=0.25, ge=0.0, le=1.0)
    RANKING_WEIGHT_METRO: float = Field(default=0.15, ge=0.0, le=1.0)
    RANKING_WEIGHT_YIELD: float = Field(default=0.10, ge=0.0, le=1.0)
    RANKING_WEIGHT_LIFESTYLE: float = Field(default=0.12, ge=0.0, le=1.0)
    RANKING_WEIGHT_PERSONALIZATION: float = Field(default=0.08, ge=0.0, le=0.10)
    RANKING_HIGH_PRIORITY_BOOST: float = Field(default=1.35, ge=1.0, le=2.5)
    MIN_RECOMMENDATION_SCORE: float | None = Field(default=None, ge=0.0, le=1.0)

    # Rental-specific Hybrid Ranking default weights (configurable).
    RENT_WEIGHT_SEMANTIC: float = Field(default=0.24, ge=0.0, le=1.0)
    RENT_WEIGHT_BUDGET: float = Field(default=0.22, ge=0.0, le=1.0)
    RENT_WEIGHT_SPEC_MATCH: float = Field(default=0.16, ge=0.0, le=1.0)
    RENT_WEIGHT_LEASE: float = Field(default=0.12, ge=0.0, le=1.0)
    RENT_WEIGHT_FURNISHING: float = Field(default=0.08, ge=0.0, le=1.0)
    RENT_WEIGHT_PAYMENT: float = Field(default=0.06, ge=0.0, le=1.0)
    RENT_WEIGHT_METRO: float = Field(default=0.08, ge=0.0, le=1.0)
    RENT_WEIGHT_LIFESTYLE: float = Field(default=0.08, ge=0.0, le=1.0)

    INDEX_DIR: Path = DATA_DIR / "indexes"
    KNOWLEDGE_DIR: Path = DATA_DIR / "knowledge"
    PROCESSED_DIR: Path = DATA_DIR / "processed"
    HF_TOKEN: str | None = Field(default=None, repr=False)

    # Phase 5 RAG Configuration (M16-M23)
    RAG_TOP_K: int = Field(default=6, ge=1, le=30)
    RAG_SIMILARITY_THRESHOLD: float = Field(default=0.22, ge=0.0, le=1.0)
    RAG_CONTEXT_TOKEN_BUDGET: int = Field(default=3000, ge=500, le=12000)
    RAG_PROMPT_VERSION: str = "rag-v1.0"
    RAG_TEMPERATURE: float = Field(default=0.1, ge=0.0, le=0.2)
    ENABLE_RAG_INSPECTOR: bool = True

    # Customer Authentication & Resend Email Settings
    AUTH_SECRET_KEY: str = "dev-only-change-me-in-production-propmatch-secret"
    AUTH_TOKEN_TTL_SECONDS: int = Field(default=900, ge=60, le=3600)
    SESSION_TTL_SECONDS: int = Field(default=604800, ge=3600, le=2592000)
    APP_BASE_URL: str = "http://localhost:5173"

    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "PropMatch AI <onboarding@resend.dev>"

    EMAIL_RATE_LIMIT_PER_HOUR: int = Field(default=20, ge=1, le=200)
    MAGIC_LINK_RATE_LIMIT_PER_10MIN: int = Field(default=5, ge=1, le=50)

    @property
    def property_embeddings_path(self) -> Path:
        return self.INDEX_DIR / "property_embeddings.npy"

    @property
    def property_id_map_path(self) -> Path:
        return self.INDEX_DIR / "property_id_map.json"

    @property
    def property_faiss_path(self) -> Path:
        return self.INDEX_DIR / "property.faiss"

    @property
    def chunk_faiss_path(self) -> Path:
        return self.INDEX_DIR / "chunk.faiss"

    @property
    def chunk_ids_path(self) -> Path:
        return self.INDEX_DIR / "chunk_ids.json"

    @property
    def chunk_manifest_path(self) -> Path:
        return self.INDEX_DIR / "chunk_index_manifest.json"

    @property
    def has_gemini_api_key(self) -> bool:
        return bool(self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())

    @property
    def has_resend_api_key(self) -> bool:
        return bool(self.RESEND_API_KEY and self.RESEND_API_KEY.strip())

    @property
    def has_supabase_auth(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_URL.strip() and self.SUPABASE_ANON_KEY and self.SUPABASE_ANON_KEY.strip())

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        """Support either a JSON list or a comma-separated string of origins."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
