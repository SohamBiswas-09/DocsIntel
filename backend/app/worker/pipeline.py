"""End-to-end document processing pipeline executed by background workers."""

import logging
import time

from sqlalchemy.orm import Session

from app.config.settings import Settings
from app.db.base import utc_now
from app.ml.classification.base import BaseClassifier
from app.ml.ocr.base import OCREngine
from app.models.document import Document, DocumentStatus
from app.models.job import JobStatus, ProcessingJob
from app.services import classification_service, extraction_service, ocr_service
from app.services.storage_service import StorageBackend

logger = logging.getLogger(__name__)


def _update_stage(db: Session, job: ProcessingJob, stage: str) -> None:
    job.current_stage = stage
    db.commit()


def execute_processing_job(
    *,
    db: Session,
    job: ProcessingJob,
    settings: Settings,
    storage: StorageBackend,
    ocr_engine: OCREngine,
    classifier: BaseClassifier,
) -> ProcessingJob:
    """Run OCR -> Classification -> Extraction & Validation with stage tracking and retry logic."""
    start = time.perf_counter()
    job_id = job.id
    doc_id = job.document_id
    current_stage = "ocr"

    try:
        # Stage 1: PDF/Image rendering + CV preprocessing + OCR
        current_stage = "ocr"
        _update_stage(db, job, current_stage)
        ocr_service.run_ocr_for_document(
            db=db,
            document_id=doc_id,
            storage=storage,
            ocr_engine=ocr_engine,
            preprocessing_strategy=settings.preprocessing_strategy,
            max_pages=settings.max_pdf_pages,
        )

        # Stage 2: ML Document Classification
        current_stage = "classification"
        _update_stage(db, job, current_stage)
        classification_service.classify_document(
            db=db,
            document_id=doc_id,
            classifier=classifier,
            confidence_threshold=settings.classifier_confidence_threshold,
        )

        # Stage 3: Document-Specific Information Extraction + Deterministic Validation
        current_stage = "extraction"
        _update_stage(db, job, current_stage)
        extraction_service.extract_document_fields(
            db=db,
            document_id=doc_id,
            settings=settings,
        )

        # Mark completion
        total_ms = int(round((time.perf_counter() - start) * 1000))
        document = db.get(Document, doc_id)
        if document is not None:
            document.status = DocumentStatus.COMPLETED.value
            document.processing_time_ms = total_ms
            document.error_message = None

        job.status = JobStatus.COMPLETED.value
        job.current_stage = "completed"
        job.completed_at = utc_now()
        job.error_type = None
        job.error_message = None
        db.commit()
        db.refresh(job)

        logger.info(
            "Processing job completed",
            extra={
                "job_id": str(job_id),
                "document_id": str(doc_id),
                "processing_time_ms": total_ms,
                "attempts": job.attempts,
            },
        )
        return job

    except Exception as exc:
        db.rollback()
        err_type = type(exc).__name__
        err_msg = str(exc)[:1000]

        # Reload job and document cleanly after rollback
        persisted_job = db.get(ProcessingJob, job_id)
        persisted_doc = db.get(Document, doc_id)
        if persisted_job is not None:
            persisted_job.error_type = err_type
            persisted_job.error_message = err_msg
            persisted_job.current_stage = f"failed_at_{current_stage}"

            if persisted_job.attempts < persisted_job.max_attempts:
                persisted_job.status = JobStatus.QUEUED.value
                if persisted_doc is not None:
                    persisted_doc.status = DocumentStatus.QUEUED.value
                    persisted_doc.error_message = (
                        f"Retrying after attempt {persisted_job.attempts} error ({err_type})"
                    )
                logger.warning(
                    "Processing job failed; re-queued for retry",
                    extra={
                        "job_id": str(job_id),
                        "document_id": str(doc_id),
                        "stage": current_stage,
                        "error_type": err_type,
                        "attempts": persisted_job.attempts,
                        "max_attempts": persisted_job.max_attempts,
                    },
                )
            else:
                persisted_job.status = JobStatus.FAILED.value
                persisted_job.completed_at = utc_now()
                if persisted_doc is not None:
                    persisted_doc.status = DocumentStatus.FAILED.value
                    persisted_doc.error_message = err_msg
                logger.error(
                    "Processing job permanently failed",
                    extra={
                        "job_id": str(job_id),
                        "document_id": str(doc_id),
                        "stage": current_stage,
                        "error_type": err_type,
                        "attempts": persisted_job.attempts,
                    },
                )

            db.commit()
            db.refresh(persisted_job)
            return persisted_job

        raise
