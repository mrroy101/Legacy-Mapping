import os
import json
import streamlit as st
from dotenv import load_dotenv

from utils.excel_reader import get_all_excel_files, get_sheets_and_columns
from utils.json_writer import save_json, get_output_folder, sanitize_name
from agents.agent import analyze_columns_with_agent, describe_table

load_dotenv()

# ─── Page Config ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Legacy Column Mapper",
    page_icon="🗂️",
    layout="wide",
)

# ─── Styles ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-title { font-size: 2rem; font-weight: 700; color: #1e3a5f; }
    .pill-confirmed {
        display: inline-block; background: #d1fae5; color: #065f46;
        border-radius: 12px; padding: 2px 10px; font-size: 0.78rem; font-weight: 600;
    }
    .pill-review {
        display: inline-block; background: #fef3c7; color: #92400e;
        border-radius: 12px; padding: 2px 10px; font-size: 0.78rem; font-weight: 600;
    }
    .card {
        background: #f8fafc; border: 1px solid #e2e8f0;
        border-radius: 10px; padding: 1rem 1.2rem; margin-bottom: 0.6rem;
    }
    .review-card {
        background: #fffbeb; border: 1px solid #fcd34d;
        border-radius: 10px; padding: 1rem 1.2rem; margin-bottom: 0.6rem;
    }
    .col-name { font-weight: 700; font-size: 1rem; color: #1e3a5f; }
    .col-meaning { color: #374151; margin-top: 0.2rem; }
    .confidence-bar { margin-top: 0.4rem; font-size: 0.8rem; color: #6b7280; }
</style>
""", unsafe_allow_html=True)

# ─── Header ─────────────────────────────────────────────────────────────────
st.markdown('<div class="main-title">🗂️ Legacy Column Mapper</div>', unsafe_allow_html=True)
st.markdown("Automatically analyze Excel column names using AI and generate structured data dictionaries.")
st.divider()

# ─── Base path ───────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SOURCE_INPUT   = os.path.join(BASE_DIR, "source-data")
SOURCE_OUTPUT  = os.path.join(BASE_DIR, "source-output")
TARGET_INPUT   = os.path.join(BASE_DIR, "target-data")
TARGET_OUTPUT  = os.path.join(BASE_DIR, "target-output")

# ─── Session State ────────────────────────────────────────────────────────────
for key in ["source_results", "target_results"]:
    if key not in st.session_state:
        st.session_state[key] = {}


# ─── Reusable processing function ────────────────────────────────────────────
def run_analysis(input_folder: str, output_folder: str, result_key: str):
    if not os.path.isdir(input_folder):
        st.error(f"Input folder not found: `{input_folder}`")
        return

    st.session_state[result_key] = {}
    excel_files = get_all_excel_files(input_folder)

    if not excel_files:
        st.warning("No Excel files found in the specified folder.")
        return

    progress_bar = st.progress(0, text="Initializing…")
    status       = st.empty()
    total_files  = len(excel_files)

    for file_idx, file_path in enumerate(excel_files):
        excel_name = os.path.basename(file_path)
        st.session_state[result_key][excel_name] = {}
        sheets_cols = get_sheets_and_columns(file_path)

        if not sheets_cols:
            st.session_state[result_key][excel_name]["__error__"] = "Could not read sheets."
            continue

        total_sheets = len(sheets_cols)

        for sheet_idx, (sheet_name, columns) in enumerate(sheets_cols.items()):
            pct = int(((file_idx + sheet_idx / total_sheets) / total_files) * 100)
            progress_bar.progress(min(pct, 99), text=f"Processing `{excel_name}` → `{sheet_name}`")
            status.info(f"Analyzing sheet **{sheet_name}** in **{excel_name}**…")

            confirmed, needs_review = analyze_columns_with_agent(sheet_name, columns)
            table_description       = describe_table(sheet_name, columns)

            out_dir    = get_output_folder(output_folder, excel_name, sheet_name)
            safe_sheet = sanitize_name(sheet_name)

            confirmed_path = save_json(confirmed,    out_dir, f"{safe_sheet}_column_meanings.json")
            review_path    = save_json(needs_review, out_dir, f"{safe_sheet}_needs_review.json")

            st.session_state[result_key][excel_name][sheet_name] = {
                "confirmed":         confirmed,
                "needs_review":      needs_review,
                "confirmed_path":    confirmed_path,
                "review_path":       review_path,
                "columns_total":     len(columns),
                "table_description": table_description,
            }

    progress_bar.progress(100, text="✅ Done!")
    status.success(f"Analysis complete — results saved to `{output_folder}`")


# ─── Reusable results renderer ────────────────────────────────────────────────
def render_results(result_key: str):
    results = st.session_state.get(result_key, {})
    if not results:
        st.info("No results yet. Run the analysis above.")
        return

    for excel_name, sheets in results.items():
        with st.expander(f"📄 {excel_name}", expanded=True):

            if "__error__" in sheets:
                st.error(sheets["__error__"])
                continue

            sheet_tabs = list(sheets.keys())
            if not sheet_tabs:
                st.info("No sheets with columns found.")
                continue

            tabs = st.tabs([f"📋 {s}" for s in sheet_tabs])

            for tab, sheet_name in zip(tabs, sheet_tabs):
                data        = sheets[sheet_name]
                confirmed   = data["confirmed"]
                needs_review = data["needs_review"]
                table_desc  = data.get("table_description", "No description available.")

                with tab:
                    # ── Table description banner ──
                    st.markdown(f"""
<div style="background:#1e3a5f;color:#fff;padding:0.8rem 1.2rem;border-radius:8px;margin-bottom:1rem;">
  <span style="font-size:0.8rem;opacity:0.7;text-transform:uppercase;letter-spacing:0.05em;">
    Table Description &nbsp;·&nbsp; {sheet_name} &nbsp;·&nbsp; {excel_name}
  </span><br><br>
  <span style="font-size:0.97rem;line-height:1.6;">{table_desc}</span>
</div>
""", unsafe_allow_html=True)

                    # ── Output file paths ──
                    st.markdown("**📁 Output Files**")
                    col_f1, col_f2 = st.columns(2)
                    with col_f1:
                        st.info(f"✅ Meanings\n\n`{data['confirmed_path']}`")
                    with col_f2:
                        st.warning(f"⚠️ Needs Review\n\n`{data['review_path']}`")

                    # ── Summary metrics ──
                    st.divider()
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Total Columns", data["columns_total"])
                    c2.metric("✅ Confirmed",   len(confirmed))
                    c3.metric("⚠️ Needs Review", len(needs_review))
                    st.divider()

                    left, right = st.columns(2, gap="large")

                    with left:
                        st.markdown("### ✅ Column Meanings")
                        if confirmed:
                            for col, info in confirmed.items():
                                conf_val = info.get("confidence", 1.0)
                                st.markdown(f"""
<div class="card">
  <div class="col-name">{col} &nbsp;<span class="pill-confirmed">✓ {int(conf_val*100)}%</span></div>
  <div class="col-meaning">{info.get('meaning', '')}</div>
</div>
""", unsafe_allow_html=True)
                        else:
                            st.info("No columns met the confidence threshold.")

                    with right:
                        st.markdown("### ⚠️ Needs Review")
                        if needs_review:
                            for col, info in needs_review.items():
                                conf_val = info.get("confidence", 0.0)
                                st.markdown(f"""
<div class="review-card">
  <div class="col-name">{col} &nbsp;<span class="pill-review">⚠ {int(conf_val*100)}%</span></div>
  <div class="col-meaning">{info.get('meaning', '')}</div>
  <div class="confidence-bar">⚡ {info.get('note', '')}</div>
</div>
""", unsafe_allow_html=True)
                        else:
                            st.success("All columns identified with high confidence!")


# ─── Two tabs — Source and Target ────────────────────────────────────────────
source_tab, target_tab = st.tabs(["📂 Source Data", "📂 Target Data"])

# ── Source Tab ────────────────────────────────────────────────────────────────
with source_tab:
    st.markdown("### Source Data Analysis")
    st.caption(f"Input: `{SOURCE_INPUT}`   →   Output: `{SOURCE_OUTPUT}`")

    if st.button("🚀 Run Source Analysis", type="primary", key="run_source"):
        run_analysis(SOURCE_INPUT, SOURCE_OUTPUT, "source_results")

    st.divider()
    render_results("source_results")

# ── Target Tab ────────────────────────────────────────────────────────────────
with target_tab:
    st.markdown("### Target Data Analysis")
    st.caption(f"Input: `{TARGET_INPUT}`   →   Output: `{TARGET_OUTPUT}`")

    if st.button("🚀 Run Target Analysis", type="primary", key="run_target"):
        run_analysis(TARGET_INPUT, TARGET_OUTPUT, "target_results")

    st.divider()
    render_results("target_results")

# ─── Footer ───────────────────────────────────────────────────────────────────
st.divider()
st.caption("Legacy Column Mapper · Powered by Azure OpenAI + Streamlit")