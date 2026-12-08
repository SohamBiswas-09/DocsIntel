"""Pydantic schemas for Document and DocumentPage resources."""

import uuid
from datetime import datetime

from app.schemas.common import ORMBaseSchema


class DocumentPageResponse(ORMBaseSchema):
    id: uuid.UUID
    page_number: int
    width: int
    height: int
    preprocessing_strategy: str


class DocumentResponse(ORMBaseSchema):
    id: uuid.UUID
    user_id: uuid.UUID | None = None
    original_filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    sha256_hash: str
    status: str
    predicted_doc_type: str | None = None
    classification_confidence: float | None = None
    processing_time_ms: int | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentResponse):
    pages: list[DocumentPageResponse] = []


class DocumentUploadResponse(ORMBaseSchema):
    document: DocumentResponse
    job_id: uuid.UUID
    status: str
