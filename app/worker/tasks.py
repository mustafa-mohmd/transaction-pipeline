import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from app.database import SyncSessionLocal
from app.models.job import Job
from app.models.job_summary import JobSummary
from app.models.transaction import Transaction
from app.pipeline.anomaly import detect_anomalies
from app.pipeline.cleaner import clean_csv
from app.pipeline.llm_classifier import classify_transactions
from app.pipeline.llm_summary import generate_summary, summary_to_db_fields
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _parse_date_for_db(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


@celery_app.task(name="process_job", bind=True, max_retries=0)
def process_job(self, job_id: str, csv_text: str) -> None:
    job_uuid = uuid.UUID(job_id)

    try:
        with SyncSessionLocal() as session:
            job = session.get(Job, job_uuid)
            if job is None:
                logger.error("Job %s not found", job_id)
                return

            job.status = "processing"
            session.commit()

        cleaned_rows, row_count_clean = clean_csv(csv_text)
        cleaned_rows = detect_anomalies(cleaned_rows)
        cleaned_rows = classify_transactions(cleaned_rows)
        summary_data = generate_summary(cleaned_rows)
        summary_fields = summary_to_db_fields(summary_data)

        with SyncSessionLocal() as session:
            job = session.get(Job, job_uuid)
            if job is None:
                logger.error("Job %s not found during persist", job_id)
                return

            transaction_rows = []
            for row in cleaned_rows:
                transaction_rows.append(
                    Transaction(
                        job_id=job_uuid,
                        txn_id=row.get("txn_id"),
                        date=_parse_date_for_db(row.get("date")),
                        merchant=row.get("merchant"),
                        amount=Decimal(str(row["amount"])) if row.get("amount") is not None else None,
                        currency=row.get("currency"),
                        status=row.get("status"),
                        category=row.get("category"),
                        account_id=row.get("account_id"),
                        notes=row.get("notes"),
                        is_anomaly=bool(row.get("is_anomaly", False)),
                        anomaly_reason=row.get("anomaly_reason"),
                        llm_category=row.get("llm_category"),
                        llm_raw_response=row.get("llm_raw_response"),
                        llm_failed=bool(row.get("llm_failed", False)),
                    )
                )

            session.add_all(transaction_rows)

            job_summary = JobSummary(
                job_id=job_uuid,
                total_spend_inr=summary_fields["total_spend_inr"],
                total_spend_usd=summary_fields["total_spend_usd"],
                top_merchants=summary_fields["top_merchants"],
                anomaly_count=summary_fields["anomaly_count"],
                narrative=summary_fields["narrative"],
                risk_level=summary_fields["risk_level"],
            )
            session.add(job_summary)

            job.status = "completed"
            job.row_count_clean = row_count_clean
            job.completed_at = datetime.now(timezone.utc)
            session.commit()

    except Exception as exc:
        logger.exception("Job %s failed: %s", job_id, exc)
        try:
            with SyncSessionLocal() as session:
                job = session.get(Job, job_uuid)
                if job is not None:
                    job.status = "failed"
                    job.error_message = str(exc)
                    session.commit()
        except Exception:
            logger.exception("Failed to mark job %s as failed", job_id)
