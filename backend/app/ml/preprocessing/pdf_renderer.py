"""Convert PDFs and multi-frame images into RGB NumPy arrays for OCR."""

import io
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import pymupdf
from PIL import Image, ImageSequence

from app.core.exceptions import FileValidationError


@dataclass(frozen=True)
class RenderedPage:
    """Single document page rendered as an RGB uint8 NumPy array."""

    page_number: int
    image: np.ndarray
    width: int
    height: int


def iter_document_pages(
    *,
    data: bytes,
    mime_type: str,
    dpi: int = 150,
    max_pages: int = 10,
) -> Iterator[RenderedPage]:
    """Yield rendered RGB pages one at a time to keep peak memory low."""
    if mime_type == "application/pdf":
        yield from _iter_pdf(data, dpi=dpi, max_pages=max_pages)
    else:
        yield from _iter_image(data, max_pages=max_pages)


def render_document_pages(
    *,
    data: bytes,
    mime_type: str,
    dpi: int = 150,
    max_pages: int = 10,
) -> list[RenderedPage]:
    """Render a PDF or image binary into a list of RGB page images."""
    return list(iter_document_pages(data=data, mime_type=mime_type, dpi=dpi, max_pages=max_pages))


def _iter_pdf(data: bytes, *, dpi: int, max_pages: int) -> Iterator[RenderedPage]:
    zoom = dpi / 72.0
    matrix = pymupdf.Matrix(zoom, zoom)

    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf_doc:
            total = min(pdf_doc.page_count, max_pages)
            for idx in range(total):
                page = pdf_doc.load_page(idx)
                pix = page.get_pixmap(matrix=matrix, colorspace=pymupdf.csRGB, alpha=False)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                rgb = img.copy()
                width, height = pix.width, pix.height
                del pix
                yield RenderedPage(
                    page_number=idx + 1,
                    image=rgb,
                    width=width,
                    height=height,
                )
    except Exception as exc:
        raise FileValidationError("Failed to render PDF pages") from exc


def _iter_image(data: bytes, *, max_pages: int) -> Iterator[RenderedPage]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            for idx, frame in enumerate(ImageSequence.Iterator(img)):
                if idx >= max_pages:
                    break
                rgb_img = frame.convert("RGB")
                arr = np.array(rgb_img, dtype=np.uint8)
                height, width = arr.shape[:2]
                yield RenderedPage(
                    page_number=idx + 1,
                    image=arr,
                    width=width,
                    height=height,
                )
    except Exception as exc:
        raise FileValidationError("Failed to decode image document") from exc
