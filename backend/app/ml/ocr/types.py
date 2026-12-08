"""Structured OCR data types preserving text, bounding boxes, and confidence."""

from dataclasses import dataclass, field
from typing import Any


def polygon_to_bbox(polygon: Any) -> list[float]:
    """Convert a 4-point polygon [[x1,y1], ...] into [x_min, y_min, x_max, y_max]."""
    xs = [float(pt[0]) for pt in polygon]
    ys = [float(pt[1]) for pt in polygon]
    return [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)]


@dataclass(frozen=True)
class OCRToken:
    """Single OCR-detected text region with axis-aligned bounding box and confidence."""

    text: str
    bbox: list[float]  # [x_min, y_min, x_max, y_max]
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "bbox": self.bbox,
            "confidence": round(float(self.confidence), 4),
        }


@dataclass(frozen=True)
class OCRPageResult:
    """Structured OCR output for a single rendered document page."""

    page_number: int
    width: int
    height: int
    raw_text: str
    tokens: list[OCRToken] = field(default_factory=list)
    avg_confidence: float = 0.0
    engine_name: str = ""
    engine_version: str = ""
    processing_time_ms: int = 0


@dataclass(frozen=True)
class OCRDocumentResult:
    """Aggregated OCR output across all pages of a document."""

    pages: list[OCRPageResult]

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.raw_text for p in self.pages if p.raw_text)

    @property
    def avg_confidence(self) -> float:
        all_confs = [tok.confidence for page in self.pages for tok in page.tokens]
        if not all_confs:
            return 0.0
        return round(sum(all_confs) / len(all_confs), 4)

    @property
    def total_processing_time_ms(self) -> int:
        return sum(p.processing_time_ms for p in self.pages)
