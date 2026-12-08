"""Registry routing each classified document type to its dedicated extractor."""

from app.ml.extraction.base import BaseExtractor
from app.ml.extraction.certificate_extractor import CertificateExtractor
from app.ml.extraction.invoice_extractor import InvoiceExtractor
from app.ml.extraction.receipt_extractor import ReceiptExtractor
from app.ml.extraction.resume_extractor import ResumeExtractor
from app.ml.extraction.types import ExtractionInput, ExtractionOutput


class GenericFallbackExtractor(BaseExtractor):
    """Safe no-op fallback extractor for 'other' or unsupported document types."""

    document_type = "other"
    extractor_version = "v1.0"

    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        return ExtractionOutput(
            document_type=doc.document_type,
            extractor_version=self.extractor_version,
            fields=[],
        )


class ExtractorRegistry:
    """Open/closed registry mapping document class names to BaseExtractor instances."""

    def __init__(self) -> None:
        self._extractors: dict[str, BaseExtractor] = {}
        self._fallback: BaseExtractor = GenericFallbackExtractor()

    def register(self, extractor: BaseExtractor) -> None:
        self._extractors[extractor.document_type.lower()] = extractor

    def get(self, document_type: str) -> BaseExtractor:
        return self._extractors.get(document_type.strip().lower(), self._fallback)

    @property
    def supported_types(self) -> list[str]:
        return sorted(self._extractors.keys())


def build_default_registry() -> ExtractorRegistry:
    registry = ExtractorRegistry()
    registry.register(InvoiceExtractor())
    registry.register(ReceiptExtractor())
    registry.register(ResumeExtractor())
    registry.register(CertificateExtractor())
    return registry


default_registry = build_default_registry()


def get_extractor(document_type: str) -> BaseExtractor:
    """Resolve the registered extractor for a predicted document class."""
    return default_registry.get(document_type)
