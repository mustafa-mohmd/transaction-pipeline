import csv
import io

import pytest

from app.pipeline.anomaly import detect_anomalies
from app.pipeline.cleaner import clean_csv


def _make_csv(rows: list[dict[str, str]]) -> str:
    fieldnames = [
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
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def test_date_normalisation():
    csv_text = _make_csv(
        [
            {
                "txn_id": "TXN1",
                "date": "04-09-2024",
                "merchant": "Flipkart",
                "amount": "100.00",
                "currency": "INR",
                "status": "SUCCESS",
                "category": "Shopping",
                "account_id": "ACC001",
                "notes": "",
            },
            {
                "txn_id": "TXN2",
                "date": "2024/02/05",
                "merchant": "Swiggy",
                "amount": "200.00",
                "currency": "INR",
                "status": "SUCCESS",
                "category": "Food",
                "account_id": "ACC001",
                "notes": "",
            },
        ]
    )

    cleaned_rows, _ = clean_csv(csv_text)
    assert cleaned_rows[0]["date"] == "2024-09-04"
    assert cleaned_rows[1]["date"] == "2024-02-05"


def test_dollar_prefix_stripped():
    csv_text = _make_csv(
        [
            {
                "txn_id": "TXN1",
                "date": "2024-02-05",
                "merchant": "Swiggy",
                "amount": "$12092.64",
                "currency": "INR",
                "status": "SUCCESS",
                "category": "Food",
                "account_id": "ACC001",
                "notes": "",
            }
        ]
    )

    cleaned_rows, _ = clean_csv(csv_text)
    assert cleaned_rows[0]["amount"] == pytest.approx(12092.64)


def test_currency_uppercased():
    csv_text = _make_csv(
        [
            {
                "txn_id": "TXN1",
                "date": "2024-02-05",
                "merchant": "Ola",
                "amount": "100.00",
                "currency": "inr",
                "status": "success",
                "category": "Transport",
                "account_id": "ACC001",
                "notes": "",
            }
        ]
    )

    cleaned_rows, _ = clean_csv(csv_text)
    assert cleaned_rows[0]["currency"] == "INR"
    assert cleaned_rows[0]["status"] == "SUCCESS"


def test_duplicate_removal():
    row = {
        "txn_id": "TXN1009",
        "date": "11-03-2024",
        "merchant": "MakeMyTrip",
        "amount": "7428.06",
        "currency": "USD",
        "status": "success",
        "category": "Travel",
        "account_id": "ACC004",
        "notes": "SUSPICIOUS",
    }
    csv_text = _make_csv([row, row])

    cleaned_rows, row_count_clean = clean_csv(csv_text)
    assert row_count_clean == 1
    assert len(cleaned_rows) == 1


def test_blank_txn_id_filled():
    csv_text = _make_csv(
        [
            {
                "txn_id": "",
                "date": "2024-02-05",
                "merchant": "Amazon",
                "amount": "100.00",
                "currency": "INR",
                "status": "SUCCESS",
                "category": "Shopping",
                "account_id": "ACC001",
                "notes": "",
            }
        ]
    )

    cleaned_rows, _ = clean_csv(csv_text)
    assert cleaned_rows[0]["txn_id"].startswith("TXN_AUTO_")


def test_statistical_outlier_flagged():
    rows = [
        {
            "txn_id": "TXN1",
            "date": "2024-01-01",
            "merchant": "Amazon",
            "amount": 1000.0,
            "currency": "INR",
            "status": "SUCCESS",
            "category": "Shopping",
            "account_id": "ACC001",
            "notes": "",
        },
        {
            "txn_id": "TXN2",
            "date": "2024-01-02",
            "merchant": "Amazon",
            "amount": 1100.0,
            "currency": "INR",
            "status": "SUCCESS",
            "category": "Shopping",
            "account_id": "ACC001",
            "notes": "",
        },
        {
            "txn_id": "TXN3",
            "date": "2024-01-03",
            "merchant": "Amazon",
            "amount": 9000.0,
            "currency": "INR",
            "status": "SUCCESS",
            "category": "Shopping",
            "account_id": "ACC001",
            "notes": "",
        },
    ]

    result = detect_anomalies(rows)
    outlier = next(row for row in result if row["txn_id"] == "TXN3")
    assert outlier["is_anomaly"] is True
    assert "Amount exceeds 3x account median" in outlier["anomaly_reason"]


def test_usd_domestic_merchant_flagged():
    rows = [
        {
            "txn_id": "TXN1",
            "date": "2024-01-01",
            "merchant": "Swiggy",
            "amount": 100.0,
            "currency": "USD",
            "status": "SUCCESS",
            "category": "Food",
            "account_id": "ACC001",
            "notes": "",
        }
    ]

    result = detect_anomalies(rows)
    assert result[0]["is_anomaly"] is True
    assert result[0]["anomaly_reason"] == "USD transaction at domestic-only merchant"


def test_non_anomaly_not_flagged():
    rows = [
        {
            "txn_id": "TXN1",
            "date": "2024-01-01",
            "merchant": "Amazon",
            "amount": 1000.0,
            "currency": "INR",
            "status": "SUCCESS",
            "category": "Shopping",
            "account_id": "ACC001",
            "notes": "",
        }
    ]

    result = detect_anomalies(rows)
    assert result[0]["is_anomaly"] is False
    assert result[0]["anomaly_reason"] is None
