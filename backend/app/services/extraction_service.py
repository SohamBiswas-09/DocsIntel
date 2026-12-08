"""Information extraction orchestration service."""

import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config.settings import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.ml.extraction.registry import get_extractor
from app.ml.extraction.types import ExtractionInput, PageOCRData
from app.models.document import Document
from app.models.extraction import ExtractedField
from app.services import ocr_service
from app.services.validation_service import (
    REQUIRED_FIELDS_BY_DOC_TYPE,
    validate_extracted_fields,
)

logger = logging.getLogger(__name__)


def extract_document_fields(
    *,
    db: Session,
    document_id: uuid.UUID,
    settings: Settings,
    user_id: uuid.UUID | None = None,
) -> tuple[Document, list[ExtractedField], list[str]]:
    """Run document-specific extraction + validation and persist ExtractedField rows."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    if not document.predicted_doc_type:
        raise BadRequestError(
            "Document has not been classified yet. Run classification before extraction."
        )

    ocr_rows = ocr_service.get_document_ocr_results(db=db, document_id=document_id)
    if not ocr_rows:
        raise BadRequestError("OCR results not found for this document. Run OCR first.")

    pages = [
        PageOCRData(
            page_number=row.page.page_number if row.page is not None else idx + 1,
            raw_text=row.raw_text,
            tokens=row.tokens_json or [],
        )
        for idx, row in enumerate(ocr_rows)
    ]
    full_text = "\n\n".join(p.raw_text for p in pages if p.raw_text)

    extractor = get_extractor(document.predicted_doc_type)
    extraction_output = extractor.extract(
        ExtractionInput(
            document_type=document.predicted_doc_type,
            full_text=full_text,
            pages=pages,
        )
    )

    validated_fields, missing_required = validate_extracted_fields(
        document_type=document.predicted_doc_type,
        fields=extraction_output.fields,
        high_threshold=settings.confidence_high_threshold,
        review_threshold=settings.confidence_review_threshold,
    )

    # Atomically replace prior extracted fields for idempotency
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == document_id))
    db.flush()

    persisted: list[ExtractedField] = []
    for vf in validated_fields:
        row = ExtractedField(
            document_id=document_id,
            field_name=vf.item.field_name,
            field_value=vf.item.value,
            normalized_value=vf.item.normalized_value,
            confidence=vf.item.confidence,
            confidence_tier=vf.confidence_tier,
            is_valid=vf.is_valid,
            validation_errors=vf.validation_errors,
            source_text=vf.item.source_text,
            source_bbox=vf.item.source_bbox,
            source_page=vf.item.source_page,
            extractor_version=extraction_output.extractor_version,
        )
        db.add(row)
        persisted.append(row)

    db.commit()
    for row in persisted:
        db.refresh(row)

    logger.info(
        "Information extraction completed",
        extra={
            "document_id": str(document_id),
            "document_type": document.predicted_doc_type,
            "field_count": len(persisted),
            "missing_required_count": len(missing_required),
            "extractor_version": extraction_output.extractor_version,
        },
    )
    return document, persisted, missing_required


def get_document_extraction(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> tuple[Document, list[ExtractedField], list[str]]:
    """Retrieve stored extracted fields and compute missing required fields."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    stmt = (
        select(ExtractedField)
        .where(ExtractedField.document_id == document_id)
        .order_by(ExtractedField.field_name.asc())
    )
    rows = list(db.scalars(stmt).all())
    doc_type = (document.predicted_doc_type or "other").lower()
    present = {r.field_name for r in rows if r.field_value not in (None, "", [])}
    required = REQUIRED_FIELDS_BY_DOC_TYPE.get(doc_type, ())
    missing_required = [req for req in required if req not in present]
    return document, rows, missing_required
