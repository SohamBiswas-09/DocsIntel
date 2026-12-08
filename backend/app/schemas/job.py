"""Pydantic schemas for ProcessingJob resources."""

import uuid
from datetime import datetime

from app.schemas.common import ORMBaseSchema


class JobResponse(ORMBaseSchema):
    id: uuid.UUID
    document_id: uuid.UUID
    status: str
    current_stage: str | None = None
    attempts: int
    max_attempts: int
    worker_id: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
