"""Unit tests for Pydantic application settings and validation guards."""

import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def test_settings_defaults_and_derived_properties() -> None:
    cfg = Settings(app_env="testing", database_url="sqlite:///:memory:")
    assert cfg.app_env == "testing"
    assert cfg.cors_origins_list == ["http://localhost:5173"]
    assert cfg.max_upload_bytes == 10 * 1024 * 1024


def test_cors_origins_parsing_multiple() -> None:
    cfg = Settings(
        app_env="development",
        cors_origins="http://localhost:5173, https://app.example.com ",
    )
    assert cfg.cors_origins_list == ["http://localhost:5173", "https://app.example.com"]


def test_invalid_confidence_thresholds_rejected() -> None:
    with pytest.raises(ValidationError, match="CONFIDENCE_REVIEW_THRESHOLD"):
        Settings(
            app_env="testing",
            confidence_high_threshold=0.70,
            confidence_review_threshold=0.80,
        )


def test_production_rejects_weak_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="replace_with_a_strong_random_secret_key",
            cors_origins="https://docintel.example.com",
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard CORS_ORIGINS"):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            cors_origins="*",
        )


def test_production_accepts_valid_hardened_settings() -> None:
    cfg = Settings(
        app_env="production",
        jwt_secret_key="s" * 48,
        cors_origins="https://docintel.example.com",
    )
    assert cfg.app_env == "production"


def test_render_postgres_urls_normalized_for_psycopg() -> None:
    cfg1 = Settings(app_env="testing", database_url="postgres://user:pw@host:5432/db")
    assert cfg1.database_url == "postgresql+psycopg://user:pw@host:5432/db"

    cfg2 = Settings(app_env="testing", database_url="postgresql://user:pw@host:5432/db")
    assert cfg2.database_url == "postgresql+psycopg://user:pw@host:5432/db"
