from statistics import median

DOMESTIC_ONLY_MERCHANTS = {
    "swiggy",
    "ola",
    "irctc",
    "zomato",
    "jio recharge",
    "bookmyshow",
    "hdfc atm",
    "makemytrip",
}


def _append_reason(row: dict, reason: str) -> None:
    existing = row.get("anomaly_reason")
    if existing:
        if reason not in existing.split("; "):
            row["anomaly_reason"] = f"{existing}; {reason}"
    else:
        row["anomaly_reason"] = reason
    row["is_anomaly"] = True


def _flag_statistical_outliers(rows: list[dict]) -> None:
    by_account: dict[str, list[dict]] = {}
    for row in rows:
        account_id = row.get("account_id") or ""
        by_account.setdefault(account_id, []).append(row)

    for account_rows in by_account.values():
        amounts = [r["amount"] for r in account_rows if r.get("amount") is not None]
        if not amounts:
            continue

        account_median = median(amounts)
        if account_median <= 0:
            continue

        threshold = 3 * account_median
        for row in account_rows:
            amount = row.get("amount")
            if amount is not None and amount > threshold:
                _append_reason(row, "Amount exceeds 3x account median")


def _flag_currency_merchant_mismatch(rows: list[dict]) -> None:
    for row in rows:
        currency = (row.get("currency") or "").upper()
        merchant = (row.get("merchant") or "").lower()
        if currency == "USD" and merchant in DOMESTIC_ONLY_MERCHANTS:
            _append_reason(row, "USD transaction at domestic-only merchant")


def detect_anomalies(rows: list[dict]) -> list[dict]:
    for row in rows:
        row["is_anomaly"] = False
        row["anomaly_reason"] = None

    _flag_statistical_outliers(rows)
    _flag_currency_merchant_mismatch(rows)
    return rows
