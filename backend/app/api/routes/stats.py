"""Dashboard KPI summary statistics endpoint."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.db import get_db
from app.models.document import Document, DocumentStatus

router = APIRouter(prefix="/stats", tags=["stats"])


class DashboardStatsResponse(BaseModel):
    total_documents: int
    processed_documents: int
    processing_documents: int
    failed_documents: int
    avg_processing_time_ms: float | None = None
    by_document_type: dict[str, int]


@router.get("/summary", response_model=DashboardStatsResponse)
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsResponse:
    """Return aggregate processing KPIs and class distribution for the dashboard."""
    total = int(db.scalar(select(func.count()).select_from(Document)) or 0)
    processed = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.status == DocumentStatus.COMPLETED.value)
        )
        or 0
    )
    processing = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.status.in_(
                    [
                        DocumentStatus.UPLOADED.value,
                        DocumentStatus.QUEUED.value,
                        DocumentStatus.PROCESSING.value,
                    ]
                )
            )
        )
        or 0
    )
    failed = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.status == DocumentStatus.FAILED.value)
        )
        or 0
    )
    avg_time = db.scalar(
        select(func.avg(Document.processing_time_ms)).where(
            Document.processing_time_ms.is_not(None)
        )
    )

    type_rows = db.execute(
        select(Document.predicted_doc_type, func.count())
        .where(Document.predicted_doc_type.is_not(None))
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
