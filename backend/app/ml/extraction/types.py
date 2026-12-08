"""Data structures for document-specific information extraction."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PageOCRData:
    """Per-page OCR text and token bounding boxes passed to extractors."""

    page_number: int
    raw_text: str
    tokens: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ExtractionInput:
    """Unified input passed into every BaseExtractor implementation."""

    document_type: str
    full_text: str
    pages: list[PageOCRData] = field(default_factory=list)


@dataclass(frozen=True)
class ExtractedFieldItem:
    """Single extracted field with heuristic confidence and source provenance.

    Note: ``confidence`` is a heuristic composite score in [0.0, 1.0],
    explicitly distinct from deterministic validation status.
    """

    field_name: str
    value: Any
    normalized_value: str | None = None
    confidence: float = 0.0
    source_text: str | None = None
    source_bbox: list[float] | None = None
    source_page: int | None = None


@dataclass(frozen=True)
class ExtractionOutput:
    """Structured output produced by a document-specific extractor."""

    document_type: str
    extractor_version: str
    fields: list[ExtractedFieldItem] = field(default_factory=list)
