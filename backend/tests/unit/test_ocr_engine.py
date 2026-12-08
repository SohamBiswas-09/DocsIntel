"""Unit tests for OCR types, factory, and real RapidOCR inference."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core.exceptions import BadRequestError
from app.ml.ocr.factory import get_ocr_engine
from app.ml.ocr.types import OCRDocumentResult, OCRPageResult, OCRToken, polygon_to_bbox


def test_polygon_to_bbox_and_document_aggregation() -> None:
    bbox = polygon_to_bbox([[10, 20], [110, 22], [108, 52], [12, 50]])
    assert bbox == [10.0, 20.0, 110.0, 52.0]

    page1 = OCRPageResult(
        page_number=1,
        width=800,
        height=1000,
        raw_text="INVOICE",
        tokens=[OCRToken(text="INVOICE", bbox=bbox, confidence=0.98)],
        avg_confidence=0.98,
        processing_time_ms=100,
    )
    page2 = OCRPageResult(
        page_number=2,
        width=800,
        height=1000,
        raw_text="TOTAL 500",
        tokens=[OCRToken(text="TOTAL 500", bbox=bbox, confidence=0.92)],
        avg_confidence=0.92,
        processing_time_ms=150,
    )
    doc = OCRDocumentResult(pages=[page1, page2])
    assert doc.full_text == "INVOICE\n\nTOTAL 500"
    assert doc.avg_confidence == 0.95
    assert doc.total_processing_time_ms == 250


def test_ocr_factory_rejects_unknown_engine() -> None:
    with pytest.raises(BadRequestError, match="Unsupported OCR_ENGINE"):
        get_ocr_engine("unknown_engine")


def test_rapidocr_extracts_text_from_synthetic_image() -> None:
    img = Image.new("RGB", (640, 220), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size=34)
    except OSError:
        font = ImageFont.load_default()
    draw.text((40, 50), "INVOICE INV-1042", fill=(0, 0, 0), font=font)
    draw.text((40, 120), "TOTAL 54250", fill=(0, 0, 0), font=font)

    engine = get_ocr_engine("rapidocr")
    result = engine.extract_page(np.array(img, dtype=np.uint8), page_number=1)

    assert result.page_number == 1
    assert len(result.tokens) >= 1
    combined = result.raw_text.upper()
    assert "INVOICE" in combined
    assert "1042" in combined
    assert result.avg_confidence > 0.5
