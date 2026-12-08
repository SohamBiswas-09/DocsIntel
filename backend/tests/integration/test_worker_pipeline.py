"""End-to-end integration tests for the async worker pipeline, retries, and job APIs."""

import uuid
from pathlib import Path

import numpy as np
import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config.settings import Settings
from app.db.session import create_session_factory
from app.ml.classification.base import BaseClassifier
from app.ml.classification.types import ClassificationOutput
from app.ml.ocr.base import OCREngine
from app.ml.ocr.types import OCRPageResult, OCRToken
from app.services.storage_service import LocalStorageBackend
from app.worker.runner import run_once


class DeterministicInvoiceOCR(OCREngine):
    engine_name = "test_ocr"
    engine_version = "0.1"

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        h, w = image.shape[:2]
        lines = [
            "TAX INVOICE",
            "Vendor: Acme Systems Ltd",
            "Invoice Number: INV-2026-9901",
            "Invoice Date: 2026-10-01",
            "Due Date: 2026-10-31",
            "Subtotal: 2000.00",
            "Tax Amount: 360.00",
            "Total Amount: 2360.00 INR",
        ]
        tokens = [
            OCRToken(
                text=ln, bbox=[10.0, float(i * 25), 300.0, float(i * 25 + 20)], confidence=0.96
            )
            for i, ln in enumerate(lines)
        ]
        return OCRPageResult(
            page_number=page_number,
            width=w,
            height=h,
            raw_text="\n".join(lines),
            tokens=tokens,
            avg_confidence=0.96,
            engine_name=self.engine_name,
            engine_version=self.engine_version,
            processing_time_ms=5,
        )


class FlakyOCREngine(OCREngine):
    engine_name = "flaky_ocr"
    engine_version = "0.1"

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0
        self._delegate = DeterministicInvoiceOCR()

    def extract_page(self, image: np.ndarray, *, page_number: int = 1) -> OCRPageResult:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("Simulated transient OCR timeout")
        return self._delegate.extract_page(image, page_number=page_number)


class DeterministicClassifier(BaseClassifier):
    model_name = "test_clf"
    model_version = "v1.0"

    def predict(self, text: str, *, confidence_threshold: float = 0.0) -> ClassificationOutput:
        return ClassificationOutput(
            predicted_class="invoice",
            confidence=0.97,
            class_probabilities={"invoice": 0.97, "receipt": 0.02, "other": 0.01},
            model_name=self.model_name,
            model_version=self.model_version,
            explanation={"top_contributing_terms": ["invoice", "subtotal"]},
            processing_time_ms=2,
        )

    def save(self, artifact_dir: str | Path) -> Path:
        return Path(artifact_dir)

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "DeterministicClassifier":
        return cls()


def _make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "TAX INVOICE INV-2026-9901")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_end_to_end_upload_worker_and_reprocess(
    client: TestClient,
    db_engine: Engine,
    test_settings: Settings,
) -> None:
    session_factory = create_session_factory(db_engine)
    storage = LocalStorageBackend(test_settings.storage_dir)

    # 1. Upload document -> creates queued job
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("invoice.pdf", _make_pdf(), "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]
    job_id = upload.json()["job_id"]

    # Conflict if reprocess requested while job is still queued
    conflict = client.post(f"/api/documents/{doc_id}/reprocess")
    assert conflict.status_code == 409

    # 2. Worker executes full pipeline
    did_work = run_once(
        session_factory=session_factory,
        settings=test_settings,
        storage=storage,
        ocr_engine=DeterministicInvoiceOCR(),
        classifier=DeterministicClassifier(),
        worker_id="worker-test-1",
    )
    assert did_work is True

    # Idle worker returns False
    assert (
        run_once(
            session_factory=session_factory,
            settings=test_settings,
            storage=storage,
            ocr_engine=DeterministicInvoiceOCR(),
            classifier=DeterministicClassifier(),
            worker_id="worker-test-1",
        )
        is False
    )

    # 3. Verify Job, Document, OCR, Classification, and Extraction APIs
    job_resp = client.get(f"/api/jobs/{job_id}")
    assert job_resp.status_code == 200
    assert job_resp.json()["status"] == "completed"
    assert job_resp.json()["current_stage"] == "completed"
    assert job_resp.json()["attempts"] == 1

    doc_resp = client.get(f"/api/documents/{doc_id}")
    assert doc_resp.json()["status"] == "completed"
    assert doc_resp.json()["predicted_doc_type"] == "invoice"
    assert doc_resp.json()["processing_time_ms"] is not None

    assert client.get(f"/api/documents/{doc_id}/ocr").json()["page_count"] == 1
    assert (
        client.get(f"/api/documents/{doc_id}/classification").json()["predicted_class"] == "invoice"
    )
    ext_body = client.get(f"/api/documents/{doc_id}/extraction").json()
    assert ext_body["missing_required_fields"] == []
    assert ext_body["field_count"] >= 7

    # 4. Reprocess after completion succeeds (202) and appears in job history
    reproc = client.post(f"/api/documents/{doc_id}/reprocess")
    assert reproc.status_code == 202
    jobs_list = client.get(f"/api/documents/{doc_id}/jobs")
    assert jobs_list.status_code == 200
    assert len(jobs_list.json()) == 2

    # Missing job ID -> 404
    assert client.get(f"/api/jobs/{uuid.uuid4()}").status_code == 404


def test_worker_retries_transient_failure_and_marks_terminal_failure(
    client: TestClient,
    db_engine: Engine,
    test_settings: Settings,
) -> None:
    test_settings.worker_max_attempts = 2
    session_factory = create_session_factory(db_engine)
    storage = LocalStorageBackend(test_settings.storage_dir)

    # Case A: Fails once, succeeds on retry attempt 2
    up1 = client.post(
        "/api/documents/upload",
        files={"file": ("retry.pdf", _make_pdf(), "application/pdf")},
    )
    job1_id = up1.json()["job_id"]
    flaky_once = FlakyOCREngine(fail_times=1)

    assert (
        run_once(
            session_factory=session_factory,
            settings=test_settings,
            storage=storage,
            ocr_engine=flaky_once,
            classifier=DeterministicClassifier(),
            worker_id="worker-retry",
        )
        is True
    )
    after_attempt_1 = client.get(f"/api/jobs/{job1_id}").json()
    assert after_attempt_1["status"] == "queued"
    assert after_attempt_1["attempts"] == 1
    assert after_attempt_1["error_type"] == "RuntimeError"

    assert (
        run_once(
            session_factory=session_factory,
            settings=test_settings,
            storage=storage,
            ocr_engine=flaky_once,
            classifier=DeterministicClassifier(),
            worker_id="worker-retry",
        )
        is True
    )
    after_attempt_2 = client.get(f"/api/jobs/{job1_id}").json()
    assert after_attempt_2["status"] == "completed"
    assert after_attempt_2["attempts"] == 2
    assert after_attempt_2["error_type"] is None

    # Case B: Fails persistently across max_attempts=2 -> permanently failed
    up2 = client.post(
        "/api/documents/upload",
        files={"file": ("always_fail.pdf", _make_pdf(), "application/pdf")},
    )
    doc2_id = up2.json()["document"]["id"]
    job2_id = up2.json()["job_id"]
    always_fail = FlakyOCREngine(fail_times=5)

    for _ in range(2):
        run_once(
            session_factory=session_factory,
            settings=test_settings,
            storage=storage,
            ocr_engine=always_fail,
            classifier=DeterministicClassifier(),
            worker_id="worker-fail",
        )

    final_job = client.get(f"/api/jobs/{job2_id}").json()
    assert final_job["status"] == "failed"
    assert final_job["attempts"] == 2
    assert final_job["completed_at"] is not None
    assert final_job["error_type"] == "RuntimeError"

    final_doc = client.get(f"/api/documents/{doc2_id}").json()
    assert final_doc["status"] == "failed"
    assert "Simulated transient OCR timeout" in final_doc["error_message"]
