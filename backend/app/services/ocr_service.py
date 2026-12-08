"""OCR orchestration: page-by-page rendering, digital-PDF fast path, OCR, and persistence."""

import gc
import io
import logging
import time
import uuid

import pymupdf
from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken
from app.ml.preprocessing.image_preprocessor import preprocess_image
from app.ml.preprocessing.pdf_renderer import iter_document_pages
from app.models.document import Document, DocumentPage
from app.models.ocr import OCRResult
from app.services.storage_service import StorageBackend

logger = logging.getLogger(__name__)


def _encode_png(rgb_array) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb_array).save(buf, format="PNG")
    return buf.getvalue()


def _try_extract_native_pdf_pages(
    data: bytes,
    *,
    max_pages: int,
) -> list[OCRPageResult] | None:
    """Extract embedded text & line bounding boxes directly from digital PDFs.

    Returns None if the PDF appears to be scanned (insufficient embedded text),
    in which case the caller falls back to full image rendering + neural OCR.
    """
    results: list[OCRPageResult] = []
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf_doc:
            total = min(pdf_doc.page_count, max_pages)
            if total == 0:
                return None

            non_empty_pages = 0
            for idx in range(total):
                t0 = time.perf_counter()
                page = pdf_doc.load_page(idx)
                rect = page.rect
                raw_text = page.get_text("text").strip()
                if len(raw_text) >= 20:
                    non_empty_pages += 1

                tokens: list[OCRToken] = []
                text_dict = page.get_text("dict")
                for block in text_dict.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        line_text = "".join(
                            span.get("text", "") for span in line.get("spans", [])
                        ).strip()
                        if not line_text:
                            continue
                        bbox = [round(float(v), 2) for v in line.get("bbox", [0, 0, 0, 0])]
                        tokens.append(OCRToken(text=line_text, bbox=bbox, confidence=0.99))

                duration_ms = int(round((time.perf_counter() - t0) * 1000))
                results.append(
                    OCRPageResult(
                        page_number=idx + 1,
                        width=int(round(rect.width)),
                        height=int(round(rect.height)),
                        raw_text=raw_text,
                        tokens=tokens,
                        avg_confidence=0.99 if tokens else 0.0,
                        engine_name="pymupdf_text",
                        engine_version=getattr(pymupdf, "__version__", "2.x"),
                        processing_time_ms=duration_ms,
                    )
                )

            # Use native text only if at least half the pages contain real selectable text
            if non_empty_pages >= max(1, (total + 1) // 2):
                return results
            return None
    except Exception:
        return None


def run_ocr_for_document(
    *,
    db: Session,
    document_id: uuid.UUID,
    storage: StorageBackend,
    ocr_engine: OCREngine,
    preprocessing_strategy: str = "raw",
    max_pages: int = 10,
    dpi: int = 150,
    user_id: uuid.UUID | None = None,
) -> list[OCRResult]:
    """Execute end-to-end OCR for a document with low peak memory usage."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    raw_bytes = storage.read_bytes(document.storage_path)

    # Clear prior OCR/page rows cleanly if re-running OCR on the same document
    db.execute(delete(OCRResult).where(OCRResult.document_id == document_id))
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))
    db.flush()

    # Fast, low-memory path for digital text PDFs when using the real RapidOCR engine
    native_pages: list[OCRPageResult] | None = None
    if (
        document.mime_type == "application/pdf"
        and preprocessing_strategy == "raw"
        and ocr_engine.engine_name in {"rapidocr_ppocrv4", "paddleocr"}
    ):
        native_pages = _try_extract_native_pdf_pages(raw_bytes, max_pages=max_pages)

    if native_pages is not None:
        for ocr_output in native_pages:
            page_row = DocumentPage(
                document_id=document_id,
                page_number=ocr_output.page_number,
                image_path=document.storage_path,
                width=ocr_output.width,
                height=ocr_output.height,
                preprocessing_strategy="native_pdf_text",
            )
            db.add(page_row)
            db.flush()

            ocr_row = OCRResult(
                document_id=document_id,
                page_id=page_row.id,
                engine_name=ocr_output.engine_name,
                engine_version=ocr_output.engine_version,
                raw_text=ocr_output.raw_text,
                tokens_json=[tok.to_dict() for tok in ocr_output.tokens],
                avg_confidence=ocr_output.avg_confidence,
                processing_time_ms=ocr_output.processing_time_ms,
            )
            db.add(ocr_row)

        document.page_count = len(native_pages)
        db.commit()
        return get_document_ocr_results(db=db, document_id=document_id)

    # Image or scanned-PDF path: stream one page at a time and release buffers immediately
    page_count = 0
    for rendered in iter_document_pages(
        data=raw_bytes,
        mime_type=document.mime_type,
        dpi=dpi,
        max_pages=max_pages,
    ):
        page_count += 1
        processed_img = preprocess_image(rendered.image, strategy=preprocessing_strategy)
        page_png = _encode_png(rendered.image)
        page_key = storage.save_page_image(
            document_id=document_id,
            page_number=rendered.page_number,
            data=page_png,
        )
        del page_png

        page_row = DocumentPage(
            document_id=document_id,
            page_number=rendered.page_number,
            image_path=page_key,
            width=rendered.width,
            height=rendered.height,
            preprocessing_strategy=preprocessing_strategy,
        )
        db.add(page_row)
        db.flush()

        ocr_output = ocr_engine.extract_page(processed_img, page_number=rendered.page_number)
        del processed_img

        ocr_row = OCRResult(
            document_id=document_id,
            page_id=page_row.id,
            engine_name=ocr_output.engine_name,
            engine_version=ocr_output.engine_version,
            raw_text=ocr_output.raw_text,
            tokens_json=[tok.to_dict() for tok in ocr_output.tokens],
            avg_confidence=ocr_output.avg_confidence,
            processing_time_ms=ocr_output.processing_time_ms,
        )
        db.add(ocr_row)
        gc.collect()

    document.page_count = page_count
    db.commit()

    return get_document_ocr_results(db=db, document_id=document_id)


def get_document_ocr_results(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> list[OCRResult]:
    """Return all stored OCR results for a document ordered by page number."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    stmt = (
        select(OCRResult)
        .options(selectinload(OCRResult.page))
        .where(OCRResult.document_id == document_id)
    )
    results = list(db.scalars(stmt).all())
    results.sort(key=lambda r: r.page.page_number if r.page is not None else 0)
    return results
