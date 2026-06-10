import os
import json


def save_json(data: dict, output_folder: str, filename: str) -> str:
    os.makedirs(output_folder, exist_ok=True)
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return filepath