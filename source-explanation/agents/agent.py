import json
import re
import time
from openai import AzureOpenAI
from agents.config import get_azure_client_config

CONFIDENCE_THRESHOLD = 0.9
MAX_RETRIES = 3
RETRY_DELAY = 5

SYSTEM_PROMPT = """
You are a data analyst and data dictionary expert.
Your job is to analyze column names from Excel sheets and provide:
1. A clear, human-readable meaning/description for each column.
2. A confidence score between 0.0 and 1.0 indicating how certain you are about the meaning.

Rules:
- Base your analysis on the column name itself, common data patterns, and domain knowledge.
- Be concise but informative in your descriptions (1-2 sentences max).
- If a column name is ambiguous or unclear, give a lower confidence score (below 0.9).
- Always respond ONLY with a valid JSON array. No explanation text, no markdown fences.

Response format:
[
  {
    "column": "column_name_here",
    "meaning": "Description of what this column represents in maximum 3 lines.",
    "confidence": 0.95
  }
]
"""


def analyze_columns_with_agent(sheet_name: str, columns: list[str]) -> tuple[dict, dict]:
    """
    Calls Azure OpenAI directly to analyze column names.
    Returns (confirmed, needs_review) dicts.
    """
    cfg = get_azure_client_config()

    client = AzureOpenAI(
        api_key=cfg["api_key"],
        azure_endpoint=cfg["endpoint"],
        api_version=cfg["api_version"],
    )

    prompt = f"""Analyze the following column names from an Excel sheet named "{sheet_name}".
Columns: {json.dumps(columns)}

Return ONLY a raw JSON array (no markdown, no explanation) with the meaning and confidence for each column."""

    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=cfg["deployment_name"],
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.2,
                timeout=600,
            )

            raw = response.choices[0].message.content or ""
            print(f"[INFO] Sheet '{sheet_name}' — raw response: {raw[:200]}")
            return _parse_and_split(raw, columns)

        except Exception as e:
            last_error = str(e)
            print(f"[WARN] Attempt {attempt}/{MAX_RETRIES} failed for sheet '{sheet_name}': {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)

    # All retries exhausted
    print(f"[ERROR] All {MAX_RETRIES} attempts failed for sheet '{sheet_name}': {last_error}")
    needs_review = {
        col: {
            "meaning": "Could not be determined — API call failed after retries.",
            "confidence": 0.0,
            "note": f"Error: {last_error}. Please review manually.",
        }
        for col in columns
    }
    return {}, needs_review


def _parse_and_split(raw_response: str, original_columns: list[str]) -> tuple[dict, dict]:
    """
    Parses the LLM JSON response and splits into confirmed vs needs_review.
    """
    confirmed = {}
    needs_review = {}

    try:
        # Strip markdown fences if model adds them anyway
        clean = re.sub(r"```(?:json)?", "", raw_response).replace("```", "").strip()

        # Pull out just the JSON array
        match = re.search(r"\[.*\]", clean, re.DOTALL)
        if match:
            clean = match.group(0)

        parsed = json.loads(clean)

        for item in parsed:
            col      = item.get("column", "")
            meaning  = item.get("meaning", "No description provided.")
            confidence = float(item.get("confidence", 0.0))

            if confidence >= CONFIDENCE_THRESHOLD:
                confirmed[col] = {
                    "meaning": meaning,
                    "confidence": round(confidence, 2),
                }
            else:
                needs_review[col] = {
                    "meaning": meaning,
                    "confidence": round(confidence, 2),
                    "note": "Confidence below threshold — please review this column manually.",
                }

    except (json.JSONDecodeError, ValueError, TypeError) as e:
        for col in original_columns:
            needs_review[col] = {
                "meaning": "Could not be determined automatically.",
                "confidence": 0.0,
                "note": f"Parse error — please review manually. ({str(e)})",
            }

    return confirmed, needs_review


def describe_table(sheet_name: str, columns: list[str]) -> str:
    """
    Calls Azure OpenAI to generate a one-paragraph description of what
    the table/sheet is about, based on its name and column names.
    """
    cfg = get_azure_client_config()

    client = AzureOpenAI(
        api_key=cfg["api_key"],
        azure_endpoint=cfg["endpoint"],
        api_version=cfg["api_version"],
    )

    prompt = f"""You are given the name of an Excel sheet and its column names.
Write a concise 2-3 sentence description of what this table is about and what kind of data it stores.
Do not use bullet points. Just plain paragraph text.

Sheet name: {sheet_name}
Columns: {json.dumps(columns)}"""

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=cfg["deployment_name"],
                messages=[
                    {"role": "system", "content": "You are a data analyst who describes database tables clearly and concisely."},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.3,
                timeout=600,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[WARN] describe_table attempt {attempt}/{MAX_RETRIES} failed: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)

    return "Table description could not be generated automatically."