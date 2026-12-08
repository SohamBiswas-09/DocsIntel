"""Job queue and lifecycle service backed by PostgreSQL (SKIP LOCKED)."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.base import utc_now
from app.models.document import Document, DocumentStatus
from app.models.job import JobStatus, ProcessingJob

logger = logging.getLogger(__name__)


def get_job(
    *,
    db: Session,
    job_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> ProcessingJob:
    """Fetch a single processing job by ID, enforcing optional document ownership."""
    stmt = select(ProcessingJob).where(ProcessingJob.id == job_id)
    if user_id is not None:
        stmt = stmt.join(Document).where(Document.user_id == user_id)
    job = db.scalar(stmt)
    if job is None:
        raise NotFoundError(f"Processing job '{job_id}' not found")
    return job


def list_document_jobs(
    *,
    db: Session,
    document_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> list[ProcessingJob]:
    """Return all processing jobs for a document ordered newest-first."""
    doc_stmt = select(Document).where(Document.id == document_id)
    if user_id is not None:
        doc_stmt = doc_stmt.where(Document.user_id == user_id)
    if db.scalar(doc_stmt) is None:
        raise NotFoundError(f"Document '{document_id}' not found")

    stmt = (
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def enqueue_reprocess_job(
    *,
    db: Session,
    document_id: uuid.UUID,
    max_attempts: int = 3,
    user_id: uuid.UUID | None = None,
) -> ProcessingJob:
    """Create a new queued processing job for an existing document."""
    doc_stmt = select(Document).where(Document.id == document_id)
    if user_id is not None:
        doc_stmt = doc_stmt.where(Document.user_id == user_id)
    document = db.scalar(doc_stmt)
    if document is None:
        raise NotFoundError(f"Document '{document_id}' not found")

    active_stmt = select(ProcessingJob).where(
        ProcessingJob.document_id == document_id,
        ProcessingJob.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
    )
    if db.scalar(active_stmt) is not None:
        raise ConflictError(f"Document '{document_id}' already has an active processing job")

    document.status = DocumentStatus.QUEUED.value
    document.error_message = None

    job = ProcessingJob(
        document_id=document_id,
        status=JobStatus.QUEUED.value,
        current_stage="queued",
        max_attempts=max_attempts,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    logger.info(
        "Reprocess job enqueued",
        extra={"document_id": str(document_id), "job_id": str(job.id)},
    )
    return job


def claim_next_queued_job(*, db: Session, worker_id: str) -> ProcessingJob | None:
    """Atomically claim the oldest queued job using SKIP LOCKED on PostgreSQL."""
    stmt = (
        select(ProcessingJob)
        .where(ProcessingJob.status == JobStatus.QUEUED.value)
        .order_by(ProcessingJob.created_at.asc())
        .limit(1)
    )
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.scalar(stmt)
    if job is None:
        return None

    job.status = JobStatus.RUNNING.value
    job.attempts += 1
    job.worker_id = worker_id
    job.started_at = utc_now()
    job.current_stage = "starting"
    job.error_type = None
    job.error_message = None

    document = db.get(Document, job.document_id)
    if document is not None:
        document.status = DocumentStatus.PROCESSING.value
        document.error_message = None

    db.commit()
    db.refresh(job)
    return job


def recover_stale_running_jobs(*, db: Session) -> int:
    """Re-queue or fail jobs orphaned in 'running' state after a worker crash/restart."""
    stale_jobs = list(
        db.scalars(
            select(ProcessingJob).where(ProcessingJob.status == JobStatus.RUNNING.value)
        ).all()
    )
    if not stale_jobs:
        return 0

    for job in stale_jobs:
        doc = db.get(Document, job.document_id)
        if job.attempts < job.max_attempts:
            job.status = JobStatus.QUEUED.value
            job.current_stage = "requeued_after_restart"
            if doc is not None:
                doc.status = DocumentStatus.QUEUED.value
        else:
            job.status = JobStatus.FAILED.value
            job.current_stage = "failed_worker_restart"
            job.error_type = "WorkerRestartError"
            job.error_message = "Worker restarted unexpectedly while processing this document."
            job.completed_at = utc_now()
            if doc is not None:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = job.error_message

    db.commit()
    logger.warning(
        "Recovered stale running jobs on worker startup", extra={"count": len(stale_jobs)}
    )
    return len(stale_jobs)
