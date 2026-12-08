"""Shared pytest fixtures for isolated DB, JWT auth, and FastAPI testing."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.api.dependencies.db import get_db
from app.config.settings import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from app.models.user import User


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Return isolated testing configuration using in-memory SQLite and temp storage."""
    rate_limiter.reset()
    return Settings(
        app_env="testing",
        database_url="sqlite:///:memory:",
        cors_origins="http://localhost:5173",
        log_level="WARNING",
        storage_dir=str(tmp_path / "storage"),
        max_upload_mb=2,
        max_pdf_pages=5,
        rate_limit_enabled=False,
    )


@pytest.fixture
def db_engine(test_settings: Settings) -> Generator[Engine, None, None]:
    """Create a fresh in-memory database schema per test."""
    engine = create_db_engine(test_settings)
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session."""
    session_factory = create_session_factory(db_engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_user(db_session: Session) -> User:
    """Create a default authenticated test user."""
    user = User(
        email="tester@example.com",
        hashed_password=hash_password("TestPass123!"),
        full_name="Test User",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def app(test_settings: Settings, db_session: Session) -> FastAPI:
    """Create a FastAPI app wired to the isolated test DB and settings."""
    application = create_app(test_settings)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    application.dependency_overrides[get_db] = _override_get_db
    application.dependency_overrides[get_settings] = lambda: test_settings
    return application


@pytest.fixture
def unauthenticated_client(app: FastAPI) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient without any Authorization header."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(
    app: FastAPI,
    test_user: User,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient authenticated with a real signed Bearer JWT."""
    token = create_access_token(subject=str(test_user.id), settings=test_settings)
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as test_client:
        yield test_client
