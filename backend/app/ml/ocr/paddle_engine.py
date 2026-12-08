"""Official PaddleOCR adapter implementing the OCREngine interface."""

import time
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from typing import Any

import numpy as np

from app.core.exceptions import ServiceUnavailableError
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken, polygon_to_bbox


class PaddleOCREngine(OCREngine):
    """OCR engine adapter wrapping the official paddleocr package."""

    engine_name = "paddleocr"

    def __init__(self, lang: str = "en") -> None:
        self.lang = lang
        try:
            self.engine_version = pkg_version("paddleocr")
        except PackageNotFoundError:
            self.engine_version = "not-installed"
        self._engine: Any = None

    def _get_engine(self) -> Any:
        if self._engine is None:
            try:
                from paddleocr import PaddleOCR
            except ImportError as exc:
                raise ServiceUnavailableError(
                    "paddleocr package is not installed; install paddleocr "
                    "or set OCR_ENGINE=rapidocr"
                ) from exc
            self._engine = PaddleOCR(use_angle_cls=True, lang=self.lang, show_log=False)
        return self._engine

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        start = time.perf_counter()
        height, width = image.shape[:2]
        engine = self._get_engine()

        result = engine.ocr(image, cls=True)
        tokens: list[OCRToken] = []

        lines = result[0] if result and isinstance(result, list) and result[0] else []
        for line in lines:
            polygon = line[0]
            text = str(line[1][0]).strip()
            score = float(line[1][1])
            if not text:
                continue
            tokens.append(
                OCRToken(
                    text=text,
                    bbox=polygon_to_bbox(polygon),
                    confidence=round(score, 4),
                )
            )

        raw_text = "\n".join(tok.text for tok in tokens)
        avg_conf = round(sum(tok.confidence for tok in tokens) / len(tokens), 4) if tokens else 0.0
        duration_ms = int(round((time.perf_counter() - start) * 1000))

        return OCRPageResult(
            page_number=page_number,
            width=width,
            height=height,
            raw_text=raw_text,
            tokens=tokens,
            avg_confidence=avg_conf,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=duration_ms,
        )
