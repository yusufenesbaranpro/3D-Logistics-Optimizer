import os

import pandas as pd
import streamlit as st

from io_utils import (
    MAX_QTY_PER_ROW, MAX_TOTAL_ITEMS, normalize_columns, parse_uploaded_file,
    validate_bins_df, validate_items_df,
)
from services import (
    DEFAULT_BIN_COUNT, bin_stats, build_and_pack, placements_dataframe, unfitted_dataframe,
)
from visualizer import visualize_bin

# Set page config
st.set_page_config(layout="wide", page_title="3D Logistics Optimizer", page_icon="📦", initial_sidebar_state="expanded")

# Custom CSS — Midnight Blue Theme (see assets/style.css)
_CSS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'style.css')
with open(_CSS_PATH, encoding='utf-8') as _css_file:
    st.markdown(f"<style>\n{_css_file.read()}</style>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────
# SESSION STATE INIT
# ─────────────────────────────────────────────────────

if 'bins' not in st.session_state:
    st.session_state.bins = []
if 'cargo_items' not in st.session_state:
    st.session_state.cargo_items = [
        {"name": "Box A", "w": 20, "h": 20, "d": 20, "qty": 3, "weight": 0.0},
        {"name": "Box B", "w": 10, "h": 30, "d": 10, "qty": 5, "weight": 0.0},
    ]


def clear_results():
    st.session_state.pop('pack_result', None)
    st.session_state.pop('pack_signature', None)


# ─────────────────────────────────────────────────────
# HEADER
# ─────────────────────────────────────────────────────

st.title("📦 3D LOGISTICS OPTIMIZER")
st.markdown("*Intelligent 3D bin packing with real-time visualization*")
st.markdown("---")

# One-shot message set before an st.rerun() (e.g. after an import)
if 'flash' in st.session_state:
    st.success(st.session_state.pop('flash'))


# ─────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────

with st.sidebar:
    st.header("⚙️ CONFIGURATION")
    st.caption("All dimensions in cm, weights in kg.")
    
    # ── Manual Input Section ──
    st.subheader("1. Container")
    bin_w = st.number_input("Width (cm)", min_value=1.0, value=100.0, key='bin_w')
    bin_h = st.number_input("Height (cm)", min_value=1.0, value=50.0, key='bin_h')
    bin_d = st.number_input("Depth (cm)", min_value=1.0, value=50.0, key='bin_d')
    bin_max_w = st.number_input("Max load (kg, 0 = no limit)", min_value=0.0, value=0.0, key='bin_max_w')
    
    if st.button("➕ Add Container", width="stretch"):
        st.session_state.bins.append({"w": bin_w, "h": bin_h, "d": bin_d, "max_weight": bin_max_w})
        st.success("✅ Container added.")

    st.markdown("---")
    
    st.subheader("2. Items")
    item_name = st.text_input("Item Name", value="Item X")
    col1, col2, col3 = st.columns(3)
    with col1: i_w = st.number_input("W (cm)", min_value=1.0, value=10.0)
    with col2: i_h = st.number_input("H (cm)", min_value=1.0, value=10.0)
    with col3: i_d = st.number_input("D (cm)", min_value=1.0, value=10.0)
    col4, col5 = st.columns(2)
    with col4: qty = st.number_input("Quantity", min_value=1, max_value=MAX_QTY_PER_ROW, value=1)
    with col5: i_weight = st.number_input("Weight (kg)", min_value=0.0, value=0.0)
    
    if st.button("➕ Add Item", width="stretch"):
        st.session_state.cargo_items.append({
            "name": item_name, "w": i_w, "h": i_h, "d": i_d, "qty": qty, "weight": i_weight
        })
        st.success(f"✅ {qty}x {item_name} added.")
    
    st.markdown("---")
        
    if st.button("🗑️ Clear All", width="stretch"):
        st.session_state.cargo_items = []
        st.session_state.bins = []
        clear_results()
        st.rerun()


# ─────────────────────────────────────────────────────
# FILE IMPORT SECTION (Main Area — Top)
# ─────────────────────────────────────────────────────

def import_panel(kind: str, label: str, validate, state_key: str, columns):
    """File uploader + preview + import button for one table ('items' or 'bins').

    After a successful import the uploader is reset (its key changes), so the
    same rows cannot be imported twice, and a message is shown after the rerun.
    """
    counter_key = f"{kind}_upload_n"
    uploaded = st.file_uploader(
        f"Upload {label} file",
        type=['csv', 'xlsx', 'xls', 'xml', 'json'],
        key=f"{kind}_uploader_{st.session_state.get(counter_key, 0)}",
        help="Supported: CSV, Excel, XML, JSON"
    )
    if uploaded is None:
        return
    try:
        df = normalize_columns(parse_uploaded_file(uploaded))
        is_valid, msg, df = validate(df)
    except Exception as e:
        st.error(f"❌ Error parsing file: {e}")
        return

    if not is_valid:
        st.error(msg)
        st.dataframe(df, width="stretch")
        return

    st.success(msg)
    st.dataframe(df[columns], width="stretch", height=200)
    import_mode = st.radio(
        "Import mode:",
        [f"Append to existing {label}", f"Replace all {label}"],
        key=f"{kind}_import_mode",
        horizontal=True
    )
    if st.button(f"✅ Import {label.title()}", key=f"btn_import_{kind}", width="stretch"):
        rows = df[columns].to_dict('records')
        if import_mode.startswith("Replace"):
            st.session_state[state_key] = rows
        else:
            st.session_state[state_key].extend(rows)
        st.session_state.flash = f"🎉 {len(rows)} {label} imported!"
        st.session_state[counter_key] = st.session_state.get(counter_key, 0) + 1
        st.rerun()


with st.expander("📁 **Import Data from File** (CSV, Excel, XML, JSON)", expanded=False):
    st.markdown("""
    <div class="import-hint">
        <strong>📝 Expected Columns</strong> (dimensions in cm, weights in kg):<br>
        <b>Items:</b> <code>name</code>, <code>w</code> (width), <code>h</code> (height), <code>d</code> (depth), <code>qty</code> (quantity), <code>weight</code> (optional)<br>
        <b>Containers:</b> <code>w</code>, <code>h</code>, <code>d</code>, <code>max_weight</code> (optional, 0 = no limit)<br>
        <em>Column names are flexible — Turkish names like 'genişlik', 'yükseklik', 'adet', 'ağırlık' also work.</em>
    </div>
    """, unsafe_allow_html=True)
    
    imp_col1, imp_col2 = st.columns(2)
    with imp_col1:
        st.markdown("##### 📦 Import Items")
        import_panel('items', 'items', validate_items_df, 'cargo_items',
                     ['name', 'w', 'h', 'd', 'qty', 'weight'])
    with imp_col2:
        st.markdown("##### 🏗️ Import Containers")
        import_panel('bins', 'containers', validate_bins_df, 'bins',
                     ['w', 'h', 'd', 'max_weight'])

st.markdown("---")

# ─────────────────────────────────────────────────────
# MAIN AREA
# ─────────────────────────────────────────────────────

default_bin = {"w": bin_w, "h": bin_h, "d": bin_d, "max_weight": bin_max_w}

col_left, col_right = st.columns([1, 2])

with col_left:
    st.subheader("📋 Inventory")
    if st.session_state.cargo_items:
        st.dataframe(pd.DataFrame(st.session_state.cargo_items), width="stretch")
    else:
        st.info("No items added. Use the sidebar or import a file.")
        
    st.subheader("🏗️ Containers")
    if not st.session_state.bins:
        load = f", max load {bin_max_w:g} kg" if bin_max_w > 0 else ""
        st.info(f"Using up to {DEFAULT_BIN_COUNT} default containers of {bin_w:g} × {bin_h:g} × {bin_d:g} cm{load}")
    else:
        st.dataframe(pd.DataFrame(st.session_state.bins), width="stretch")

    pack_btn = st.button("🚀 RUN OPTIMIZATION", width="stretch")


def current_inputs_signature():
    """Snapshot of everything that affects packing, to detect stale results."""
    # The sidebar's default container only matters when no custom ones exist
    return repr((st.session_state.cargo_items, st.session_state.bins,
                 None if st.session_state.bins else default_bin))


@st.cache_data(max_entries=20, show_spinner=False)
def cached_pack(cargo_items, bins, default):
    """Same inputs → same result, so repeated runs are served from the cache."""
    return build_and_pack(cargo_items, bins, default)


with col_right:
    if pack_btn:
        total_items = sum(int(it['qty']) for it in st.session_state.cargo_items)
        if total_items > MAX_TOTAL_ITEMS:
            st.error(f"Too many items: {total_items:,}. The limit is {MAX_TOTAL_ITEMS:,} per run "
                     "to keep the app responsive. Reduce the quantities and try again.")
        else:
            with st.spinner(f"Packing {total_items} items…"):
                st.session_state.pack_result = cached_pack(
                    st.session_state.cargo_items, st.session_state.bins, default_bin)
                st.session_state.pack_signature = current_inputs_signature()

    packer = st.session_state.get('pack_result')
    if packer is not None:
        # Display Results
        st.subheader("📊 Packing Results")
        
        if st.session_state.get('pack_signature') != current_inputs_signature():
            st.warning("Inputs have changed since this result was computed. Click RUN OPTIMIZATION to update it.")
        
        # Display Unfitted Items globally
        if packer.unfit_items:
             n_unfit = len(packer.unfit_items)
             st.error(f"⚠️ {n_unfit} item{'s' if n_unfit != 1 else ''} could not be packed into any container.")
             with st.expander("Show Unfitted Items"):
                 st.dataframe(unfitted_dataframe(packer), width="stretch", hide_index=True)
        
        used_bins = [b for b in packer.bins if b.items]
        empty_count = len(packer.bins) - len(used_bins)
        if not used_bins:
            st.warning("No items could be placed in any container.")
        else:
            if empty_count:
                st.caption(f"{len(used_bins)} of {len(packer.bins)} containers used; "
                           f"{empty_count} empty container{'s' if empty_count != 1 else ''} hidden.")

            placements = placements_dataframe(packer)
            st.download_button(
                "⬇️ Download packing plan (CSV)",
                data=placements.to_csv(index=False).encode('utf-8'),
                file_name="packing_plan.csv",
                mime="text/csv",
                help="One row per placed item: container, corner position (x, y, z) "
                     "and oriented size in cm. y is the height axis.",
            )

            tabs = st.tabs([f"📦 {b.name}" for b in used_bins])
            
            for i, bin_obj in enumerate(used_bins):
                with tabs[i]:
                    stats = bin_stats(bin_obj)
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("📦 Items Packed", stats['items'])
                    c2.metric("📈 Volume Utilization", f"{stats['utilization']:.1f}%")
                    c3.metric("📐 Volume (cm³)", f"{stats['volume']:,.0f}")
                    load = f"{stats['weight']:,.1f}"
                    if stats['max_weight'] > 0:
                        load += f" / {stats['max_weight']:,.0f}"
                    c4.metric("⚖️ Load (kg)", load)
                    
                    # A unique key is required: containers with identical contents
                    # would otherwise get the same auto-generated element ID.
                    st.plotly_chart(visualize_bin(bin_obj), width="stretch", key=f"bin_chart_{i}")

                    with st.expander("Placement table"):
                        st.dataframe(placements[placements['container'] == bin_obj.name],
                                     width="stretch", hide_index=True)
    else:
        # Show placeholder when no optimization has run
        st.markdown("""
        <div class="results-placeholder">
            <p class="results-placeholder-icon">📦</p>
            <p class="results-placeholder-title">
                Add items & containers, then click <strong>RUN OPTIMIZATION</strong>
            </p>
            <p class="results-placeholder-sub">
                Results and 3D visualization will appear here
            </p>
        </div>
        """, unsafe_allow_html=True)
