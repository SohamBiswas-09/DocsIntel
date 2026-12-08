"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve project root (.env lives at repo root)
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed application settings separated by environment."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment
    app_env: Literal["development", "testing", "production"] = "development"
    app_name: str = "DocIntel"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    # Database
    database_url: str = "sqlite:///./docintel_dev.db"
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # Security / Auth
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    rate_limit_enabled: bool = True

    # Upload & Storage
    storage_backend: Literal["local"] = "local"
    storage_dir: str = "./storage"
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    max_pdf_pages: int = Field(default=10, ge=1, le=100)

    # ML / OCR Pipeline
    ocr_engine: str = "rapidocr"
    preprocessing_strategy: str = "raw"
    classifier_backend: str = "tfidf"
    classifier_artifact_dir: str = "./artifacts/classifier"
    classifier_confidence_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_high_threshold: float = Field(default=0.90, ge=0.0, le=1.0)
    confidence_review_threshold: float = Field(default=0.70, ge=0.0, le=1.0)

    # Worker
    enable_embedded_worker: bool = False
    worker_poll_interval_seconds: float = Field(default=2.0, gt=0.0)
    worker_max_attempts: int = Field(default=3, ge=1, le=10)

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize postgres:// or postgresql:// URLs (e.g. Render) for psycopg v3."""
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return normalized

    @model_validator(mode="after")
    def validate_cross_field_rules(self) -> "Settings":
        if self.confidence_review_threshold >= self.confidence_high_threshold:
            raise ValueError(
                "CONFIDENCE_REVIEW_THRESHOLD must be strictly less than CONFIDENCE_HIGH_THRESHOLD"
            )
        if self.app_env == "production":
            if "replace_with" in self.jwt_secret_key or "dev-only" in self.jwt_secret_key:
                raise ValueError("JWT_SECRET_KEY must be set to a strong secret in production")
            if len(self.jwt_secret_key) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production")
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS_ORIGINS is not permitted in production")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
