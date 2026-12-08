"""Structured JSON and flattened CSV export service for extracted documents."""

import csv
import io
import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.services import extraction_service


def build_json_export(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> tuple[dict[str, Any], str]:
    """Build structured JSON export payload and suggested download filename."""
    document, fields, missing_required = extraction_service.get_document_extraction(
        db=db,
        document_id=document_id,
        user_id=user_id,
    )

    flat_fields = {f.field_name: f.field_value for f in fields}
    field_details = [
        {
            "field_name": f.field_name,
            "value": f.field_value,
            "normalized_value": f.normalized_value,
            "confidence": f.confidence,
            "confidence_tier": f.confidence_tier,
            "is_valid": f.is_valid,
            "validation_errors": f.validation_errors,
            "source_text": f.source_text,
            "source_page": f.source_page,
        }
        for f in fields
    ]

    payload: dict[str, Any] = {
        "document_id": str(document.id),
        "filename": document.original_filename,
        "document_type": document.predicted_doc_type,
        "classification_confidence": document.classification_confidence,
        "status": document.status,
        "processing_time_ms": document.processing_time_ms,
        "missing_required_fields": missing_required,
        "fields": flat_fields,
        "field_details": field_details,
    }
    stem = document.original_filename.rsplit(".", 1)[0]
    return payload, f"{stem}_extracted.json"


def build_csv_export(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> tuple[str, str]:
    """Build flattened CSV export string and suggested download filename."""
    document, fields, _ = extraction_service.get_document_extraction(
        db=db,
        document_id=document_id,
        user_id=user_id,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "field_name",
            "value",
            "normalized_value",
            "confidence",
            "confidence_tier",
            "is_valid",
            "validation_errors",
            "source_text",
            "source_page",
        ]
    )
    for f in fields:
        serialized_val = (
            json.dumps(f.field_value, ensure_ascii=False)
            if isinstance(f.field_value, (dict, list))
            else ("" if f.field_value is None else str(f.field_value))
        )
        writer.writerow(
            [
                f.field_name,
                serialized_val,
                f.normalized_value or "",
                f"{f.confidence:.4f}",
                f.confidence_tier,
                str(f.is_valid).lower(),
                "; ".join(f.validation_errors or []),
                f.source_text or "",
                "" if f.source_page is None else str(f.source_page),
            ]
        )

    stem = document.original_filename.rsplit(".", 1)[0]
    return buf.getvalue(), f"{stem}_extracted.csv"
