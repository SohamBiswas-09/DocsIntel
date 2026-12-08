"""Types and constants for ML document classification."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DocumentClass(StrEnum):
    """Supported v1 document classes plus fallback 'other'."""

    INVOICE = "invoice"
    RECEIPT = "receipt"
    RESUME = "resume"
    CERTIFICATE = "certificate"
    OTHER = "other"


DOCUMENT_CLASSES: list[str] = [cls.value for cls in DocumentClass]


@dataclass(frozen=True)
class ClassificationOutput:
    """Structured prediction returned by any BaseClassifier implementation."""

    predicted_class: str
    confidence: float
    class_probabilities: dict[str, float]
    model_name: str
    model_version: str
    explanation: dict[str, Any] = field(default_factory=dict)
    processing_time_ms: int = 0
