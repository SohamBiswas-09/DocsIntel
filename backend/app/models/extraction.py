"""ExtractedField ORM model."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.document import Document


class ConfidenceTier(StrEnum):
    """Configurable confidence tier for UI review highlighting."""

    HIGH = "high"
    REVIEW = "review"
    MANUAL = "manual"


class ExtractedField(UUIDPrimaryKeyMixin, Base):
    """Structured field extracted from a document with confidence and validation status."""

    __tablename__ = "extracted_fields"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    field_value: Mapped[Any] = mapped_column(JSONBType, nullable=True)
    normalized_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Heuristic confidence (explicitly separate from deterministic validation)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_tier: Mapped[str] = mapped_column(String(32), nullable=False)

    # Deterministic validation status
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    validation_errors: Mapped[list[str]] = mapped_column(JSONBType, default=list, nullable=False)

    # Source provenance for explainability
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_bbox: Mapped[list[float] | None] = mapped_column(JSONBType, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extractor_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    document: Mapped["Document"] = relationship(back_populates="extracted_fields")
