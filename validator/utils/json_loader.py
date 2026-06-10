import os
import json


def load_all_mappings(output_folder: str) -> dict:
    """
    Walks the output folder and loads all *_column_meanings.json files.
    Returns:
    {
        "ExcelName": {
            "SheetName": {
                "col_name": { "meaning": ..., "confidence": ... },
                ...
            }
        }
    }
    """
    result = {}

    if not os.path.isdir(output_folder):
        return result

    for excel_name in os.listdir(output_folder):
        excel_path = os.path.join(output_folder, excel_name)
        if not os.path.isdir(excel_path):
            continue

        result[excel_name] = {}

        for sheet_name in os.listdir(excel_path):
            sheet_path = os.path.join(excel_path, sheet_name)
            if not os.path.isdir(sheet_path):
                continue

            for fname in os.listdir(sheet_path):
                if fname.endswith("_column_meanings.json"):
                    fpath = os.path.join(sheet_path, fname)
                    try:
                        with open(fpath, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        result[excel_name][sheet_name] = data
                    except Exception as e:
                        print(f"[ERROR] Could not load {fpath}: {e}")

    return result


def flatten_columns(mappings: dict) -> dict:
    """
    Flattens all columns from all excels/sheets into a single dict.
    { col_name: { meaning, confidence, source_excel, source_sheet } }
    Used to build the full target column pool.
    """
    flat = {}
    for excel_name, sheets in mappings.items():
        for sheet_name, columns in sheets.items():
            for col, info in columns.items():
                flat[col] = {
                    **info,
                    "source_excel": excel_name,
                    "source_sheet": sheet_name,
                }
    return flat