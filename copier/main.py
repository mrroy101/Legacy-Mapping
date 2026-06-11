import os
import streamlit as st
from dotenv import load_dotenv
from agents.copier_agent import CopierAgent

load_dotenv()

# ─── Page Config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Copier — Data Migration",
    page_icon="📋",
    layout="wide",
)

# ─── Styles ──────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-title { font-size: 2rem; font-weight: 700; color: #1e3a5f; }
    .mapped-card {
        background: #f0fdf4; border: 1px solid #86efac;
        border-radius: 10px; padding: 0.8rem 1.2rem; margin-bottom: 0.4rem;
    }
    .blank-card {
        background: #fff1f2; border: 1px solid #fca5a5;
        border-radius: 10px; padding: 0.8rem 1.2rem; margin-bottom: 0.4rem;
    }
    .col-name { font-weight: 700; font-size: 0.95rem; color: #1e3a5f; }
    .sub-text { color: #374151; font-size: 0.85rem; margin-top: 0.15rem; }
    .pill-mapped {
        display: inline-block; background: #d1fae5; color: #065f46;
        border-radius: 12px; padding: 2px 10px; font-size: 0.75rem; font-weight: 600;
    }
    .pill-blank {
        display: inline-block; background: #fee2e2; color: #991b1b;
        border-radius: 12px; padding: 2px 10px; font-size: 0.75rem; font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

# ─── Header ──────────────────────────────────────────────────────────────────
st.markdown('<div class="main-title">📋 Copier — Data Migration Agent</div>', unsafe_allow_html=True)
st.markdown("Copies data from source Excel sheets into target template structure using validated field mappings.")
st.divider()

# ─── Paths ───────────────────────────────────────────────────────────────────
BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
SOURCE_EXPL_DIR = os.path.join(BASE_DIR, "..", "source-explanation")
VALIDATOR_DIR   = os.path.join(BASE_DIR, "..", "validator")
SOURCE_DATA_DIR = os.path.join(SOURCE_EXPL_DIR, "source-data")
COPY_OUTPUT_DIR = os.path.join(BASE_DIR, "copy-output")

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Paths")
    st.markdown("**Mapping JSON**")
    st.code(os.path.join(VALIDATOR_DIR, "mapping-output", "field_mappings.json"))
    st.markdown("**Source Data Folder**")
    st.code(SOURCE_DATA_DIR)
    st.markdown("**Copy Output Folder**")
    st.code(COPY_OUTPUT_DIR)

# ─── Session State ────────────────────────────────────────────────────────────
if "copy_results"  not in st.session_state:
    st.session_state.copy_results  = []
if "agent_loaded"  not in st.session_state:
    st.session_state.agent_loaded  = False
if "agent_preview" not in st.session_state:
    st.session_state.agent_preview = {}

# ─── Load Agent ──────────────────────────────────────────────────────────────
agent = CopierAgent(
    validator_dir   = VALIDATOR_DIR,
    source_data_dir = SOURCE_DATA_DIR,
    copy_output_dir = COPY_OUTPUT_DIR,
)

try:
    agent.load()
    st.session_state.agent_loaded  = True
    st.session_state.agent_preview = agent.get_preview()
except FileNotFoundError as e:
    st.error(str(e))
    st.stop()
except Exception as e:
    st.error(f"Failed to load agent: {e}")
    st.stop()

# ─── Preview ─────────────────────────────────────────────────────────────────
preview      = st.session_state.agent_preview
total_cols   = len(preview)
filled_cols  = sum(1 for v in preview.values() if v is not None)
blank_cols   = total_cols - filled_cols

col1, col2, col3 = st.columns(3)
col1.metric("Total Target Columns", total_cols)
col2.metric("✅ Will Be Filled",     filled_cols)
col3.metric("⬜ Will Be Blank",      blank_cols)

st.divider()

with st.expander("🔍 Mapping Preview — what will be copied", expanded=False):
    left, right = st.columns(2)

    with left:
        st.markdown("### ✅ Will be filled")
        for target_col, info in preview.items():
            if info:
                st.markdown(f"""
<div class="mapped-card">
  <div class="col-name">{target_col} &nbsp;
    <span class="pill-mapped">✓ {int(info['confidence']*100)}%</span>
  </div>
  <div class="sub-text">← {info['source_column']}</div>
</div>
""", unsafe_allow_html=True)

    with right:
        st.markdown("### ⬜ Will be blank")
        for target_col, info in preview.items():
            if info is None:
                st.markdown(f"""
<div class="blank-card">
  <div class="col-name">{target_col} &nbsp;
    <span class="pill-blank">blank</span>
  </div>
  <div class="sub-text">No confident source match</div>
</div>
""", unsafe_allow_html=True)

st.divider()

# ─── Run ─────────────────────────────────────────────────────────────────────
run_btn = st.button("▶️ Copy Data to Target Structure", type="primary")

if run_btn:
    st.session_state.copy_results = []
    progress = st.progress(0, text="Starting…")
    status   = st.empty()

    def on_progress(idx, total, target_excel):
        pct = int((idx / total) * 100)
        progress.progress(min(pct, 99), text=f"Building `{target_excel}`…")
        status.info(f"Processing **{target_excel}**")

    results = agent.run(progress_callback=on_progress)
    st.session_state.copy_results = results

    progress.progress(100, text="✅ Done!")
    status.success("All target files generated and saved.")

# ─── Results ─────────────────────────────────────────────────────────────────
if st.session_state.copy_results:
    st.divider()
    st.subheader("📊 Copy Results")

    for result in st.session_state.copy_results:
        if result["status"] == "error":
            st.error(f"❌ {result['target_excel']} — {result['error']}")
            continue

        with st.expander(
            f"📄 {result['target_excel']}  —  "
            f"{result['rows']} rows · "
            f"{result['filled']} filled · "
            f"{result['blank']} blank",
            expanded=True,
        ):
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Columns", result["total_columns"])
            c2.metric("✅ Filled",      result["filled"])
            c3.metric("⬜ Blank",       result["blank"])

            st.caption(f"Saved → `{result['output_path']}`")

            # Filled columns detail
            if result.get("filled_detail"):
                st.markdown("**✅ Filled columns:**")
                for item in result["filled_detail"]:
                    st.markdown(f"""
<div class="mapped-card">
  <div class="col-name">{item['target_col']} &nbsp;
    <span class="pill-mapped">✓ {int(item['confidence']*100)}%</span>
  </div>
  <div class="sub-text">← {item['source_col']}</div>
</div>
""", unsafe_allow_html=True)

            st.divider()
            st.markdown("**📋 Data Preview (first 10 rows)**")
            st.dataframe(result["dataframe"].head(10), use_container_width=True)

# ─── Footer ──────────────────────────────────────────────────────────────────
st.divider()
st.caption("Copier · Data Migration Agent · Powered by Streamlit")