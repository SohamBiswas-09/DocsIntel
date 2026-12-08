"""OCR orchestration service: PDF/image rendering, preprocessing, OCR, and DB persistence."""

import io
import logging
import uuid

from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.ml.ocr.base import OCREngine
from app.ml.preprocessing.image_preprocessor import preprocess_image
from app.ml.preprocessing.pdf_renderer import render_document_pages
from app.models.document import Document, DocumentPage
from app.models.ocr import OCRResult
from app.services.storage_service import StorageBackend

logger = logging.getLogger(__name__)


def _encode_png(rgb_array) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb_array).save(buf, format="PNG")
    return buf.getvalue()


def run_ocr_for_document(
    *,
    db: Session,
    document_id: uuid.UUID,
    storage: StorageBackend,
    ocr_engine: OCREngine,
    preprocessing_strategy: str = "raw",
    max_pages: int = 10,
    dpi: int = 200,
    user_id: uuid.UUID | None = None,
) -> list[OCRResult]:
    """Execute end-to-end OCR for a document and persist page + OCR records."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    raw_bytes = storage.read_bytes(document.storage_path)
    rendered_pages = render_document_pages(
        data=raw_bytes,
        mime_type=document.mime_type,
        dpi=dpi,
        max_pages=max_pages,
    )

    # Clear prior OCR/page rows cleanly if re-running OCR on the same document
    db.execute(delete(OCRResult).where(OCRResult.document_id == document_id))
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))
    db.flush()

    created_results: list[OCRResult] = []
    total_time_ms = 0

    for rendered in rendered_pages:
        processed_img = preprocess_image(rendered.image, strategy=preprocessing_strategy)
        page_png = _encode_png(rendered.image)
        page_key = storage.save_page_image(
            document_id=document_id,
            page_number=rendered.page_number,
            data=page_png,
        )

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
        total_time_ms += ocr_output.processing_time_ms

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
        created_results.append(ocr_row)

    document.page_count = len(rendered_pages)
    db.commit()

    # Reload with page relation for ordered response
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
