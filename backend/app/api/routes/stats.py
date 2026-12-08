"""Dashboard KPI summary statistics endpoint scoped to the authenticated user."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.db import get_db
from app.models.document import Document, DocumentStatus
from app.models.user import User

router = APIRouter(prefix="/stats", tags=["stats"])


class DashboardStatsResponse(BaseModel):
    total_documents: int
    processed_documents: int
    processing_documents: int
    failed_documents: int
    avg_processing_time_ms: float | None = None
    by_document_type: dict[str, int]


@router.get("/summary", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    """Return aggregate processing KPIs and class distribution for the current user."""
    owner_filter = Document.user_id == current_user.id

    total = int(db.scalar(select(func.count()).select_from(Document).where(owner_filter)) or 0)
    processed = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(owner_filter, Document.status == DocumentStatus.COMPLETED.value)
        )
        or 0
    )
    processing = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                owner_filter,
                Document.status.in_(
                    [
                        DocumentStatus.UPLOADED.value,
                        DocumentStatus.QUEUED.value,
                        DocumentStatus.PROCESSING.value,
                    ]
                ),
            )
        )
        or 0
    )
    failed = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(owner_filter, Document.status == DocumentStatus.FAILED.value)
        )
        or 0
    )
    avg_time = db.scalar(
        select(func.avg(Document.processing_time_ms)).where(
            owner_filter, Document.processing_time_ms.is_not(None)
        )
    )

    type_rows = db.execute(
        select(Document.predicted_doc_type, func.count())
        .where(owner_filter, Document.predicted_doc_type.is_not(None))
        .group_by(Document.predicted_doc_type)
    ).all()
    by_doc_type = {str(doc_type): int(count) for doc_type, count in type_rows}

    return DashboardStatsResponse(
        total_documents=total,
        processed_documents=processed,
        processing_documents=processing,
        failed_documents=failed,
        avg_processing_time_ms=round(float(avg_time), 1) if avg_time is not None else None,
        by_document_type=by_doc_type,
    )
