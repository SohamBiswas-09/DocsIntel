"""Unit tests for file validation, magic-byte sniffing, and filename sanitization."""

import io

import pymupdf
import pytest
from PIL import Image

from app.core.exceptions import (
    FileValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.services.file_validation import sanitize_filename, validate_uploaded_file


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(240, 240, 240)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_pdf_bytes(num_pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def test_sanitize_filename_prevents_path_traversal() -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename(r"C:\Users\evil\..\invoice$.pdf") == "invoice_.pdf"
    assert sanitize_filename(None) == "document"


def test_validate_valid_png_and_jpeg() -> None:
    png_res = validate_uploaded_file(
        filename="receipt.png",
        data=_make_png_bytes(),
        max_upload_bytes=1024 * 1024,
        max_pdf_pages=5,
    )
    assert png_res.mime_type == "image/png"
    assert png_res.page_count == 1

    jpg_res = validate_uploaded_file(
        filename="scan.jpeg",
        data=_make_jpeg_bytes(),
        max_upload_bytes=1024 * 1024,
        max_pdf_pages=5,
    )
    assert jpg_res.mime_type == "image/jpeg"
    assert jpg_res.extension == ".jpg"


def test_validate_valid_multipage_pdf() -> None:
    res = validate_uploaded_file(
        filename="invoice.pdf",
        data=_make_pdf_bytes(num_pages=3),
        max_upload_bytes=1024 * 1024,
        max_pdf_pages=5,
    )
    assert res.mime_type == "application/pdf"
    assert res.page_count == 3


def test_reject_pdf_exceeding_max_pages() -> None:
    with pytest.raises(FileValidationError, match="exceeding the maximum of 2 pages"):
        validate_uploaded_file(
            filename="long.pdf",
            data=_make_pdf_bytes(num_pages=4),
            max_upload_bytes=1024 * 1024,
            max_pdf_pages=2,
        )


def test_reject_empty_and_oversized_files() -> None:
    with pytest.raises(FileValidationError, match="empty"):
        validate_uploaded_file(
            filename="empty.pdf",
            data=b"",
            max_upload_bytes=1024,
            max_pdf_pages=5,
        )

    with pytest.raises(PayloadTooLargeError, match="exceeds maximum"):
        validate_uploaded_file(
            filename="big.png",
            data=_make_png_bytes(),
            max_upload_bytes=10,
            max_pdf_pages=5,
        )


def test_reject_disguised_executable_and_mismatched_extension() -> None:
    with pytest.raises(UnsupportedMediaTypeError, match="does not match any supported"):
        validate_uploaded_file(
            filename="invoice.pdf",
            data=b"MZ\x90\x00\x03\x00\x00\x00fake-exe-payload",
            max_upload_bytes=1024 * 1024,
            max_pdf_pages=5,
        )

    with pytest.raises(UnsupportedMediaTypeError, match="does not match detected content type"):
        validate_uploaded_file(
            filename="fake.pdf",
            data=_make_png_bytes(),
            max_upload_bytes=1024 * 1024,
            max_pdf_pages=5,
        )


def test_reject_corrupted_pdf_and_corrupted_png() -> None:
    with pytest.raises(FileValidationError, match="Corrupted or unreadable PDF"):
        validate_uploaded_file(
            filename="broken.pdf",
            data=b"%PDF-1.7\nthis is not a real pdf xref table",
            max_upload_bytes=1024 * 1024,
            max_pdf_pages=5,
        )

    with pytest.raises(FileValidationError, match="Corrupted or unreadable image"):
        validate_uploaded_file(
            filename="broken.png",
            data=b"\x89PNG\r\n\x1a\ncorrupted-bytes",
            max_upload_bytes=1024 * 1024,
            max_pdf_pages=5,
        )
