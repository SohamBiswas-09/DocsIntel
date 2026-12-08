"""Document classification service: OCR text aggregation, ML inference, and DB persistence."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, NotFoundError
from app.ml.classification.base import BaseClassifier
from app.models.classification import ClassificationResult
from app.models.document import Document
from app.services import ocr_service

logger = logging.getLogger(__name__)


def classify_document(
    *,
    db: Session,
    document_id: uuid.UUID,
    classifier: BaseClassifier,
    confidence_threshold: float = 0.0,
    user_id: uuid.UUID | None = None,
) -> ClassificationResult:
    """Classify a document using its persisted OCR text and store the result."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    ocr_rows = ocr_service.get_document_ocr_results(db=db, document_id=document_id)
    if not ocr_rows:
        raise BadRequestError(
            "OCR results not found for this document. Run OCR before classification."
        )

    combined_text = "\n\n".join(row.raw_text for row in ocr_rows if row.raw_text).strip()
    if not combined_text:
        raise BadRequestError("OCR text is empty; cannot classify document.")

    prediction = classifier.predict(
        combined_text,
        confidence_threshold=confidence_threshold,
    )

    result = ClassificationResult(
        document_id=document_id,
        predicted_class=prediction.predicted_class,
        confidence=prediction.confidence,
        class_probabilities=prediction.class_probabilities,
        model_name=prediction.model_name,
        model_version=prediction.model_version,
        explanation_json=prediction.explanation,
        processing_time_ms=prediction.processing_time_ms,
    )
    db.add(result)

    document.predicted_doc_type = prediction.predicted_class
    document.classification_confidence = prediction.confidence
    db.commit()
    db.refresh(result)

    logger.info(
        "Document classified",
        extra={
            "document_id": str(document_id),
            "predicted_class": result.predicted_class,
            "confidence": result.confidence,
            "model_name": result.model_name,
            "model_version": result.model_version,
            "processing_time_ms": result.processing_time_ms,
        },
    )
    return result


def get_document_classification(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> ClassificationResult:
    """Return the most recent classification result for a document."""
    document = db.get(Document, document_id)
    if document is None or (user_id is not None and document.user_id != user_id):
        raise NotFoundError(f"Document '{document_id}' not found")

    stmt = (
        select(ClassificationResult)
        .where(ClassificationResult.document_id == document_id)
        .order_by(ClassificationResult.created_at.desc())
        .limit(1)
    )
    result = db.scalar(stmt)
    if result is None:
        raise NotFoundError(f"Classification result not found for document '{document_id}'")
    return result
