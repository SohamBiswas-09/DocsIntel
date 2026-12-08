"""Abstract OCR engine interface allowing interchangeable OCR backends."""

from abc import ABC, abstractmethod

import numpy as np

from app.ml.ocr.types import OCRPageResult


class OCREngine(ABC):
    """Contract for any OCR engine backend (RapidOCR/PP-OCRv4, PaddleOCR, Tesseract, etc.)."""

    engine_name: str
    engine_version: str

    @abstractmethod
    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        """Run OCR on an RGB uint8 NumPy image and return structured tokens + raw text."""
