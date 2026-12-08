"""API tests for document classification endpoints."""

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


class FakeInvoiceOCREngine(OCREngine):
    engine_name = "fake_ocr"
    engine_version = "0.0.1"

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        h, w = image.shape[:2]
        text = "TAX INVOICE Invoice Number INV-1042 Subtotal 1000 Tax 180 Total 1180"
        return OCRPageResult(
            page_number=page_number,
            width=w,
            height=h,
            raw_text=text,
            tokens=[OCRToken(text=text, bbox=[10.0, 10.0, 400.0, 40.0], confidence=0.99)],
            avg_confidence=0.99,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=4,
        )


class FakeClassifier(BaseClassifier):
    model_name = "fake_tfidf"
    model_version = "v0.1"

    def predict(self, text: str, *, confidence_threshold: float = 0.0) -> ClassificationOutput:
        return ClassificationOutput(
            predicted_class="invoice",
            confidence=0.95,
            class_probabilities={"invoice": 0.95, "receipt": 0.03, "other": 0.02},
            model_name=self.model_name,
            model_version=self.model_version,
            explanation={"top_contributing_terms": ["invoice", "subtotal"]},
            processing_time_ms=2,
        )

    def save(self, artifact_dir: str | Path) -> Path:
        return Path(artifact_dir)

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "FakeClassifier":
        return cls()


def _make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "TAX INVOICE INV-1042")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_classification_flow_and_error_guards(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_ocr] = lambda: FakeInvoiceOCREngine()
    app.dependency_overrides[get_document_classifier] = lambda: FakeClassifier()

    # Upload document
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("inv.pdf", _make_pdf(), "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]

    # Classify before OCR -> 400
    pre_ocr = client.post(f"/api/documents/{doc_id}/classification")
    assert pre_ocr.status_code == 400
    assert pre_ocr.json()["error"]["code"] == "bad_request"

    # GET classification before running -> 404
    assert client.get(f"/api/documents/{doc_id}/classification").status_code == 404

    # Run OCR, then classify
    assert client.post(f"/api/documents/{doc_id}/ocr").status_code == 200
    cls_resp = client.post(f"/api/documents/{doc_id}/classification")
    assert cls_resp.status_code == 200
    body = cls_resp.json()
    assert body["predicted_class"] == "invoice"
    assert body["confidence"] == 0.95
    assert body["class_probabilities"]["invoice"] == 0.95
    assert body["model_name"] == "fake_tfidf"

    # GET classification returns stored result
    get_cls = client.get(f"/api/documents/{doc_id}/classification")
    assert get_cls.status_code == 200
    assert get_cls.json()["predicted_class"] == "invoice"

    # Document metadata updated with predicted_doc_type & confidence
    doc_resp = client.get(f"/api/documents/{doc_id}")
    assert doc_resp.status_code == 200
    assert doc_resp.json()["predicted_doc_type"] == "invoice"
    assert doc_resp.json()["classification_confidence"] == 0.95

    # Missing document -> 404
    assert client.get(f"/api/documents/{uuid.uuid4()}/classification").status_code == 404
