from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class JobUploadResponse(BaseModel):
    job_id: UUID
    status: str


class JobSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_id: UUID
    total_spend_inr: Decimal | None = None
    total_spend_usd: Decimal | None = None
    top_merchants: list | dict | None = None
    anomaly_count: int | None = None
    narrative: str | None = None
    risk_level: str | None = None


class JobStatusResponse(BaseModel):
    job_id: UUID
    status: str
    filename: str
    row_count_raw: int | None = None
    row_count_clean: int | None = None
    created_at: datetime
    completed_at: datetime | None = None
    error_message: str | None = None
    summary: JobSummaryResponse | None = None


class JobListItem(BaseModel):
    job_id: UUID
    status: str
    filename: str
    row_count_raw: int | None = None
    created_at: datetime


class JobResultsResponse(BaseModel):
    job_id: UUID
    summary: JobSummaryResponse
    transactions: list["TransactionResponse"]
    anomalies: list["TransactionResponse"]
    category_spend: dict[str, float]


from app.schemas.transaction import TransactionResponse  # noqa: E402

JobResultsResponse.model_rebuild()
