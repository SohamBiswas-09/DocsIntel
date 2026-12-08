"""Strict server-side validation for untrusted uploaded documents."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image, UnidentifiedImageError

from app.core.exceptions import (
    FileValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

# Allowed extensions mapped to their canonical MIME types
ALLOWED_EXTENSION_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
}

ALLOWED_MIME_EXTENSIONS: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/tiff": ".tiff",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


@dataclass(frozen=True)
class ValidatedFile:
    """Result of validating an uploaded document binary."""

    sanitized_filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    page_count: int


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory components and unsafe characters from a user-supplied filename."""
    if not raw_filename:
        return "document"

    # Prevent path traversal by keeping only the final path segment (handle both / and \)
    basename = raw_filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", basename).strip(" .")
    if not cleaned:
        return "document"
    return cleaned[:255]


def detect_mime_from_magic_bytes(data: bytes) -> str | None:
    """Detect canonical MIME type from binary file magic signatures."""
    if len(data) < 4:
        return None
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    return None


def _inspect_pdf(data: bytes, max_pdf_pages: int) -> int:
    """Verify PDF structure is not corrupted and enforce page-count limit."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf_doc:
            if pdf_doc.is_encrypted:
                raise FileValidationError("Encrypted or password-protected PDFs are not supported")
            page_count = pdf_doc.page_count
            if page_count < 1:
                raise FileValidationError("PDF contains zero pages")
            if page_count > max_pdf_pages:
                raise FileValidationError(
                    f"PDF has {page_count} pages, exceeding the maximum of {max_pdf_pages} pages"
                )
            # Touch first page to verify xref/page tree is readable
            _ = pdf_doc.load_page(0)
            return page_count
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError("Corrupted or unreadable PDF file") from exc


def _inspect_image(data: bytes, expected_mime: str) -> int:
    """Verify image binary is intact and matches the detected format."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            fmt_to_mime = {
                "PNG": "image/png",
                "JPEG": "image/jpeg",
                "TIFF": "image/tiff",
            }
            if fmt_to_mime.get(fmt) != expected_mime:
                raise UnsupportedMediaTypeError(
                    "Image format does not match expected file signature"
                )
            return getattr(img, "n_frames", 1) or 1
    except (FileValidationError, UnsupportedMediaTypeError):
        raise
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise FileValidationError("Corrupted or unreadable image file") from exc


def validate_uploaded_file(
    *,
    filename: str | None,
    data: bytes,
    max_upload_bytes: int,
    max_pdf_pages: int,
) -> ValidatedFile:
    """Validate uploaded bytes by size, extension, magic bytes, and structural integrity."""
    file_size = len(data)
    if file_size == 0:
        raise FileValidationError("Uploaded file is empty")
    if file_size > max_upload_bytes:
        max_mb = round(max_upload_bytes / (1024 * 1024), 2)
        raise PayloadTooLargeError(f"File exceeds maximum allowed size of {max_mb} MB")

    sanitized = sanitize_filename(filename)
    ext = Path(sanitized).suffix.lower()
    if ext not in ALLOWED_EXTENSION_MIME:
        allowed = ", ".join(sorted(ALLOWED_EXTENSION_MIME))
        raise UnsupportedMediaTypeError(
            f"Unsupported file extension '{ext or '(none)'}'. Allowed: {allowed}"
        )

    detected_mime = detect_mime_from_magic_bytes(data)
    if detected_mime is None:
        raise UnsupportedMediaTypeError(
            "File content does not match any supported document format (PDF, PNG, JPEG, TIFF)"
        )

    expected_mime = ALLOWED_EXTENSION_MIME[ext]
    if detected_mime != expected_mime:
        raise UnsupportedMediaTypeError(
            f"File extension '{ext}' does not match detected content type '{detected_mime}'"
        )

    if detected_mime == "application/pdf":
        page_count = _inspect_pdf(data, max_pdf_pages=max_pdf_pages)
    else:
        page_count = _inspect_image(data, expected_mime=detected_mime)
        if page_count > max_pdf_pages:
            raise FileValidationError(
                f"Multi-page image has {page_count} frames, exceeding maximum of {max_pdf_pages}"
            )

    return ValidatedFile(
        sanitized_filename=sanitized,
        extension=ALLOWED_MIME_EXTENSIONS[detected_mime],
        mime_type=detected_mime,
        file_size_bytes=file_size,
        page_count=page_count,
    )
