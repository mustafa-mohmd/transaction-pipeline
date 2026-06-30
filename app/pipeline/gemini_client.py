import json
import logging
import re
import time

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.5-flash:generateContent"
)


def strip_json_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def call_gemini(prompt: str, max_retries: int = 3) -> tuple[str | None, str | None]:
    if not settings.gemini_api_key:
        logger.error("GEMINI_API_KEY is not configured")
        return None, None

    url = f"{GEMINI_URL}?key={settings.gemini_api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
    }

    last_error: str | None = None
    for attempt in range(max_retries):
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return text, None
        except Exception as exc:
            last_error = str(exc)
            logger.warning("Gemini API attempt %s failed: %s", attempt + 1, exc)
            if attempt < max_retries - 1:
                time.sleep(2**attempt)

    return None, last_error
