"""RapidOCR adapter running PaddleOCR PP-OCRv4 models on ONNX Runtime (CPU)."""

import time
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from typing import Any

import numpy as np

from app.core.exceptions import ServiceUnavailableError
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken, polygon_to_bbox


def _sort_tokens_reading_order(
    tokens: list[OCRToken], line_tolerance: float = 12.0
) -> list[OCRToken]:
    """Sort OCR tokens top-to-bottom, left-to-right within approximate text lines."""
    return sorted(
        tokens,
        key=lambda t: (round(t.bbox[1] / line_tolerance), t.bbox[0]),
    )


class RapidOCREngine(OCREngine):
    """OCR engine powered by PaddleOCR PP-OCRv4 ONNX models via rapidocr-onnxruntime."""

    engine_name = "rapidocr_ppocrv4"

    def __init__(self) -> None:
        try:
            self.engine_version = pkg_version("rapidocr-onnxruntime")
        except PackageNotFoundError:
            self.engine_version = "unknown"
        self._engine: Any = None

    def _get_engine(self) -> Any:
        if self._engine is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError as exc:
                raise ServiceUnavailableError(
                    "rapidocr-onnxruntime is not installed in this environment"
                ) from exc
            self._engine = RapidOCR()
        return self._engine

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        start = time.perf_counter()
        height, width = image.shape[:2]
        engine = self._get_engine()

        # RapidOCR accepts RGB/BGR NumPy arrays and returns (results, elapse)
        raw_results, _ = engine(image)
        tokens: list[OCRToken] = []

        if raw_results:
            for entry in raw_results:
                polygon, text, score = entry[0], str(entry[1]).strip(), float(entry[2])
                if not text:
                    continue
                tokens.append(
                    OCRToken(
                        text=text,
                        bbox=polygon_to_bbox(polygon),
                        confidence=round(score, 4),
                    )
                )

        ordered_tokens = _sort_tokens_reading_order(tokens)
        raw_text = "\n".join(tok.text for tok in ordered_tokens)
        avg_conf = (
            round(sum(tok.confidence for tok in ordered_tokens) / len(ordered_tokens), 4)
            if ordered_tokens
            else 0.0
        )
        duration_ms = int(round((time.perf_counter() - start) * 1000))

        return OCRPageResult(
            page_number=page_number,
            width=width,
            height=height,
            raw_text=raw_text,
            tokens=ordered_tokens,
            avg_confidence=avg_conf,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=duration_ms,
        )
