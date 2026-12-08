"""Authentication domain service for user registration and login."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import hash_password, verify_password
from app.models.user import User

logger = logging.getLogger(__name__)


def register_user(
    *,
    db: Session,
    email: str,
    password: str,
    full_name: str | None = None,
) -> User:
    """Create a new active user with a bcrypt-hashed password."""
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError("An account with this email already exists")

    user = User(
        email=normalized_email,
        hashed_password=hash_password(password),
        full_name=full_name.strip() if full_name else None,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("User registered", extra={"user_id": str(user.id)})
    return user


def authenticate_user(*, db: Session, email: str, password: str) -> User:
    """Validate credentials and return the active User or raise AuthenticationError."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.hashed_password):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("User account is inactive")
    return user
