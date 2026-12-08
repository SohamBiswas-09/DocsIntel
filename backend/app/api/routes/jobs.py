"""REST API routes for polling asynchronous processing jobs."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.db import get_db
from app.schemas.job import JobResponse
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobResponse)
def get_job_endpoint(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> JobResponse:
    """Retrieve current status, stage, retry attempts, and error info for a job."""
    job = job_service.get_job(db=db, job_id=job_id)
    return JobResponse.model_validate(job)
