"""REST API routes for document upload, listing, pipeline execution, export, and deletion."""

import json
import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.db import get_db
from app.config.settings import Settings, get_settings
from app.core.rate_limit import rate_limit
from app.ml.classification.base import BaseClassifier
from app.ml.classification.factory import get_classifier
from app.ml.ocr.base import OCREngine
from app.ml.ocr.factory import get_ocr_engine
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.schemas.job import JobResponse
from app.schemas.results import (
    ClassificationResultResponse,
    DocumentExtractionResponse,
    DocumentOCRResponse,
    ExtractedFieldResponse,
    OCRResultResponse,
)
from app.services import (
    classification_service,
    document_service,
    export_service,
    extraction_service,
    job_service,
    ocr_service,
)
from app.services.storage_service import StorageBackend, get_storage_backend

router = APIRouter(prefix="/documents", tags=["documents"])


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    """Dependency providing the configured document storage backend."""
    return get_storage_backend(settings)


def get_ocr(settings: Settings = Depends(get_settings)) -> OCREngine:
    """Dependency providing the configured OCR engine."""
    return get_ocr_engine(settings.ocr_engine)


def get_document_classifier(settings: Settings = Depends(get_settings)) -> BaseClassifier:
    """Dependency providing the configured ML document classifier."""
    return get_classifier(settings.classifier_backend, settings.classifier_artifact_dir)


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("document_upload", max_requests=30, window_seconds=60))],
)
async def upload_document_endpoint(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> DocumentUploadResponse:
    """Upload and validate a document, persist it safely, and enqueue a processing job."""
    document, job = await document_service.upload_document(
        db=db,
        upload=file,
        settings=settings,
        storage=storage,
        user_id=current_user.id,
    )
    return DocumentUploadResponse(
        document=DocumentResponse.model_validate(document),
        job_id=job.id,
        status=job.status,
    )


@router.get("", response_model=PaginatedResponse[DocumentResponse])
def list_documents_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    doc_type: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentResponse]:
    """List the authenticated user's documents with pagination, filters, and search."""
    items, total = document_service.list_documents(
        db=db,
        status_filter=status_filter,
        doc_type=doc_type,
        query=q,
        page=page,
        limit=limit,
        user_id=current_user.id,
    )
    return PaginatedResponse[DocumentResponse](
        items=[DocumentResponse.model_validate(doc) for doc in items],
        total=total,
        page=page,
        limit=limit,
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Retrieve metadata and page summary for a single owned document."""
    document = document_service.get_document(
        db=db, document_id=document_id, user_id=current_user.id
    )
    return DocumentDetailResponse.model_validate(document)


@router.get("/{document_id}/file")
def get_document_file_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Stream the original uploaded binary for an owned document."""
    content, mime_type, filename = document_service.get_document_file_bytes(
        db=db,
        document_id=document_id,
        storage=storage,
        user_id=current_user.id,
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/{document_id}/pages/{page_number}/image")
def get_document_page_image_endpoint(
    document_id: uuid.UUID,
    page_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Stream a single document page rendered as PNG for interactive bounding-box overlay."""
    png_bytes = document_service.get_document_page_image_bytes(
        db=db,
        document_id=document_id,
        page_number=page_number,
        storage=storage,
        user_id=current_user.id,
    )
    return Response(content=png_bytes, media_type="image/png")


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Delete an owned document, its child records, and its stored files."""
    document_service.delete_document(
        db=db, document_id=document_id, storage=storage, user_id=current_user.id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _format_ocr_response(document_id: uuid.UUID, rows) -> DocumentOCRResponse:
    page_dtos: list[OCRResultResponse] = []
    confidences: list[float] = []
    texts: list[str] = []

    for row in rows:
        dto = OCRResultResponse.model_validate(row)
        dto.page_number = row.page.page_number if row.page is not None else None
        page_dtos.append(dto)
        if row.avg_confidence is not None:
            confidences.append(row.avg_confidence)
        if row.raw_text:
            texts.append(row.raw_text)

    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
    return DocumentOCRResponse(
        document_id=document_id,
        page_count=len(page_dtos),
        avg_confidence=avg_conf,
        full_text="\n\n".join(texts),
        pages=page_dtos,
    )


@router.post("/{document_id}/ocr", response_model=DocumentOCRResponse)
def run_document_ocr_endpoint(
    document_id: uuid.UUID,
    strategy: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    ocr_engine: OCREngine = Depends(get_ocr),
) -> DocumentOCRResponse:
    """Run OCR on an owned document and persist structured results."""
    chosen_strategy = strategy or settings.preprocessing_strategy
    rows = ocr_service.run_ocr_for_document(
        db=db,
        document_id=document_id,
        storage=storage,
        ocr_engine=ocr_engine,
        preprocessing_strategy=chosen_strategy,
        max_pages=settings.max_pdf_pages,
        user_id=current_user.id,
    )
    return _format_ocr_response(document_id, rows)


@router.get("/{document_id}/ocr", response_model=DocumentOCRResponse)
def get_document_ocr_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOCRResponse:
    """Retrieve stored structured OCR results for an owned document."""
    rows = ocr_service.get_document_ocr_results(
        db=db, document_id=document_id, user_id=current_user.id
    )
    return _format_ocr_response(document_id, rows)


@router.post("/{document_id}/classification", response_model=ClassificationResultResponse)
def classify_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    classifier: BaseClassifier = Depends(get_document_classifier),
) -> ClassificationResultResponse:
    """Run ML document classification on stored OCR text for an owned document."""
    result = classification_service.classify_document(
        db=db,
        document_id=document_id,
        classifier=classifier,
        confidence_threshold=settings.classifier_confidence_threshold,
        user_id=current_user.id,
    )
    return ClassificationResultResponse.model_validate(result)


@router.get("/{document_id}/classification", response_model=ClassificationResultResponse)
def get_document_classification_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClassificationResultResponse:
    """Retrieve the latest ML classification result for an owned document."""
    result = classification_service.get_document_classification(
        db=db, document_id=document_id, user_id=current_user.id
    )
    return ClassificationResultResponse.model_validate(result)


def _format_extraction_response(document, rows, missing_required) -> DocumentExtractionResponse:
    field_dtos = [ExtractedFieldResponse.model_validate(row) for row in rows]
    valid_count = sum(1 for f in field_dtos if f.is_valid)
    return DocumentExtractionResponse(
        document_id=document.id,
        document_type=document.predicted_doc_type,
        field_count=len(field_dtos),
        valid_field_count=valid_count,
        missing_required_fields=missing_required,
        fields=field_dtos,
    )


@router.post("/{document_id}/extraction", response_model=DocumentExtractionResponse)
def extract_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentExtractionResponse:
    """Run document-specific information extraction and validation."""
    document, rows, missing_required = extraction_service.extract_document_fields(
        db=db,
        document_id=document_id,
        settings=settings,
        user_id=current_user.id,
    )
    return _format_extraction_response(document, rows, missing_required)


@router.get("/{document_id}/extraction", response_model=DocumentExtractionResponse)
def get_document_extraction_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentExtractionResponse:
    """Retrieve stored extracted fields and validation metadata for an owned document."""
    document, rows, missing_required = extraction_service.get_document_extraction(
        db=db,
        document_id=document_id,
        user_id=current_user.id,
    )
    return _format_extraction_response(document, rows, missing_required)


@router.post(
    "/{document_id}/reprocess",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JobResponse:
    """Enqueue a new background processing job for an owned document."""
    job = job_service.enqueue_reprocess_job(
        db=db,
        document_id=document_id,
        max_attempts=settings.worker_max_attempts,
        user_id=current_user.id,
    )
    return JobResponse.model_validate(job)


@router.get("/{document_id}/jobs", response_model=list[JobResponse])
def list_document_jobs_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    """List processing job history for an owned document ordered newest-first."""
    jobs = job_service.list_document_jobs(db=db, document_id=document_id, user_id=current_user.id)
    return [JobResponse.model_validate(j) for j in jobs]


@router.get("/{document_id}/export/json")
def export_document_json_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export extracted document fields as a downloadable JSON file."""
    payload, filename = export_service.build_json_export(
        db=db, document_id=document_id, user_id=current_user.id
    )
    return Response(
        content=json.dumps(payload, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{document_id}/export/csv")
def export_document_csv_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export extracted document fields as a downloadable CSV file."""
    csv_text, filename = export_service.build_csv_export(
        db=db, document_id=document_id, user_id=current_user.id
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
