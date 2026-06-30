import json
import logging

from app.pipeline.gemini_client import call_gemini, strip_json_fences

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {
    "Food",
    "Shopping",
    "Travel",
    "Transport",
    "Utilities",
    "Cash Withdrawal",
    "Entertainment",
    "Other",
}

CLASSIFIER_PROMPT = """You are a financial transaction classifier.
Classify each transaction into exactly one of these categories:
Food, Shopping, Travel, Transport, Utilities, Cash Withdrawal, Entertainment, Other

Return ONLY a JSON array — no markdown, no explanation — in this exact format:
[{{"txn_id": "<id>", "category": "<category>"}}, ...]

Transactions:
{transactions}
"""


def _build_batch_prompt(batch: list[dict]) -> str:
    payload = [
        {
            "txn_id": row.get("txn_id"),
            "merchant": row.get("merchant"),
            "amount": row.get("amount"),
            "currency": row.get("currency"),
            "notes": row.get("notes"),
        }
        for row in batch
    ]
    return CLASSIFIER_PROMPT.format(transactions=json.dumps(payload))


def classify_transactions(rows: list[dict]) -> list[dict]:
    uncategorised = [row for row in rows if row.get("category") == "Uncategorised"]
    if not uncategorised:
        return rows

    for row in rows:
        row.setdefault("llm_failed", False)
        row.setdefault("llm_category", None)
        row.setdefault("llm_raw_response", None)

    for i in range(0, len(uncategorised), 20):
        batch = uncategorised[i : i + 20]
        prompt = _build_batch_prompt(batch)
        raw_text, error = call_gemini(prompt)

        if raw_text is None:
            for row in batch:
                row["llm_failed"] = True
                row["llm_category"] = None
            continue

        for row in batch:
            row["llm_raw_response"] = raw_text

        try:
            parsed = json.loads(strip_json_fences(raw_text))
            if not isinstance(parsed, list):
                raise ValueError("Expected JSON array from classifier")

            by_txn_id = {item.get("txn_id"): item.get("category") for item in parsed}
            for row in batch:
                category = by_txn_id.get(row.get("txn_id"))
                if category and category in VALID_CATEGORIES:
                    row["llm_category"] = category
                    row["category"] = category
                    row["llm_failed"] = False
                else:
                    row["llm_failed"] = True
                    row["llm_category"] = None
        except (json.JSONDecodeError, ValueError) as exc:
            logger.warning("Failed to parse classifier response: %s", exc)
            for row in batch:
                row["llm_failed"] = True
                row["llm_category"] = None

    return rows
