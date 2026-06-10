import os
import json
import streamlit as st
from dotenv import load_dotenv

from agents.mapper import map_target_to_sources
from utils.json_loader import load_all_mappings, flatten_columns
from utils.json_writer import save_json

load_dotenv()

# ─── Page Config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Field Mapper — Validator",
    page_icon="🔗",
    layout="wide",
)

# ─── Styles ──────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-title { font-size: 2rem; font-weight: 700; color: #1e3a5f; }
    .target-banner {
        background: #1e3a5f; color: #fff;
        padding: 0.8rem 1.2rem; border-radius: 8px; margin-bottom: 1rem;
    }
    .mapped-card {
        background: #f0fdf4; border: 1px solid #86efac;
        border-radius: 10px; padding: 0.9rem 1.2rem; margin-bottom: 0.5rem;
    }
    .review-card {
        background: #fffbeb; border: 1px solid #fcd34d;
        border-radius: 10px; padding: 0.9rem 1.2rem; margin-bottom: 0.5rem;
    }
    .unmapped-card {
        background: #fff1f2; border: 1px solid #fca5a5;
        border-radius: 10px; padding: 0.9rem 1.2rem; margin-bottom: 0.5rem;
    }
    .col-name  { font-weight: 700; font-size: 1rem; color: #1e3a5f; }
    .sub-text  { color: #374151; font-size: 0.88rem; margin-top: 0.2rem; }
    .reasoning { font-size: 0.82rem; color: #6b7280; margin-top: 0.3rem; }
    .pill-mapped {
        display: inline-block; background: #d1fae5; color: #065f46;
        border-radius: 12px; padding: 2px 10px; font-size: 0.78rem; font-weight: 600;
    }
    .pill-review {
        display: inline-block; background: #fef3c7; color: #92400e;
        border-radius: 12px; padding: 2px 10px; font-size: 0.78rem; font-weight: 600;
    }
    .pill-unmapped {
        display: inline-block; background: #fee2e2; color: #991b1b;
        border-radius: 12px; padding: 2px 10px; font-size: 0.78rem; font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

# ─── Header ──────────────────────────────────────────────────────────────────
st.markdown('<div class="main-title">🔗 Field Mapper — Target to Source Validator</div>', unsafe_allow_html=True)
st.markdown("For each target column, finds and scores the best matching source columns using AI semantic matching.")
st.divider()

# ─── Paths ───────────────────────────────────────────────────────────────────
BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
SOURCE_EXPL_DIR = os.path.join(BASE_DIR, "..", "source-explanation")

SOURCE_OUTPUT  = os.path.join(SOURCE_EXPL_DIR, "source-output")
TARGET_OUTPUT  = os.path.join(SOURCE_EXPL_DIR, "target-output")
MAPPING_OUTPUT = os.path.join(BASE_DIR, "mapping-output")

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Configuration")
    st.markdown("**Source Output**")
    st.code(SOURCE_OUTPUT)
    st.markdown("**Target Output**")
    st.code(TARGET_OUTPUT)
    st.markdown("**Mapping Output**")
    st.code(MAPPING_OUTPUT)
    st.divider()
    st.caption("Confidence ≥ 0.7 → Mapped")
    st.caption("Confidence < 0.7 → Needs Review")
    st.caption("Confidence = 0.0 → Unmapped")

# ─── Session State ────────────────────────────────────────────────────────────
if "mapping_results" not in st.session_state:
    st.session_state.mapping_results = {}
if "output_path" not in st.session_state:
    st.session_state.output_path = ""

# ─── Load & Preview ──────────────────────────────────────────────────────────
col_src, col_tgt = st.columns(2)

with col_src:
    st.markdown("### 📂 Source Columns")
    source_data = load_all_mappings(SOURCE_OUTPUT)
    if source_data:
        total_src = sum(
            len(cols)
            for sheets in source_data.values()
            for cols in sheets.values()
        )
        st.success(f"Loaded **{total_src}** source columns from `source-output`")
    else:
        st.error("No source output found. Run Source Analysis first.")

with col_tgt:
    st.markdown("### 📂 Target Columns")
    target_data = load_all_mappings(TARGET_OUTPUT)
    if target_data:
        total_tgt = sum(
            len(cols)
            for sheets in target_data.values()
            for cols in sheets.values()
        )
        st.success(f"Loaded **{total_tgt}** target columns from `target-output`")
    else:
        st.error("No target output found. Run Target Analysis first.")

st.divider()

# ─── Run Mapping ─────────────────────────────────────────────────────────────
run_btn = st.button(
    "🚀 Run Field Mapping",
    type="primary",
    disabled=not (source_data and target_data),
)

if run_btn:
    st.session_state.mapping_results = {}

    # Flatten source columns into one searchable pool
    source_pool = flatten_columns(source_data)

    all_mappings = []
    progress     = st.progress(0, text="Starting mapping…")
    status_ph    = st.empty()

    # Collect all target columns
    target_items = []
    for excel_name, sheets in target_data.items():
        for sheet_name, columns in sheets.items():
            for col, info in columns.items():
                target_items.append((excel_name, sheet_name, col, info))

    total = len(target_items)

    for idx, (excel_name, sheet_name, target_col, target_info) in enumerate(target_items):
        pct = int((idx / total) * 100)
        progress.progress(min(pct, 99), text=f"Mapping target `{target_col}` ({idx+1}/{total})…")
        status_ph.info(f"Finding source matches for **{target_col}**")

        scored_sources = map_target_to_sources(
            target_col     = target_col,
            target_meaning = target_info.get("meaning", ""),
            source_columns = source_pool,
        )

        all_mappings.append({
            "target_column":  target_col,
            "target_meaning": target_info.get("meaning", ""),
            "target_excel":   excel_name,
            "target_sheet":   sheet_name,
            "source_matches": scored_sources,
        })

    # Build summary
    total_mapped   = sum(1 for m in all_mappings if any(s["status"] == "mapped"       for s in m["source_matches"]))
    total_review   = sum(1 for m in all_mappings if not any(s["status"] == "mapped"   for s in m["source_matches"])
                         and any(s["status"] == "needs_review"                         for s in m["source_matches"]))
    total_unmapped = sum(1 for m in all_mappings if all(s["status"] == "unmapped"     for s in m["source_matches"]))

    combined = {
        "summary": {
            "total_target_columns": total,
            "with_mapped_sources":  total_mapped,
            "needs_review":         total_review,
            "fully_unmapped":       total_unmapped,
        },
        "mappings": all_mappings,
    }

    output_path = save_json(combined, MAPPING_OUTPUT, "field_mappings.json")
    st.session_state.mapping_results = combined
    st.session_state.output_path     = output_path

    progress.progress(100, text="✅ Mapping complete!")
    status_ph.success(f"Saved to `{output_path}`")


# ─── Results ─────────────────────────────────────────────────────────────────
if st.session_state.mapping_results:
    results  = st.session_state.mapping_results
    mappings = results.get("mappings", [])
    summary  = results.get("summary", {})

    st.divider()
    st.subheader("📊 Mapping Results")

    # Summary metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Target Columns",    summary.get("total_target_columns", 0))
    c2.metric("✅ Has Mapped Sources",    summary.get("with_mapped_sources",  0))
    c3.metric("⚠️ Needs Review",          summary.get("needs_review",         0))
    c4.metric("❌ Fully Unmapped",        summary.get("fully_unmapped",        0))

    st.caption(f"Combined JSON saved → `{st.session_state.output_path}`")
    st.divider()

    # One expander per target column
    for mapping in mappings:
        target_col     = mapping["target_column"]
        target_meaning = mapping["target_meaning"]
        target_excel   = mapping["target_excel"]
        target_sheet   = mapping["target_sheet"]
        source_matches = mapping["source_matches"]

        # Determine overall status for this target column
        best_confidence = max((s["confidence"] for s in source_matches), default=0.0)
        if best_confidence >= 0.7:
            badge = "✅ Mapped"
            badge_style = "pill-mapped"
        elif best_confidence > 0.0:
            badge = "⚠️ Review"
            badge_style = "pill-review"
        else:
            badge = "❌ Unmapped"
            badge_style = "pill-unmapped"

        with st.expander(f"{target_col}  —  {badge}  —  Best: {int(best_confidence*100)}%"):

            # Target banner
            st.markdown(f"""
<div class="target-banner">
  <span style="font-size:0.8rem;opacity:0.7;">TARGET COLUMN · {target_excel} · {target_sheet}</span><br><br>
  <span style="font-size:1.1rem;font-weight:700;">{target_col}</span><br>
  <span style="font-size:0.9rem;opacity:0.85;">{target_meaning}</span>
</div>
""", unsafe_allow_html=True)

            st.markdown("**Source column matches (sorted by confidence):**")

            # Only show non-zero matches to keep UI clean
            visible = [s for s in source_matches if s["confidence"] > 0.0]

            if not visible:
                st.markdown('<div class="unmapped-card">No matching source columns found.</div>',
                            unsafe_allow_html=True)
            else:
                for src in visible:
                    conf     = src["confidence"]
                    status   = src["status"]

                    if status == "mapped":
                        card_class  = "mapped-card"
                        pill_class  = "pill-mapped"
                        pill_label  = f"✓ {int(conf*100)}%"
                    elif status == "needs_review":
                        card_class  = "review-card"
                        pill_class  = "pill-review"
                        pill_label  = f"⚠ {int(conf*100)}%"
                    else:
                        card_class  = "unmapped-card"
                        pill_class  = "pill-unmapped"
                        pill_label  = "❌ 0%"

                    st.markdown(f"""
<div class="{card_class}">
  <div class="col-name">
    {src['source_column']} &nbsp;<span class="{pill_class}">{pill_label}</span>
  </div>
  <div class="sub-text">📄 {src['source_excel']} → {src['source_sheet']}</div>
  <div class="sub-text">{src['source_meaning']}</div>
  <div class="reasoning">💡 {src['reasoning']}</div>
</div>
""", unsafe_allow_html=True)

# ─── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption("Field Mapper Validator · Powered by Azure OpenAI + Streamlit")