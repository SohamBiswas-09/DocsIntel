"""Standalone background worker entrypoint polling queued document jobs."""

import logging
import os
import signal
import socket
import time

from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.ml.classification.base import BaseClassifier
from app.ml.classification.factory import get_classifier
from app.ml.ocr.base import OCREngine
from app.ml.ocr.factory import get_ocr_engine
from app.services import job_service
from app.services.storage_service import StorageBackend, get_storage_backend
from app.worker.pipeline import execute_processing_job

logger = logging.getLogger(__name__)


def default_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


def run_once(
    *,
    session_factory: sessionmaker[Session],
    settings: Settings,
    storage: StorageBackend,
    ocr_engine: OCREngine,
    classifier: BaseClassifier,
    worker_id: str | None = None,
) -> bool:
    """Claim and execute at most one queued processing job. Returns True if work was done."""
    wid = worker_id or default_worker_id()
    with session_factory() as db:
        job = job_service.claim_next_queued_job(db=db, worker_id=wid)
        if job is None:
            return False

        execute_processing_job(
            db=db,
            job=job,
            settings=settings,
            storage=storage,
            ocr_engine=ocr_engine,
            classifier=classifier,
        )
        return True


def run_worker_loop(settings: Settings | None = None) -> None:
    """Run continuous polling loop with graceful shutdown on SIGINT/SIGTERM."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    stop_requested = False

    def _handle_shutdown(signum: int, _frame) -> None:
        nonlocal stop_requested
        logger.info("Worker shutdown signal received", extra={"signal": signum})
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    worker_id = default_worker_id()
    session_factory = get_session_factory()
    storage = get_storage_backend(cfg)

    logger.info(
        "Starting DocIntel ML worker",
        extra={
            "worker_id": worker_id,
            "ocr_engine": cfg.ocr_engine,
            "classifier_backend": cfg.classifier_backend,
            "poll_interval_seconds": cfg.worker_poll_interval_seconds,
        },
    )

    ocr_engine = get_ocr_engine(cfg.ocr_engine)
    classifier = get_classifier(cfg.classifier_backend, cfg.classifier_artifact_dir)

    while not stop_requested:
        did_work = run_once(
            session_factory=session_factory,
            settings=cfg,
            storage=storage,
            ocr_engine=ocr_engine,
            classifier=classifier,
            worker_id=worker_id,
        )
        if not did_work:
            time.sleep(cfg.worker_poll_interval_seconds)

    logger.info("DocIntel ML worker stopped cleanly", extra={"worker_id": worker_id})


if __name__ == "__main__":
    run_worker_loop()
