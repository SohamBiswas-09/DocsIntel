"""REST API routes for document upload, listing, retrieval, file download, and deletion."""

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.db import get_db
from app.config.settings import Settings, get_settings
from app.schemas.common import PaginatedResponse
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services import document_service
from app.services.storage_service import StorageBackend, get_storage_backend

router = APIRouter(prefix="/documents", tags=["documents"])


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    """Dependency providing the configured document storage backend."""
    return get_storage_backend(settings)


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document_endpoint(
    file: UploadFile = File(...),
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
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentResponse]:
    """List uploaded documents with pagination and optional status/type filtering."""
    items, total = document_service.list_documents(
        db=db,
        status_filter=status_filter,
        doc_type=doc_type,
        page=page,
        limit=limit,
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
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Retrieve metadata and page summary for a single document."""
    document = document_service.get_document(db=db, document_id=document_id)
    return DocumentDetailResponse.model_validate(document)


@router.get("/{document_id}/file")
def get_document_file_endpoint(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Stream the original uploaded document binary."""
    content, mime_type, filename = document_service.get_document_file_bytes(
        db=db,
        document_id=document_id,
        storage=storage,
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document_endpoint(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    """Delete a document, its child records, and its stored file."""
    document_service.delete_document(db=db, document_id=document_id, storage=storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
