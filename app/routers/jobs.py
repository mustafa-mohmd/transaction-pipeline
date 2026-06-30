import csv
import io
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi import status as http_status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_async_session
from app.models.job import Job
from app.models.transaction import Transaction
from app.pipeline.cleaner import REQUIRED_COLUMNS
from app.schemas.job import (
    JobListItem,
    JobResultsResponse,
    JobStatusResponse,
    JobSummaryResponse,
    JobUploadResponse,
)
from app.schemas.transaction import TransactionResponse
from app.worker.tasks import process_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _validate_csv_headers(content: str) -> int:
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="CSV file is empty or missing headers",
        )

    headers = {header.strip() for header in reader.fieldnames}
    missing = [column for column in REQUIRED_COLUMNS if column not in headers]
    if missing:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing required CSV columns: {', '.join(missing)}",
        )

    row_count = sum(1 for _ in reader)
    return row_count


@router.post("/upload", response_model=JobUploadResponse, status_code=http_status.HTTP_202_ACCEPTED)
async def upload_job(
    file: Annotated[UploadFile, File(...)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> JobUploadResponse:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files are accepted",
        )

    raw_bytes = await file.read()
    try:
        csv_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded",
        ) from exc

    row_count_raw = _validate_csv_headers(csv_text)

    job = Job(
        filename=file.filename,
        status="pending",
        row_count_raw=row_count_raw,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    process_job.delay(str(job.id), csv_text)

    return JobUploadResponse(job_id=job.id, status=job.status)


@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_job_status(
    job_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> JobStatusResponse:
    result = await session.execute(
        select(Job).options(selectinload(Job.summary)).where(Job.id == job_id)
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Job not found")

    summary = None
    if job.status == "completed" and job.summary is not None:
        summary = JobSummaryResponse.model_validate(job.summary)

    return JobStatusResponse(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        summary=summary,
    )


@router.get("/{job_id}/results", response_model=JobResultsResponse)
async def get_job_results(
    job_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> JobResultsResponse:
    result = await session.execute(
        select(Job).options(selectinload(Job.summary), selectinload(Job.transactions)).where(Job.id == job_id)
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Job not found")

    if job.status != "completed":
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=f"Job is not completed (current status: {job.status})",
        )

    if job.summary is None:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="Job summary is not available",
        )

    transactions = [TransactionResponse.model_validate(txn) for txn in job.transactions]
    anomalies = [txn for txn in transactions if txn.is_anomaly]

    category_spend: dict[str, float] = {}
    for txn in transactions:
        if txn.amount is None:
            continue
        category = txn.category or "Uncategorised"
        category_spend[category] = category_spend.get(category, 0.0) + float(txn.amount)

    category_spend = {key: round(value, 2) for key, value in category_spend.items()}

    return JobResultsResponse(
        job_id=job.id,
        summary=JobSummaryResponse.model_validate(job.summary),
        transactions=transactions,
        anomalies=anomalies,
        category_spend=category_spend,
    )


@router.get("", response_model=list[JobListItem])
async def list_jobs(
    session: Annotated[AsyncSession, Depends(get_async_session)],
    job_status: Annotated[str | None, Query(alias="status")] = None,
) -> list[JobListItem]:
    if job_status is not None and job_status not in {"pending", "processing", "completed", "failed"}:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid status filter",
        )

    query = select(Job).order_by(Job.created_at.desc())
    if job_status is not None:
        query = query.where(Job.status == job_status)

    result = await session.execute(query)
    jobs = result.scalars().all()

    return [
        JobListItem(
            job_id=job.id,
            status=job.status,
            filename=job.filename,
            row_count_raw=job.row_count_raw,
            created_at=job.created_at,
        )
        for job in jobs
    ]
