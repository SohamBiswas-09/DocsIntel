"""Abstract BaseExtractor interface for document-specific extraction pipelines."""

from abc import ABC, abstractmethod

from app.ml.extraction.types import ExtractionInput, ExtractionOutput


class BaseExtractor(ABC):
    """Contract implemented by every document-type extractor."""

    document_type: str
    extractor_version: str = "v1.0"

    @abstractmethod
    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        """Extract structured fields from OCR text and layout tokens."""
