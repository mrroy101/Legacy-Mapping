import os
import pandas as pd


def get_all_excel_files(folder_path: str) -> list[str]:
    supported = (".xlsx", ".xls", ".xlsm", ".csv")
    files = []
    for fname in os.listdir(folder_path):
        if fname.lower().endswith(supported) and not fname.startswith("~$"):
            files.append(os.path.join(folder_path, fname))
    return sorted(files)


def get_sheets_and_columns(file_path: str) -> dict[str, list[str]]:
    result = {}
    try:
        if file_path.lower().endswith(".csv"):
            df = pd.read_csv(file_path, nrows=5)
            columns = [str(col).strip() for col in df.columns if str(col).strip()]
            sheet_name = os.path.splitext(os.path.basename(file_path))[0]
            if columns:
                result[sheet_name] = columns
        else:
            xl = pd.ExcelFile(file_path, engine="openpyxl")
            for sheet in xl.sheet_names:
                df = xl.parse(sheet, nrows=5)
                columns = [str(col).strip() for col in df.columns if str(col).strip()]
                if columns:
                    result[sheet] = columns
    except Exception as e:
        print(f"[ERROR] Could not read {file_path}: {e}")
    return result