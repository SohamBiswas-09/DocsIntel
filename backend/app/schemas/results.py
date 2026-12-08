"""Pydantic schemas for OCR, Classification, and Extraction results."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORMBaseSchema


class OCRTokenSchema(BaseModel):
    text: str
    bbox: list[float]
    confidence: float


class OCRResultResponse(ORMBaseSchema):
    id: uuid.UUID
    document_id: uuid.UUID
    page_id: uuid.UUID | None = None
    page_number: int | None = None
    engine_name: str
    engine_version: str
    raw_text: str
    tokens_json: list[dict[str, Any]]
    avg_confidence: float | None = None
    processing_time_ms: int | None = None
    created_at: datetime


class DocumentOCRResponse(BaseModel):
    document_id: uuid.UUID
    page_count: int
    avg_confidence: float
    full_text: str
    pages: list[OCRResultResponse]


class ClassificationResultResponse(ORMBaseSchema):
    id: uuid.UUID
    document_id: uuid.UUID
    predicted_class: str
    confidence: float
    class_probabilities: dict[str, float]
    model_name: str
    model_version: str
    explanation_json: dict[str, Any] | None = None
    processing_time_ms: int | None = None
    created_at: datetime


class ExtractedFieldResponse(ORMBaseSchema):
    id: uuid.UUID
    document_id: uuid.UUID
    field_name: str
    field_value: Any = None
    normalized_value: str | None = None
    confidence: float
    confidence_tier: str
    is_valid: bool
    validation_errors: list[str]
    source_text: str | None = None
    source_bbox: list[float] | None = None
    source_page: int | None = None
    extractor_version: str
    created_at: datetime


class DocumentExtractionResponse(BaseModel):
    document_id: uuid.UUID
    document_type: str | None = None
    field_count: int
    valid_field_count: int
    missing_required_fields: list[str]
    fields: list[ExtractedFieldResponse]
