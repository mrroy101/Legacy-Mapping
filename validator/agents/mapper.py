import json
import re
import time
from openai import AzureOpenAI
from agents.config import get_azure_client_config

CONFIDENCE_THRESHOLD = 0.7
MAX_RETRIES = 3
RETRY_DELAY = 5

SYSTEM_PROMPT = """
You are a data migration expert specializing in field mapping between source and target systems.

Given a target column (with its meaning) and a list of source columns (with their meanings),
your job is to score each source column on how well it matches the target column.

Rules:
- Score each source column with a confidence between 0.0 and 1.0 based on semantic similarity.
- A score of 0.0 means no relation at all.
- A score of 1.0 means an exact or near-exact match.
- Always respond ONLY with a valid JSON array. No explanation, no markdown fences.

Response format:
[
  {
    "source_column": "column_name",
    "confidence": 0.95,
    "reasoning": "One sentence explaining the match score."
  }
]
"""


def map_target_to_sources(
    target_col: str,
    target_meaning: str,
    source_columns: dict
) -> list[dict]:
    """
    For a single target column, scores all source columns by relevance.
    source_columns: { col_name: { meaning, confidence, source_excel, source_sheet } }
    Returns a list of scored source columns.
    """
    cfg = get_azure_client_config()

    client = AzureOpenAI(
        api_key=cfg["api_key"],
        azure_endpoint=cfg["endpoint"],
        api_version=cfg["api_version"],
    )

    # Build source list for prompt — send in batches of 50 to avoid token limits
    source_list = [
        {
            "source_column": col,
            "meaning": info.get("meaning", ""),
            "source_excel": info.get("source_excel", ""),
            "source_sheet": info.get("source_sheet", ""),
        }
        for col, info in source_columns.items()
    ]

    prompt = f"""Target column: "{target_col}"
Target meaning: "{target_meaning}"

Source columns:
{json.dumps(source_list, indent=2)}

Score each source column by how well it matches the target column.
Return ONLY a raw JSON array with no markdown or extra text."""

    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=cfg["deployment_name"],
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.1,
                timeout=600,
            )

            raw = response.choices[0].message.content or ""
            print(f"[INFO] Target '{target_col}' → raw: {raw[:150]}")
            return _parse_scores(raw, target_col, target_meaning, source_columns)

        except Exception as e:
            last_error = str(e)
            print(f"[WARN] Attempt {attempt}/{MAX_RETRIES} failed for '{target_col}': {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)

    # All retries failed
    return [{
        "source_column":  col,
        "source_meaning": info.get("meaning", ""),
        "source_excel":   info.get("source_excel", ""),
        "source_sheet":   info.get("source_sheet", ""),
        "confidence":     0.0,
        "reasoning":      f"API call failed: {last_error}",
        "status":         "error",
    } for col, info in source_columns.items()]


def _parse_scores(
    raw: str,
    target_col: str,
    target_meaning: str,
    source_columns: dict
) -> list[dict]:
    """Parses the LLM response and returns scored source columns."""
    try:
        clean = re.sub(r"```(?:json)?", "", raw).replace("```", "").strip()
        match = re.search(r"\[.*\]", clean, re.DOTALL)
        if match:
            clean = match.group(0)

        parsed = json.loads(clean)

        results = []
        for item in parsed:
            col        = item.get("source_column", "")
            confidence = float(item.get("confidence", 0.0))
            reasoning  = item.get("reasoning", "")

            # Look up original source info
            src_info = source_columns.get(col, {})

            if confidence >= CONFIDENCE_THRESHOLD:
                status = "mapped"
            elif confidence > 0.0:
                status = "needs_review"
            else:
                status = "unmapped"

            results.append({
                "source_column":  col,
                "source_meaning": src_info.get("meaning", ""),
                "source_excel":   src_info.get("source_excel", ""),
                "source_sheet":   src_info.get("source_sheet", ""),
                "confidence":     round(confidence, 2),
                "reasoning":      reasoning,
                "status":         status,
            })

        # Sort by confidence descending
        results.sort(key=lambda x: x["confidence"], reverse=True)
        return results

    except (json.JSONDecodeError, ValueError, TypeError) as e:
        return [{
            "source_column":  col,
            "source_meaning": info.get("meaning", ""),
            "source_excel":   info.get("source_excel", ""),
            "source_sheet":   info.get("source_sheet", ""),
            "confidence":     0.0,
            "reasoning":      f"Parse error: {str(e)}",
            "status":         "error",
        } for col, info in source_columns.items()]