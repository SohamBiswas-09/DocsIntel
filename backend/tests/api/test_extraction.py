"""API tests for document information extraction and validation endpoints."""

import uuid
from pathlib import Path

import numpy as np
import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.documents import get_document_classifier, get_ocr
from app.ml.classification.base import BaseClassifier
from app.ml.classification.types import ClassificationOutput
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken


class FakeInvoiceOCR(OCREngine):
    engine_name = "fake_ocr"
    engine_version = "0.0.1"

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        h, w = image.shape[:2]
        lines = [
            "TAX INVOICE",
            "Vendor: Acme Technologies",
            "Invoice Number: INV-1042",
            "Invoice Date: 2026-11-15",
            "Due Date: 2026-12-15",
            "Subtotal: 1000.00",
            "Tax Amount: 180.00",
            "Total Amount: 1180.00 INR",
        ]
        tokens = [
            OCRToken(
                text=ln, bbox=[20.0, float(30 * idx), 350.0, float(30 * idx + 22)], confidence=0.97
            )
            for idx, ln in enumerate(lines)
        ]
        return OCRPageResult(
            page_number=page_number,
            width=w,
            height=h,
            raw_text="\n".join(lines),
            tokens=tokens,
            avg_confidence=0.97,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=4,
        )


class FakeInvoiceClassifier(BaseClassifier):
    model_name = "fake_clf"
    model_version = "v0.1"

    def predict(self, text: str, *, confidence_threshold: float = 0.0) -> ClassificationOutput:
        return ClassificationOutput(
            predicted_class="invoice",
            confidence=0.98,
            class_probabilities={"invoice": 0.98, "receipt": 0.02},
            model_name=self.model_name,
            model_version=self.model_version,
            processing_time_ms=1,
        )

    def save(self, artifact_dir: str | Path) -> Path:
        return Path(artifact_dir)

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "FakeInvoiceClassifier":
        return cls()


def _make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "TAX INVOICE INV-1042")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_extraction_end_to_end_via_api(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_ocr] = lambda: FakeInvoiceOCR()
    app.dependency_overrides[get_document_classifier] = lambda: FakeInvoiceClassifier()

    upload = client.post(
        "/api/documents/upload",
        files={"file": ("inv.pdf", _make_pdf(), "application/pdf")},
    )
    doc_id = upload.json()["document"]["id"]

    # Extraction before classification -> 400
    pre_cls = client.post(f"/api/documents/{doc_id}/extraction")
    assert pre_cls.status_code == 400

    # Run OCR + Classification, then Extraction
    assert client.post(f"/api/documents/{doc_id}/ocr").status_code == 200
    assert client.post(f"/api/documents/{doc_id}/classification").status_code == 200

    ext_resp = client.post(f"/api/documents/{doc_id}/extraction")
    assert ext_resp.status_code == 200
    body = ext_resp.json()
    assert body["document_type"] == "invoice"
    assert body["missing_required_fields"] == []
    assert body["field_count"] >= 7
    assert body["valid_field_count"] == body["field_count"]

    by_name = {f["field_name"]: f for f in body["fields"]}
    assert by_name["invoice_number"]["field_value"] == "INV-1042"
    assert by_name["invoice_number"]["confidence_tier"] == "high"
    assert by_name["invoice_number"]["source_bbox"] is not None
    assert by_name["total_amount"]["field_value"] == 1180.0

    # GET returns persisted fields
    get_resp = client.get(f"/api/documents/{doc_id}/extraction")
    assert get_resp.status_code == 200
    assert get_resp.json()["field_count"] == body["field_count"]

    # Missing document -> 404
    assert client.get(f"/api/documents/{uuid.uuid4()}/extraction").status_code == 404
