"""FastAPI application factory and entrypoint."""

import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.documents import router as documents_router
from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.stats import router as stats_router
from app.config.settings import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.db.session import get_session_factory
from app.ml.classification.factory import get_classifier
from app.ml.ocr.factory import get_ocr_engine
from app.services import job_service
from app.services.storage_service import get_storage_backend
from app.worker.runner import default_worker_id, run_once

logger = logging.getLogger(__name__)


def _start_embedded_worker(cfg: Settings, stop_event: threading.Event) -> threading.Thread:
    """Run the existing ML worker loop on a daemon thread (for single-container PaaS)."""

    def _loop() -> None:
        worker_id = f"embedded-{default_worker_id()}"
        logger.info("Embedded ML worker thread started", extra={"worker_id": worker_id})
        session_factory = get_session_factory()
        with session_factory() as db:
            job_service.recover_stale_running_jobs(db=db)
        storage = get_storage_backend(cfg)
        ocr_engine = get_ocr_engine(cfg.ocr_engine)
        classifier = get_classifier(cfg.classifier_backend, cfg.classifier_artifact_dir)

        while not stop_event.is_set():
            try:
                did_work = run_once(
                    session_factory=session_factory,
                    settings=cfg,
                    storage=storage,
                    ocr_engine=ocr_engine,
                    classifier=classifier,
                    worker_id=worker_id,
                )
            except Exception:
                logger.exception("Embedded worker iteration failed")
                did_work = False

            if not did_work:
                stop_event.wait(cfg.worker_poll_interval_seconds)

        logger.info("Embedded ML worker thread stopped", extra={"worker_id": worker_id})

    thread = threading.Thread(target=_loop, name="docintel-embedded-worker", daemon=True)
    thread.start()
    return thread


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = threading.Event()
        worker_thread: threading.Thread | None = None
        if cfg.enable_embedded_worker:
            worker_thread = _start_embedded_worker(cfg, stop_event)
        try:
            yield
        finally:
            if worker_thread is not None:
                stop_event.set()
                worker_thread.join(timeout=5.0)

    application = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.app_version,
        description="Intelligent Document Classification & Information Extraction Platform",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(application)
    application.include_router(health_router, prefix="/api")
    application.include_router(auth_router, prefix="/api")
    application.include_router(documents_router, prefix="/api")
    application.include_router(jobs_router, prefix="/api")
    application.include_router(stats_router, prefix="/api")

    return application


app = create_app()
