"""API tests for OCR execution and retrieval endpoints using a deterministic fake engine."""

import uuid
from pathlib import Path

import numpy as np
import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.documents import get_ocr
from app.config.settings import Settings
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken


class FakeOCREngine(OCREngine):
    engine_name = "fake_ocr"
    engine_version = "0.0.1"

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        h, w = image.shape[:2]
        token = OCRToken(
            text=f"Invoice Page {page_number}",
            bbox=[10.0, 20.0, 200.0, 45.0],
            confidence=0.97,
        )
        return OCRPageResult(
            page_number=page_number,
            width=w,
            height=h,
            raw_text=token.text,
            tokens=[token],
            avg_confidence=0.97,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=5,
        )


def _make_pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1}")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_run_and_get_document_ocr_and_cleanup_on_delete(
    app: FastAPI, client: TestClient, test_settings: Settings
) -> None:
    app.dependency_overrides[get_ocr] = lambda: FakeOCREngine()

    upload = client.post(
        "/api/documents/upload",
        files={"file": ("invoice.pdf", _make_pdf(pages=2), "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]

    # Trigger OCR
    run_resp = client.post(f"/api/documents/{doc_id}/ocr?strategy=light")
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["document_id"] == doc_id
    assert body["page_count"] == 2
    assert body["avg_confidence"] == 0.97
    assert "Invoice Page 1" in body["full_text"]
    assert "Invoice Page 2" in body["full_text"]
    assert body["pages"][0]["page_number"] == 1
    assert body["pages"][0]["tokens_json"][0]["bbox"] == [10.0, 20.0, 200.0, 45.0]

    # Rendered page PNGs were persisted
    page1_file = Path(test_settings.storage_dir) / "pages" / f"{doc_id}_p1.png"
    assert page1_file.is_file()

    # GET returns stored OCR results
    get_resp = client.get(f"/api/documents/{doc_id}/ocr")
    assert get_resp.status_code == 200
    assert get_resp.json()["page_count"] == 2

    # Deleting document cleans up rendered page PNGs as well
    del_resp = client.delete(f"/api/documents/{doc_id}")
    assert del_resp.status_code == 204
    assert not page1_file.exists()


def test_ocr_endpoints_handle_invalid_strategy_and_missing_doc(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_ocr] = lambda: FakeOCREngine()

    missing = client.get(f"/api/documents/{uuid.uuid4()}/ocr")
    assert missing.status_code == 404

    upload = client.post(
        "/api/documents/upload",
        files={"file": ("one.pdf", _make_pdf(pages=1), "application/pdf")},
    )
    doc_id = upload.json()["document"]["id"]
    bad_strat = client.post(f"/api/documents/{doc_id}/ocr?strategy=invalid_mode")
    assert bad_strat.status_code == 400
    assert bad_strat.json()["error"]["code"] == "bad_request"
