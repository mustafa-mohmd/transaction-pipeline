import json
import logging
from decimal import Decimal
import re

from app.pipeline.gemini_client import call_gemini, strip_json_fences

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = """
You are a financial analyst.

Using the following transaction summary, return ONLY valid JSON.

{{
  "narrative": "<2-3 sentence summary>",
  "risk_level": "low|medium|high"
}}

Summary:
{summary}
"""


def _compute_fallback_summary(rows: list[dict]) -> dict:
    total_inr = sum(
        float(row["amount"])
        for row in rows
        if row.get("amount") is not None and (row.get("currency") or "").upper() == "INR"
    )
    total_usd = sum(
        float(row["amount"])
        for row in rows
        if row.get("amount") is not None and (row.get("currency") or "").upper() == "USD"
    )
    anomaly_count = sum(1 for row in rows if row.get("is_anomaly"))

    merchant_totals: dict[str, float] = {}
    for row in rows:
        merchant = row.get("merchant") or "Unknown"
        amount = row.get("amount")
        if amount is None:
            continue
        merchant_totals[merchant] = merchant_totals.get(merchant, 0.0) + float(amount)

    top_merchants = [
        {"merchant": merchant, "total": total}
        for merchant, total in sorted(merchant_totals.items(), key=lambda item: item[1], reverse=True)[:3]
    ]

    max_amount = max((float(row["amount"]) for row in rows if row.get("amount") is not None), default=0.0)
    if anomaly_count >= 5 or max_amount > 100000:
        risk_level = "high"
    elif anomaly_count >= 2:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "total_spend_inr": round(total_inr, 2),
        "total_spend_usd": round(total_usd, 2),
        "top_merchants": top_merchants,
        "anomaly_count": anomaly_count,
        "narrative": "Automated fallback summary generated without LLM.",
        "risk_level": risk_level,
    }


def generate_summary(rows: list[dict]) -> dict:
    summary = _compute_fallback_summary(rows)

    prompt = SUMMARY_PROMPT.format(
        summary=json.dumps(summary, indent=2)
    )

    raw_text, error = call_gemini(prompt)

    if raw_text is None:
        logger.error("Gemini failed: %s", error)
        return summary

    logger.warning("Gemini response:\n%s", raw_text)

    try:
        clean = strip_json_fences(raw_text)
        parsed = json.loads(clean)

        summary["narrative"] = parsed.get(
            "narrative",
            summary["narrative"],
        )

        summary["risk_level"] = parsed.get(
            "risk_level",
            summary["risk_level"],
        )

    except Exception:
        logger.exception("Unable to parse Gemini response")

    return summary


def summary_to_db_fields(summary: dict) -> dict:
    return {
        "total_spend_inr": Decimal(str(summary.get("total_spend_inr", 0))),
        "total_spend_usd": Decimal(str(summary.get("total_spend_usd", 0))),
        "top_merchants": summary.get("top_merchants"),
        "anomaly_count": summary.get("anomaly_count", 0),
        "narrative": summary.get("narrative"),
        "risk_level": summary.get("risk_level"),
    }