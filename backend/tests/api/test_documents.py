"""API tests for document upload, validation errors, retrieval, file streaming, and deletion."""

import io
import uuid
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from PIL import Image

from app.config.settings import Settings


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf(pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for idx in range(pages):
        page = doc.new_page()
        page.insert_text((50, 50), f"Sample Document Page {idx + 1}")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_upload_list_get_download_and_delete_document(
    client: TestClient, test_settings: Settings
) -> None:
    pdf_bytes = _make_pdf(pages=2)
    upload_resp = client.post(
        "/api/documents/upload",
        files={"file": ("../../sample_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 202
    payload = upload_resp.json()
    doc_id = payload["document"]["id"]
    assert payload["document"]["original_filename"] == "sample_invoice.pdf"
    assert payload["document"]["mime_type"] == "application/pdf"
    assert payload["document"]["page_count"] == 2
    assert payload["document"]["status"] == "queued"
    assert payload["job_id"]

    # Stored under UUID filename (not user-supplied traversal name)
    stored_file = Path(test_settings.storage_dir) / "uploads" / f"{doc_id}.pdf"
    assert stored_file.is_file()

    # List endpoint
    list_resp = client.get("/api/documents?status=queued&page=1&limit=10")
    assert list_resp.status_code == 200
    list_body = list_resp.json()
    assert list_body["total"] == 1
    assert list_body["items"][0]["id"] == doc_id

    # Get single document
    get_resp = client.get(f"/api/documents/{doc_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == doc_id

    # Download original file
    file_resp = client.get(f"/api/documents/{doc_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"
    assert file_resp.content == pdf_bytes

    # Delete removes both DB record and file on disk
    del_resp = client.delete(f"/api/documents/{doc_id}")
    assert del_resp.status_code == 204
    assert not stored_file.exists()
    assert client.get(f"/api/documents/{doc_id}").status_code == 404


def test_upload_rejects_invalid_extension_and_disguised_file(client: TestClient) -> None:
    resp_txt = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )
    assert resp_txt.status_code == 415
    assert resp_txt.json()["error"]["code"] == "unsupported_media_type"

    resp_fake = client.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", _make_png(), "application/pdf")},
    )
    assert resp_fake.status_code == 415
    assert resp_fake.json()["error"]["code"] == "unsupported_media_type"


def test_upload_rejects_oversized_file(client: TestClient, test_settings: Settings) -> None:
    oversized = b"%PDF-1.7\n" + (b"0" * (test_settings.max_upload_bytes + 128))
    resp = client.post(
        "/api/documents/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "payload_too_large"


def test_upload_rejects_corrupted_pdf_and_too_many_pages(client: TestClient) -> None:
    corrupt_resp = client.post(
        "/api/documents/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7\nnot-valid-pdf", "application/pdf")},
    )
    assert corrupt_resp.status_code == 400
    assert corrupt_resp.json()["error"]["code"] == "file_validation_error"

    many_pages_resp = client.post(
        "/api/documents/upload",
        files={"file": ("many.pdf", _make_pdf(pages=6), "application/pdf")},
    )
    assert many_pages_resp.status_code == 400
    assert many_pages_resp.json()["error"]["code"] == "file_validation_error"


def test_get_missing_document_returns_404(client: TestClient) -> None:
    resp = client.get(f"/api/documents/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_get_document_page_image_renders_png(client: TestClient) -> None:
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("twopage.pdf", _make_pdf(pages=2), "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]

    page1 = client.get(f"/api/documents/{doc_id}/pages/1/image")
    assert page1.status_code == 200
    assert page1.headers["content-type"] == "image/png"
    assert page1.content.startswith(b"\x89PNG\r\n\x1a\n")

    assert client.get(f"/api/documents/{doc_id}/pages/3/image").status_code == 404
    assert client.get(f"/api/documents/{doc_id}/pages/0/image").status_code == 400


def test_list_documents_full_text_search_matches_ocr_and_fields(
    client: TestClient,
    db_session,
) -> None:
    from app.models.extraction import ConfidenceTier, ExtractedField
    from app.models.ocr import OCRResult

    up1 = client.post(
        "/api/documents/upload",
        files={"file": ("alpha_bill.pdf", _make_pdf(pages=1), "application/pdf")},
    )
    up2 = client.post(
        "/api/documents/upload",
        files={"file": ("beta_note.pdf", _make_pdf(pages=1), "application/pdf")},
    )
    doc1_id = uuid.UUID(up1.json()["document"]["id"])
    doc2_id = uuid.UUID(up2.json()["document"]["id"])

    db_session.add(
        OCRResult(
            document_id=doc1_id,
            engine_name="pymupdf_text",
            engine_version="2.2",
            raw_text="Vendor: Helios Robotics Corp Invoice INV-8844",
            tokens_json=[],
            avg_confidence=0.99,
        )
    )
    db_session.add(
        ExtractedField(
            document_id=doc2_id,
            field_name="candidate_name",
            field_value="Kavya Menon",
            normalized_value="Kavya Menon",
            confidence=0.95,
            confidence_tier=ConfidenceTier.HIGH.value,
            is_valid=True,
            validation_errors=[],
            source_text="Candidate: Kavya Menon",
            extractor_version="v1.0",
        )
    )
    db_session.commit()

    # Search matching OCR text
    res_ocr = client.get("/api/documents?q=Helios%20Robotics")
    assert res_ocr.status_code == 200
    assert res_ocr.json()["total"] == 1
    assert res_ocr.json()["items"][0]["id"] == str(doc1_id)

    # Search matching extracted field
    res_field = client.get("/api/documents?q=Kavya")
    assert res_field.status_code == 200
    assert res_field.json()["total"] == 1
    assert res_field.json()["items"][0]["id"] == str(doc2_id)

    # Search matching filename
    res_name = client.get("/api/documents?q=alpha_bill")
    assert res_name.status_code == 200
    assert res_name.json()["total"] == 1

    # Non-matching search
    res_none = client.get("/api/documents?q=nonexistent_xyz_999")
    assert res_none.status_code == 200
    assert res_none.json()["total"] == 0
