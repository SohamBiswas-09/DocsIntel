"""API tests for dashboard summary stats and JSON/CSV document export endpoints."""

import csv
import io

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentStatus
from app.models.extraction import ConfidenceTier, ExtractedField
from app.models.user import User


def test_dashboard_stats_and_json_csv_export(
    client: TestClient,
    db_session: Session,
    test_user: User,
) -> None:
    doc1 = Document(
        user_id=test_user.id,
        original_filename="acme_invoice.pdf",
        storage_path="uploads/d1.pdf",
        mime_type="application/pdf",
        file_size_bytes=5000,
        page_count=1,
        sha256_hash="1" * 64,
        status=DocumentStatus.COMPLETED.value,
        predicted_doc_type="invoice",
        classification_confidence=0.96,
        processing_time_ms=800,
    )
    doc2 = Document(
        user_id=test_user.id,
        original_filename="broken_scan.png",
        storage_path="uploads/d2.png",
        mime_type="image/png",
        file_size_bytes=2000,
        page_count=1,
        sha256_hash="2" * 64,
        status=DocumentStatus.FAILED.value,
        error_message="OCR timeout",
    )
    db_session.add_all([doc1, doc2])
    db_session.flush()

    db_session.add_all(
        [
            ExtractedField(
                document_id=doc1.id,
                field_name="invoice_number",
                field_value="INV-1042",
                normalized_value="INV-1042",
                confidence=0.96,
                confidence_tier=ConfidenceTier.HIGH.value,
                is_valid=True,
                validation_errors=[],
                source_text="Invoice No: INV-1042",
                source_page=1,
                extractor_version="v1.0",
            ),
            ExtractedField(
                document_id=doc1.id,
                field_name="total_amount",
                field_value=54250.0,
                normalized_value="54250.00",
                confidence=0.94,
                confidence_tier=ConfidenceTier.HIGH.value,
                is_valid=True,
                validation_errors=[],
                source_text="Total: 54250.00",
                source_page=1,
                extractor_version="v1.0",
            ),
        ]
    )
    db_session.commit()

    # Stats summary
    stats_resp = client.get("/api/stats/summary")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_documents"] == 2
    assert stats["processed_documents"] == 1
    assert stats["failed_documents"] == 1
    assert stats["avg_processing_time_ms"] == 800.0
    assert stats["by_document_type"] == {"invoice": 1}

    # JSON export
    json_resp = client.get(f"/api/documents/{doc1.id}/export/json")
    assert json_resp.status_code == 200
    assert "acme_invoice_extracted.json" in json_resp.headers["content-disposition"]
    exported_json = json_resp.json()
    assert exported_json["document_type"] == "invoice"
    assert exported_json["fields"]["invoice_number"] == "INV-1042"
    assert exported_json["fields"]["total_amount"] == 54250.0

    # CSV export
    csv_resp = client.get(f"/api/documents/{doc1.id}/export/csv")
    assert csv_resp.status_code == 200
    assert "acme_invoice_extracted.csv" in csv_resp.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
    assert len(rows) == 2
    by_field = {r["field_name"]: r for r in rows}
    assert by_field["invoice_number"]["value"] == "INV-1042"
    assert by_field["total_amount"]["is_valid"] == "true"
