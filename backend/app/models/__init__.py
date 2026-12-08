"""Export all ORM models so SQLAlchemy metadata and Alembic discover every table."""

from app.models.classification import ClassificationResult
from app.models.document import Document, DocumentPage, DocumentStatus
from app.models.extraction import ConfidenceTier, ExtractedField
from app.models.job import JobStatus, ProcessingJob
from app.models.ocr import OCRResult
from app.models.user import User

__all__ = [
    "ClassificationResult",
    "ConfidenceTier",
    "Document",
    "DocumentPage",
    "DocumentStatus",
    "ExtractedField",
    "JobStatus",
    "OCRResult",
    "ProcessingJob",
    "User",
]
