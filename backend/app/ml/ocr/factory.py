"""Factory for resolving and caching the configured OCREngine instance."""

from functools import lru_cache

from app.core.exceptions import BadRequestError
from app.ml.ocr.base import OCREngine
from app.ml.ocr.paddle_engine import PaddleOCREngine
from app.ml.ocr.rapid_engine import RapidOCREngine


@lru_cache(maxsize=4)
def get_ocr_engine(engine_name: str = "rapidocr") -> OCREngine:
    """Return a cached OCR engine instance by configured name."""
    normalized = engine_name.strip().lower()
    if normalized in {"rapidocr", "rapidocr_ppocrv4"}:
        return RapidOCREngine()
    if normalized == "paddleocr":
        return PaddleOCREngine()
    raise BadRequestError(f"Unsupported OCR_ENGINE '{engine_name}'. Supported: rapidocr, paddleocr")
