import csv
import io
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    "txn_id",
    "date",
    "merchant",
    "amount",
    "currency",
    "status",
    "category",
    "account_id",
    "notes",
]


def _parse_date(value: str) -> str | None:
    if not value or not value.strip():
        return None

    value = value.strip()

    for fmt in ("%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.strftime("%Y-%m-%d")
        except ValueError:
            continue

    logger.warning("Invalid date value: %s", value)
    return None


def _parse_amount(value: str) -> float | None:
    if value is None:
        return None

    cleaned = str(value).strip()
    if not cleaned:
        return None

    if cleaned.startswith("$"):
        cleaned = cleaned[1:]

    try:
        return float(cleaned)
    except ValueError:
        return None


def _normalize_row(row: dict[str, str]) -> dict:
    normalized = {
        "txn_id": (row.get("txn_id") or "").strip(),
        "date": _parse_date(row.get("date", "")),
        "merchant": (row.get("merchant") or "").strip(),
        "amount": _parse_amount(row.get("amount", "")),
        "currency": (row.get("currency") or "").strip().upper(),
        "status": (row.get("status") or "").strip().upper(),
        "category": (row.get("category") or "").strip(),
        "account_id": (row.get("account_id") or "").strip(),
        "notes": (row.get("notes") or "").strip(),
    }

    if not normalized["category"]:
        normalized["category"] = "Uncategorised"

    if not normalized["txn_id"]:
        normalized["txn_id"] = f"TXN_AUTO_{uuid.uuid4().hex[:8].upper()}"

    return normalized


def _row_fingerprint(row: dict) -> tuple:
    return (
        row.get("txn_id"),
        row.get("date"),
        row.get("merchant"),
        row.get("amount"),
        row.get("currency"),
        row.get("status"),
        row.get("category"),
        row.get("account_id"),
        row.get("notes"),
    )


def clean_csv(csv_text: str) -> tuple[list[dict], int]:
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        return [], 0

    cleaned_rows: list[dict] = []
    seen: set[tuple] = set()

    for raw_row in reader:
        row = _normalize_row(raw_row)
        fingerprint = _row_fingerprint(row)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        cleaned_rows.append(row)

    return cleaned_rows, len(cleaned_rows)
