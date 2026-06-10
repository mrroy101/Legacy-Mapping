import os
import json


def save_json(data: dict, output_folder: str, filename: str) -> str:
    """
    Saves a dict as a JSON file and returns the file path.
    """
    os.makedirs(output_folder, exist_ok=True)
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return filepath


def get_output_folder(base_output: str, excel_filename: str, sheet_name: str) -> str:
    """
    Constructs a clean output folder path:
    base_output / excel_name / sheet_name /
    """
    safe_excel = sanitize_name(os.path.splitext(excel_filename)[0])
    safe_sheet = sanitize_name(sheet_name)
    return os.path.join(base_output, safe_excel, safe_sheet)


def sanitize_name(name: str) -> str:
    """Removes characters unsafe for folder/file names."""
    return "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in name).strip()