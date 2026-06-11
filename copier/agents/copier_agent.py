import os
import json
import pandas as pd


class CopierAgent:
    """
    Reads field_mappings.json from validator.
    For each target column with confidence >= 0.7,
    finds the source column by name across all actual
    source Excel files and copies the data.
    """

    CONFIDENCE_THRESHOLD = 0.7

    def __init__(
        self,
        validator_dir:   str,
        source_data_dir: str,
        copy_output_dir: str,
    ):
        self.validator_dir   = validator_dir
        self.source_data_dir = source_data_dir
        self.copy_output_dir = copy_output_dir

        self._raw_mappings   = None
        self._source_frames  = {}   # { "PA000.XLSX": { "Sheet1": DataFrame } }

    # ── Loaders ──────────────────────────────────────────────────────────────

    def load(self):
        """Load mappings JSON and all source Excel files."""
        self._load_mappings()
        self._load_source_files()

    def _load_mappings(self):
        path = os.path.join(
            self.validator_dir, "mapping-output", "field_mappings.json"
        )
        if not os.path.exists(path):
            raise FileNotFoundError(f"field_mappings.json not found at:\n{path}")
        with open(path, "r", encoding="utf-8") as f:
            self._raw_mappings = json.load(f)
        print(f"[INFO] Loaded mappings: {len(self._raw_mappings.get('mappings', []))} target columns")

    def _load_source_files(self):
        supported = (".xlsx", ".xls", ".xlsm")
        if not os.path.isdir(self.source_data_dir):
            raise FileNotFoundError(f"Source data folder not found:\n{self.source_data_dir}")

        for fname in sorted(os.listdir(self.source_data_dir)):
            if fname.startswith("~$"):
                continue
            if not fname.lower().endswith(supported):
                continue

            fpath = os.path.join(self.source_data_dir, fname)
            try:
                xl = pd.ExcelFile(fpath, engine="openpyxl")
                self._source_frames[fname] = {}
                for sheet in xl.sheet_names:
                    df = xl.parse(sheet)
                    # Normalize column names — strip whitespace
                    df.columns = [str(c).strip() for c in df.columns]
                    self._source_frames[fname][sheet] = df
                print(f"[INFO] Loaded {fname} — sheets: {list(xl.sheet_names)}")
            except Exception as e:
                print(f"[ERROR] Could not load {fname}: {e}")

    # ── Column finder ─────────────────────────────────────────────────────────

    def _find_column_data(self, source_column: str) -> pd.Series | None:
        """
        Searches all loaded source Excel files and sheets for a column
        matching source_column (case-insensitive).
        Returns the first matching Series found.
        """
        col_lower = source_column.strip().lower()

        for fname, sheets in self._source_frames.items():
            for sheet_name, df in sheets.items():
                for col in df.columns:
                    if col.strip().lower() == col_lower:
                        print(f"[INFO] Found '{source_column}' in {fname} → {sheet_name}")
                        return df[col]

        print(f"[WARN] Column '{source_column}' not found in any source file.")
        return None

    # ── Main runner ───────────────────────────────────────────────────────────

    def run(self, progress_callback=None) -> list[dict]:
        """
        Builds one output Excel per target template.
        Returns list of result dicts.
        """
        if self._raw_mappings is None:
            raise RuntimeError("Call load() before run().")

        mappings = self._raw_mappings.get("mappings", [])

        # Group by target_excel
        groups: dict[str, list[dict]] = {}
        for m in mappings:
            key = m.get("target_excel", "output")
            groups.setdefault(key, []).append(m)

        results      = []
        total_groups = len(groups)

        for idx, (target_excel, target_mappings) in enumerate(groups.items()):
            if progress_callback:
                progress_callback(idx, total_groups, target_excel)

            try:
                result = self._build_output(target_excel, target_mappings)
                results.append(result)
            except Exception as e:
                print(f"[ERROR] {target_excel}: {e}")
                results.append({
                    "target_excel": target_excel,
                    "status":       "error",
                    "error":        str(e),
                })

        return results

    def _build_output(self, target_excel: str, target_mappings: list[dict]) -> dict:
        """
        Builds a single output DataFrame for one target template
        and saves it as an Excel file.
        """
        output_cols   = {}
        filled_cols   = []
        blank_cols    = []

        for m in target_mappings:
            target_col     = m.get("target_column", "")
            source_matches = m.get("source_matches", [])

            # Pick best source match with confidence >= threshold
            best = next(
                (s for s in source_matches
                 if s.get("confidence", 0.0) >= self.CONFIDENCE_THRESHOLD),
                None
            )

            if best is None:
                # No confident match — column will be blank
                output_cols[target_col] = None
                blank_cols.append(target_col)
                continue

            source_col_name = best.get("source_column", "")
            series = self._find_column_data(source_col_name)

            if series is not None:
                output_cols[target_col] = series.tolist()
                filled_cols.append({
                    "target_col":  target_col,
                    "source_col":  source_col_name,
                    "confidence":  best.get("confidence", 0.0),
                })
            else:
                output_cols[target_col] = None
                blank_cols.append(target_col)

        # Determine max rows
        max_rows = max(
            (len(v) for v in output_cols.values() if v is not None),
            default=1,
        )

        # Build final DataFrame
        df_data = {}
        for col, values in output_cols.items():
            if values is None:
                df_data[col] = [""] * max_rows
            else:
                # Pad or trim to max_rows
                padded = list(values) + [""] * max_rows
                df_data[col] = padded[:max_rows]

        df = pd.DataFrame(df_data)

        # Save
        os.makedirs(self.copy_output_dir, exist_ok=True)
        safe_name = "".join(
            c if c.isalnum() or c in (" ", "_", "-") else "_"
            for c in os.path.splitext(target_excel)[0]
        ).strip()

        output_path = os.path.join(self.copy_output_dir, f"{safe_name}_filled.xlsx")

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Mapped Data")

        return {
            "target_excel":  target_excel,
            "output_path":   output_path,
            "total_columns": len(target_mappings),
            "filled":        len(filled_cols),
            "blank":         len(blank_cols),
            "rows":          max_rows,
            "status":        "success",
            "dataframe":     df,
            "filled_detail": filled_cols,
            "blank_detail":  blank_cols,
        }

    # ── Summary ───────────────────────────────────────────────────────────────

    def get_preview(self) -> dict:
        """
        Returns a preview of what will be copied before running.
        { target_col: { source_col, confidence } or None }
        """
        if not self._raw_mappings:
            return {}

        preview = {}
        for m in self._raw_mappings.get("mappings", []):
            target_col     = m.get("target_column", "")
            source_matches = m.get("source_matches", [])

            best = next(
                (s for s in source_matches
                 if s.get("confidence", 0.0) >= self.CONFIDENCE_THRESHOLD),
                None,
            )

            if best:
                preview[target_col] = {
                    "source_column": best.get("source_column", ""),
                    "confidence":    best.get("confidence", 0.0),
                }
            else:
                preview[target_col] = None

        return preview