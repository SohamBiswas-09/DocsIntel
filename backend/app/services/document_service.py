"""Domain service for document upload, listing, retrieval, and deletion."""

import hashlib
import io
import logging
import uuid

import pymupdf
from fastapi import UploadFile
from PIL import Image, ImageSequence
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config.settings import Settings
from app.core.exceptions import BadRequestError, NotFoundError, PayloadTooLargeError
from app.models.document import Document, DocumentStatus
from app.models.extraction import ExtractedField
from app.models.job import JobStatus, ProcessingJob
from app.models.ocr import OCRResult
from app.services.file_validation import validate_uploaded_file
from app.services.storage_service import StorageBackend

logger = logging.getLogger(__name__)

_READ_CHUNK_BYTES = 1024 * 1024  # 1 MiB streaming chunks


async def _read_upload_with_limit(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an uploaded file in chunks, aborting immediately if it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = round(max_bytes / (1024 * 1024), 2)
            raise PayloadTooLargeError(f"File exceeds maximum allowed size of {max_mb} MB")
        chunks.append(chunk)
    return b"".join(chunks)


async def upload_document(
    *,
    db: Session,
    upload: UploadFile,
    settings: Settings,
    storage: StorageBackend,
    user_id: uuid.UUID | None = None,
) -> tuple[Document, ProcessingJob]:
    """Validate, persist, and enqueue an uploaded document."""
    raw_bytes = await _read_upload_with_limit(upload, max_bytes=settings.max_upload_bytes)
    validated = validate_uploaded_file(
        filename=upload.filename,
        data=raw_bytes,
        max_upload_bytes=settings.max_upload_bytes,
        max_pdf_pages=settings.max_pdf_pages,
    )

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    document_id = uuid.uuid4()
    storage_key = storage.save(
        document_id=document_id,
        extension=validated.extension,
        data=raw_bytes,
    )

    try:
        document = Document(
            id=document_id,
            user_id=user_id,
            original_filename=validated.sanitized_filename,
            storage_path=storage_key,
            mime_type=validated.mime_type,
            file_size_bytes=validated.file_size_bytes,
            page_count=validated.page_count,
            sha256_hash=sha256_hash,
            status=DocumentStatus.QUEUED.value,
        )
        job = ProcessingJob(
            document_id=document_id,
            status=JobStatus.QUEUED.value,
            current_stage="queued",
            max_attempts=settings.worker_max_attempts,
        )
        db.add(document)
        db.add(job)
        db.commit()
        db.refresh(document)
        db.refresh(job)
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        raise

    logger.info(
        "Document uploaded and queued",
        extra={
            "document_id": str(document.id),
            "job_id": str(job.id),
            "mime_type": document.mime_type,
            "file_size_bytes": document.file_size_bytes,
            "page_count": document.page_count,
        },
    )
    return document, job


def list_documents(
    *,
    db: Session,
    status_filter: str | None = None,
    doc_type: str | None = None,
    query: str | None = None,
    page: int = 1,
    limit: int = 20,
    user_id: uuid.UUID | None = None,
) -> tuple[list[Document], int]:
    """Return paginated documents ordered newest-first, with optional full-text search."""
    stmt = select(Document)
    count_stmt = select(func.count()).select_from(Document)

    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
        count_stmt = count_stmt.where(Document.user_id == user_id)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
        count_stmt = count_stmt.where(Document.status == status_filter)
    if doc_type:
        stmt = stmt.where(Document.predicted_doc_type == doc_type)
        count_stmt = count_stmt.where(Document.predicted_doc_type == doc_type)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        search_cond = or_(
            Document.original_filename.ilike(pattern),
            Document.predicted_doc_type.ilike(pattern),
            exists(
                select(OCRResult.id).where(
                    OCRResult.document_id == Document.id,
                    OCRResult.raw_text.ilike(pattern),
                )
            ),
            exists(
                select(ExtractedField.id).where(
                    ExtractedField.document_id == Document.id,
                    or_(
                        ExtractedField.normalized_value.ilike(pattern),
                        ExtractedField.source_text.ilike(pattern),
                    ),
                )
            ),
        )
        stmt = stmt.where(search_cond)
        count_stmt = count_stmt.where(search_cond)

    total = db.scalar(count_stmt) or 0
    offset = (page - 1) * limit
    items = list(
        db.scalars(stmt.order_by(Document.created_at.desc()).offset(offset).limit(limit)).all()
    )
    return items, int(total)


def get_document(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> Document:
    """Fetch a single document with pages or raise NotFoundError."""
    stmt = select(Document).options(selectinload(Document.pages)).where(Document.id == document_id)
    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
    document = db.scalar(stmt)
    if document is None:
        raise NotFoundError(f"Document '{document_id}' not found")
    return document


def get_document_file_bytes(
    *,
    db: Session,
    document_id: uuid.UUID,
    storage: StorageBackend,
    user_id: uuid.UUID | None = None,
) -> tuple[bytes, str, str]:
    """Return raw file bytes, MIME type, and sanitized filename for a document."""
    document = get_document(db=db, document_id=document_id, user_id=user_id)
    content = storage.read_bytes(document.storage_path)
    return content, document.mime_type, document.original_filename


def get_document_page_image_bytes(
    *,
    db: Session,
    document_id: uuid.UUID,
    page_number: int,
    storage: StorageBackend,
    user_id: uuid.UUID | None = None,
    dpi: int = 144,
) -> bytes:
    """Render or return a single document page as PNG bytes for interactive bbox overlay."""
    if page_number < 1:
        raise BadRequestError("page_number must be >= 1")

    document = get_document(db=db, document_id=document_id, user_id=user_id)
    raw_bytes = storage.read_bytes(document.storage_path)

    if document.mime_type == "application/pdf":
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            if page_number > pdf_doc.page_count:
                raise NotFoundError(
                    f"Page {page_number} not found (document has {pdf_doc.page_count} pages)"
                )
            page = pdf_doc.load_page(page_number - 1)
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            return pix.tobytes("png")

    with Image.open(io.BytesIO(raw_bytes)) as img:
        frames = list(ImageSequence.Iterator(img))
        if page_number > len(frames):
            raise NotFoundError(f"Page {page_number} not found (image has {len(frames)} frames)")
        buf = io.BytesIO()
        frames[page_number - 1].convert("RGB").save(buf, format="PNG")
        return buf.getvalue()


def delete_document(
    *,
    db: Session,
    document_id: uuid.UUID,
    storage: StorageBackend,
    user_id: uuid.UUID | None = None,
) -> None:
    """Delete a document record, its rendered pages, and its stored binary file."""
    document = get_document(db=db, document_id=document_id, user_id=user_id)
    storage_key = document.storage_path
    page_keys = [page.image_path for page in document.pages]
    db.delete(document)
    db.commit()
    storage.delete(storage_key)
    for page_key in page_keys:
        storage.delete(page_key)
    logger.info("Document deleted", extra={"document_id": str(document_id)})
