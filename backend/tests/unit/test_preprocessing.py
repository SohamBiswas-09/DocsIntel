"""Unit tests for PDF/image rendering and OpenCV preprocessing strategies."""

import io

import cv2
import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw

from app.core.exceptions import BadRequestError
from app.ml.preprocessing.image_preprocessor import (
    PREPROCESSING_STRATEGIES,
    estimate_skew_angle,
    preprocess_image,
)
from app.ml.preprocessing.pdf_renderer import render_document_pages


def _make_pdf_bytes(num_pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Invoice Page {i + 1}")
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 200), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_render_pdf_and_image_pages() -> None:
    pdf_pages = render_document_pages(
        data=_make_pdf_bytes(num_pages=2),
        mime_type="application/pdf",
        dpi=120,
    )
    assert len(pdf_pages) == 2
    assert pdf_pages[0].page_number == 1
    assert pdf_pages[0].image.ndim == 3
    assert pdf_pages[0].image.shape[2] == 3

    img_pages = render_document_pages(data=_make_png_bytes(), mime_type="image/png")
    assert len(img_pages) == 1
    assert (img_pages[0].width, img_pages[0].height) == (320, 200)


@pytest.mark.parametrize("strategy", list(PREPROCESSING_STRATEGIES.keys()))
def test_all_preprocessing_strategies_return_rgb_uint8(strategy: str) -> None:
    sample = np.full((600, 800, 3), 240, dtype=np.uint8)
    cv2.putText(sample, "INVOICE 1042", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (20, 20, 20), 3)

    out = preprocess_image(sample, strategy=strategy)
    assert out.dtype == np.uint8
    assert out.ndim == 3
    assert out.shape[2] == 3


def test_unknown_preprocessing_strategy_raises_bad_request() -> None:
    sample = np.full((100, 100, 3), 255, dtype=np.uint8)
    with pytest.raises(BadRequestError, match="Unknown preprocessing strategy"):
        preprocess_image(sample, strategy="nonexistent")


def test_estimate_skew_angle_detects_rotation() -> None:
    img = Image.new("RGB", (600, 300), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    for y in range(60, 240, 35):
        draw.rectangle([80, y, 520, y + 10], fill=(10, 10, 10))
    arr = np.array(img, dtype=np.uint8)

    rot_m = cv2.getRotationMatrix2D((300.0, 150.0), 6.0, 1.0)
    skewed = cv2.warpAffine(arr, rot_m, (600, 300), borderValue=(255, 255, 255))

    detected = estimate_skew_angle(skewed)
    assert abs(detected) > 2.0
