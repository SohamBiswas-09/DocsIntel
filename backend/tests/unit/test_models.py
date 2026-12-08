"""Unit tests for all 7 ORM models, relationships, constraints, and Pydantic schemas."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    ClassificationResult,
    ConfidenceTier,
    Document,
    DocumentPage,
    DocumentStatus,
    ExtractedField,
    JobStatus,
    OCRResult,
    ProcessingJob,
    User,
)
from app.schemas.document import DocumentDetailResponse
from app.schemas.job import JobResponse
from app.schemas.results import (
    ClassificationResultResponse,
    ExtractedFieldResponse,
    OCRResultResponse,
)


def test_full_document_graph_and_schema_serialization(db_session: Session) -> None:
    user = User(email="alice@example.com", hashed_password="hashed_pw", full_name="Alice")
    db_session.add(user)
    db_session.flush()

    doc = Document(
        user_id=user.id,
        original_filename="invoice_001.pdf",
        storage_path="storage/u1/doc1.pdf",
        mime_type="application/pdf",
        file_size_bytes=42000,
        page_count=1,
        sha256_hash="a" * 64,
        status=DocumentStatus.COMPLETED.value,
        predicted_doc_type="invoice",
        classification_confidence=0.94,
        processing_time_ms=850,
    )
    db_session.add(doc)
    db_session.flush()

    page = DocumentPage(
        document_id=doc.id,
        page_number=1,
        image_path="storage/u1/doc1_p1.png",
        width=1654,
        height=2339,
        preprocessing_strategy="raw",
    )
    db_session.add(page)
    db_session.flush()

    ocr = OCRResult(
        document_id=doc.id,
        page_id=page.id,
        engine_name="paddleocr",
        engine_version="2.9.0",
        raw_text="Invoice No: INV-1042",
        tokens_json=[{"text": "INV-1042", "bbox": [100, 50, 220, 90], "confidence": 0.98}],
        avg_confidence=0.98,
        processing_time_ms=420,
    )
    cls_res = ClassificationResult(
        document_id=doc.id,
        predicted_class="invoice",
        confidence=0.94,
        class_probabilities={"invoice": 0.94, "receipt": 0.03, "resume": 0.01, "other": 0.02},
        model_name="tfidf_logreg",
        model_version="v0.1",
        explanation_json={"top_terms": ["invoice", "subtotal", "due date"]},
        processing_time_ms=12,
    )
    field = ExtractedField(
        document_id=doc.id,
        field_name="invoice_number",
        field_value="INV-1042",
        normalized_value="INV-1042",
        confidence=0.96,
        confidence_tier=ConfidenceTier.HIGH.value,
        is_valid=True,
        validation_errors=[],
        source_text="Invoice No: INV-1042",
        source_bbox=[100.0, 50.0, 220.0, 90.0],
        source_page=1,
        extractor_version="v0.1",
    )
    job = ProcessingJob(
        document_id=doc.id,
        status=JobStatus.COMPLETED.value,
        current_stage="validation",
        attempts=1,
        max_attempts=3,
        worker_id="worker-1",
    )
    db_session.add_all([ocr, cls_res, field, job])
    db_session.commit()

    db_session.refresh(doc)
    assert len(doc.pages) == 1
    assert len(doc.ocr_results) == 1
    assert len(doc.classification_results) == 1
    assert len(doc.extracted_fields) == 1
    assert len(doc.processing_jobs) == 1

    # Verify Pydantic ORM schema conversion
    doc_dto = DocumentDetailResponse.model_validate(doc)
    assert doc_dto.original_filename == "invoice_001.pdf"
    assert len(doc_dto.pages) == 1

    assert OCRResultResponse.model_validate(ocr).tokens_json[0]["text"] == "INV-1042"
    assert ClassificationResultResponse.model_validate(cls_res).predicted_class == "invoice"
    assert ExtractedFieldResponse.model_validate(field).is_valid is True
    assert JobResponse.model_validate(job).status == "completed"


def test_unique_user_email_constraint(db_session: Session) -> None:
    db_session.add(User(email="dup@example.com", hashed_password="pw1"))
    db_session.commit()

    db_session.add(User(email="dup@example.com", hashed_password="pw2"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_document_cascade_delete_removes_child_records(db_session: Session) -> None:
    doc = Document(
        original_filename="receipt.png",
        storage_path="storage/receipt.png",
        mime_type="image/png",
        file_size_bytes=1234,
        page_count=1,
        sha256_hash="b" * 64,
    )
    db_session.add(doc)
    db_session.flush()

    db_session.add(ProcessingJob(document_id=doc.id, status=JobStatus.QUEUED.value))
    db_session.commit()

    db_session.delete(doc)
    db_session.commit()

    assert db_session.query(ProcessingJob).count() == 0
