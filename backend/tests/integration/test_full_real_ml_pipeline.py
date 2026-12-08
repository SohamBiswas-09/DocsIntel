"""End-to-end integration test using real RapidOCR + real TF-IDF classifier + real extractors."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config.settings import Settings
from app.db.session import create_session_factory
from app.ml.classification.tfidf_classifier import TfidfLogisticClassifier
from app.ml.ocr.factory import get_ocr_engine
from app.services.storage_service import LocalStorageBackend
from app.worker.runner import run_once


def _train_real_classifier() -> TfidfLogisticClassifier:
    texts = [
        "TAX INVOICE Vendor Acme Invoice Number INV-1042 Subtotal 45000 GST Tax 8100 Total 53100",
        "COMMERCIAL INVOICE Bill To Client Ref INV-2026 Due Date Net 30 Balance Payable USD",
        "INVOICE Vendor Orion Supplies Invoice Date 2026-11-15 Subtotal 12000 Tax Amount 2160",
        "SALES RECEIPT Metro Hardware Keyboard x1 1299 Mouse x2 599 Total Paid 2621 UPI",
        "POS RECEIPT Till Slip Bean Cafe Espresso 150 Cash Tendered Keep receipt for exchange",
        "RECEIPT #8821 FreshMart Bread 80 Milk 60 Subtotal 140 Tax 7 Grand Total 147 VISA",
        "RESUME Aarav Sharma Email aarav@example.com Skills Python FastAPI PyTorch M.Tech",
        "CURRICULUM VITAE Jane Smith Work Experience Software Engineer Projects ML Pipeline",
        "RESUME Contact Phone Location Skills SQL React OpenCV Experience Intern AWS",
        "CERTIFICATE OF COMPLETION National Institute of Technology certify Meera degree M.Tech",
        "OFFICIAL ACADEMIC CERTIFICATE University Senate Degree Bachelor of Engineering Grade A+",
        "DEGREE AWARD CERTIFICATE Registration Number REG-2026 Candidate Name Distinction Date",
    ]
    labels = [
        "invoice",
        "invoice",
        "invoice",
        "receipt",
        "receipt",
        "receipt",
        "resume",
        "resume",
        "resume",
        "certificate",
        "certificate",
        "certificate",
    ]
    return TfidfLogisticClassifier(model_version="v1.0-integration").fit(texts, labels)


def test_real_end_to_end_invoice_pipeline_and_export(
    client: TestClient,
    db_engine: Engine,
    test_settings: Settings,
) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    sample_pdf = repo_root / "data" / "samples" / "sample_invoice.pdf"
    assert sample_pdf.is_file(), "Expected sample_invoice.pdf in data/samples/"

    upload = client.post(
        "/api/documents/upload",
        files={"file": ("sample_invoice.pdf", sample_pdf.read_bytes(), "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]
    job_id = upload.json()["job_id"]

    # Run real RapidOCR + real TF-IDF+LR + real InvoiceExtractor + real validation
    did_work = run_once(
        session_factory=create_session_factory(db_engine),
        settings=test_settings,
        storage=LocalStorageBackend(test_settings.storage_dir),
        ocr_engine=get_ocr_engine("rapidocr"),
        classifier=_train_real_classifier(),
        worker_id="real-e2e-worker",
    )
    assert did_work is True

    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "completed"
    doc = client.get(f"/api/documents/{doc_id}").json()
    assert doc["status"] == "completed"
    assert doc["predicted_doc_type"] == "invoice"

    ext = client.get(f"/api/documents/{doc_id}/extraction").json()
    assert ext["missing_required_fields"] == []
    by_name = {f["field_name"]: f for f in ext["fields"]}
    assert by_name["invoice_number"]["field_value"] == "INV-2026-1042"
    assert by_name["total_amount"]["field_value"] == 53100.0
    assert by_name["total_amount"]["is_valid"] is True

    # Verify JSON and CSV export endpoints work on the real extracted document
    export_json = client.get(f"/api/documents/{doc_id}/export/json")
    assert export_json.status_code == 200
    assert export_json.json()["fields"]["invoice_number"] == "INV-2026-1042"

    export_csv = client.get(f"/api/documents/{doc_id}/export/csv")
    assert export_csv.status_code == 200
    assert "INV-2026-1042" in export_csv.text
