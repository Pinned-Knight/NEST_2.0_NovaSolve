"""
NEST 2.0 — Subject 360° (Dashboard v2.0)
Complete subject dossier with drill-down to individual records from all data layers.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import sys
from pathlib import Path

# Add parent directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import (
    load_subject_metrics, load_site_metrics, load_study_metrics,
    load_dim_subject, load_fact_sae, load_fact_edc_quality,
    load_fact_lab_issues, load_fact_missing_pages, load_fact_visits,
    load_fact_coding, load_fact_edrr, load_fact_inactivated,
    get_subject_record, get_subject_sae_records, get_subject_lab_issues,
    get_subject_missing_pages, get_subject_visits, get_subject_coding_records,
    get_subject_edrr_records, get_subject_inactivated_records,
    get_subject_edc_quality, _filter_by_subject,
    search_subjects, sanitize_for_display, get_dqi_config
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_site,
    render_breadcrumb, get_selected_study, get_selected_site, get_selected_subject
)
from src.visualization.components.charts import gauge_chart, radar_chart
from src.visualization.config import COLORS, DQI_COLORS, SIGNAL_CONFIG, ISSUE_TYPES

# Intervention Priority imports (graceful fallback)
GOVERNANCE_AVAILABLE = False
try:
    from src.transformation.intervention_priority import (
        load_governance_state, PRIORITY_ORDER, PRIORITY_COLORS,
        get_priority_color, get_readiness_color, get_risk_color,
    )
    GOVERNANCE_AVAILABLE = True
except ImportError:
    pass

# AI Module imports
AI_AVAILABLE = False
AI_IMPORT_ERROR = None

try:
    from src.ai import get_gemini_client, SUBJECT_DOSSIER_PROMPT
    AI_AVAILABLE = True
except ImportError as e:
    AI_IMPORT_ERROR = str(e)

# Page config
st.set_page_config(
    page_title="Subject 360° — NEST 2.0",
    page_icon="👤",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()


# =============================================================================
# DATA LOADING
# =============================================================================

@st.cache_data(ttl=300)
def load_gold_data():
    """Load gold layer data."""
    subjects = load_subject_metrics()
    return subjects


# Load gold data
try:
    subjects_df = load_gold_data()
    
    if subjects_df.empty:
        st.error("⚠️ No subject data available.")
        st.stop()
        
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    st.stop()


# =============================================================================
# SIDEBAR — SUBJECT SEARCH & SELECTION
# =============================================================================

# Check if navigation was triggered from another page
if st.session_state.pop('_nav_triggered', False):
    # Clear widget keys to allow navigation context to take effect
    for key in ['s360_study', 's360_site', 's360_subject']:
        if key in st.session_state:
            del st.session_state[key]

with st.sidebar:
    st.markdown("### 👤 Subject Selection")
    
    # Search
    search_term = st.text_input(
        "Search Subject ID",
        value="",
        placeholder="Enter subject ID...",
        key="subject_search"
    )
    
    # Get studies
    study_list = sorted(subjects_df['study_id'].unique().tolist())
    
    # Study filter
    default_study = get_selected_study()
    default_study_idx = 0
    if default_study and default_study in study_list:
        default_study_idx = study_list.index(default_study)
    
    selected_study = st.selectbox(
        "Study",
        options=study_list,
        index=default_study_idx,
        key="s360_study"
    )
    st.session_state.selected_study = selected_study
    
    # Filter subjects by study
    study_subjects = subjects_df[subjects_df['study_id'] == selected_study]
    
    # Site filter
    site_list = sorted(study_subjects['site_id'].unique().tolist())
    default_site = get_selected_site()
    default_site_idx = 0
    if default_site and default_site in site_list:
        default_site_idx = site_list.index(default_site)
    
    selected_site = st.selectbox(
        "Site",
        options=site_list,
        index=default_site_idx,
        key="s360_site"
    )
    st.session_state.selected_site = selected_site
    
    # Filter subjects by site
    site_subjects = study_subjects[study_subjects['site_id'] == selected_site]
    
    # Subject selector - filter out NaN values and convert to string
    subject_list = site_subjects['subject_id'].dropna().astype(str).unique().tolist()
    subject_list = sorted([s for s in subject_list if s and s != 'nan'])
    
    # Apply search filter
    if search_term:
        subject_list = [s for s in subject_list if search_term.lower() in str(s).lower()]
    
    # Calculate default index
    default_subject = get_selected_subject()
    default_subject_idx = 0
    if default_subject and default_subject in subject_list:
        default_subject_idx = subject_list.index(default_subject)
    
    if subject_list:
        selected_subject = st.selectbox(
            "Subject",
            options=subject_list,
            index=default_subject_idx,
            key="s360_subject"
        )
        st.session_state.selected_subject = selected_subject
    else:
        st.warning("No subjects found")
        selected_subject = None
    
    st.markdown("---")
    
    # Navigation
    if st.button("← Back to Site", width='stretch'):
        st.switch_page("pages/3_Site_Explorer.py")


# =============================================================================
# MAIN CONTENT
# =============================================================================

if not selected_subject:
    st.markdown("# 👤 Subject 360°")
    st.info("Please select a subject from the sidebar to view their complete profile.")
    st.stop()

st.markdown(f"# 👤 Subject 360°: {selected_subject}")
st.markdown(f"*{selected_study} / {selected_site}*")

# Breadcrumb
render_breadcrumb()

st.markdown("---")


# =============================================================================
# SUBJECT OVERVIEW — GOLD LAYER
# =============================================================================

# Get subject gold metrics
subject_gold = subjects_df[
    (subjects_df['study_id'] == selected_study) &
    (subjects_df['site_id'] == selected_site) &
    (subjects_df['subject_id'] == selected_subject)
]

if len(subject_gold) == 0:
    st.error(f"No metrics found for subject: {selected_subject}")
    st.stop()

subject_info = subject_gold.iloc[0]


# === HEADER METRICS ===
col_dqi, col_metrics = st.columns([1, 3])

# --- DQI Config for penalty calculations ---
_dqi_cfg = get_dqi_config()
_dqi_weights = _dqi_cfg['weights']
_dqi_thresholds = _dqi_cfg['thresholds']

# Pre-compute component penalties
_component_labels = {
    'open_queries': 'Open Queries',
    'signature_issues': 'Signature Issues',
    'sae_issues': 'SAE Issues',
    'missing_pages': 'Missing Pages',
    'missing_visits': 'Missing Visits',
    'lab_issues': 'Lab Issues',
    'uncoded_terms': 'Uncoded Terms',
    'edrr_issues': 'EDRR Issues',
}
_penalties = {}
for _comp, _w in _dqi_weights.items():
    _count = float(subject_info.get(_comp, 0))
    _thresh = _dqi_thresholds[_comp]
    _penalty = _w * min(_count / _thresh, 1.0) * 100
    _penalties[_comp] = round(_penalty, 1)

with col_dqi:
    dqi_score = subject_info.get('dqi_score', 0)
    fig = gauge_chart(dqi_score, title="DQI Score", height=200)
    st.plotly_chart(fig, width='stretch')
    
    # DQI category
    if dqi_score >= 90:
        st.success("✅ Excellent")
    elif dqi_score >= 75:
        st.info("🔵 Good")
    elif dqi_score >= 50:
        st.warning("⚠️ Needs Attention")
    else:
        st.error("🔴 Critical")

with col_metrics:
    st.markdown("### 📊 Issue Summary (Weighted)")
    
    # Issue metrics in a grid — now with weight % and penalty
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        val = subject_info.get('open_queries', 0)
        pen = _penalties.get('open_queries', 0)
        st.metric(f"Open Queries (20%)", f"{val:,.0f}", delta=f"-{pen} pts" if pen > 0 else "0 pts", delta_color="inverse" if pen > 0 else "off")
        
        val2 = subject_info.get('signature_issues', 0)
        pen2 = _penalties.get('signature_issues', 0)
        st.metric(f"Signatures (20%)", f"{val2:,.0f}", delta=f"-{pen2} pts" if pen2 > 0 else "0 pts", delta_color="inverse" if pen2 > 0 else "off")
    
    with col2:
        val = subject_info.get('sae_issues', 0)
        pen = _penalties.get('sae_issues', 0)
        st.metric(f"SAE Issues (15%)", f"{val:,.0f}", delta=f"-{pen} pts" if pen > 0 else "0 pts", delta_color="inverse" if pen > 0 else "off")
        
        val2 = subject_info.get('missing_pages', 0)
        pen2 = _penalties.get('missing_pages', 0)
        st.metric(f"Missing Pages (10%)", f"{val2:,.0f}", delta=f"-{pen2} pts" if pen2 > 0 else "0 pts", delta_color="inverse" if pen2 > 0 else "off")
    
    with col3:
        val = subject_info.get('missing_visits', 0)
        pen = _penalties.get('missing_visits', 0)
        st.metric(f"Missing Visits (10%)", f"{val:,.0f}", delta=f"-{pen} pts" if pen > 0 else "0 pts", delta_color="inverse" if pen > 0 else "off")
        
        val2 = subject_info.get('lab_issues', 0)
        pen2 = _penalties.get('lab_issues', 0)
        st.metric(f"Lab Issues (10%)", f"{val2:,.0f}", delta=f"-{pen2} pts" if pen2 > 0 else "0 pts", delta_color="inverse" if pen2 > 0 else "off")
    
    with col4:
        val = subject_info.get('uncoded_terms', 0)
        pen = _penalties.get('uncoded_terms', 0)
        st.metric(f"Uncoded Terms (10%)", f"{val:,.0f}", delta=f"-{pen} pts" if pen > 0 else "0 pts", delta_color="inverse" if pen > 0 else "off")
        
        val2 = subject_info.get('edrr_issues', 0)
        pen2 = _penalties.get('edrr_issues', 0)
        st.metric(f"EDRR Issues (5%)", f"{val2:,.0f}", delta=f"-{pen2} pts" if pen2 > 0 else "0 pts", delta_color="inverse" if pen2 > 0 else "off")


# === DQI WATERFALL & RADAR ===
_active_penalties = {k: v for k, v in _penalties.items() if v > 0}

if _active_penalties:
    col_waterfall, col_radar = st.columns([3, 2])

    with col_waterfall:
        st.markdown("### 📉 DQI Penalty Waterfall")
        # Build waterfall data: start at 100, subtract each penalty
        wf_labels = ['Starting DQI']
        wf_vals = [100.0]
        wf_measures = ['absolute']
        for _comp in sorted(_active_penalties, key=lambda c: _active_penalties[c], reverse=True):
            _lbl = f"{_component_labels[_comp]} ({int(_dqi_weights[_comp]*100)}%)"
            wf_labels.append(_lbl)
            wf_vals.append(-_active_penalties[_comp])
            wf_measures.append('relative')
        wf_labels.append(f'Final DQI: {dqi_score:.1f}')
        wf_vals.append(dqi_score)
        wf_measures.append('total')

        fig_wf = go.Figure(go.Waterfall(
            orientation='v',
            measure=wf_measures,
            x=wf_labels,
            y=wf_vals,
            connector={'line': {'color': 'rgba(150,150,150,0.4)'}},
            increasing={'marker': {'color': '#28a745'}},
            decreasing={'marker': {'color': '#dc3545'}},
            totals={'marker': {'color': '#667eea'}},
            textposition='outside',
            text=[f"{v:+.1f}" if m == 'relative' else f"{v:.1f}" for v, m in zip(wf_vals, wf_measures)],
        ))
        fig_wf.update_layout(
            height=350,
            margin=dict(t=30, b=30, l=30, r=30),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            yaxis=dict(range=[0, 110]),
            showlegend=False,
        )
        st.plotly_chart(fig_wf, use_container_width=True)

    with col_radar:
        st.markdown("### 🕸️ DQI Component Profile")
        _radar_cats = [_component_labels[c] for c in _dqi_weights]
        _radar_vals = [float(subject_info.get(c, 0)) for c in _dqi_weights]
        # Use per-component threshold as max so radar is comparable
        _radar_max = max(_dqi_thresholds.values())
        fig_radar = radar_chart(_radar_cats, _radar_vals, title="", max_value=_radar_max, height=350)
        fig_radar.update_layout(paper_bgcolor='rgba(0,0,0,0)', font_color='#E8EDF5',
                                polar=dict(radialaxis=dict(tickfont=dict(color='#aaa')),
                                           angularaxis=dict(tickfont=dict(color='#ccc'))))
        st.plotly_chart(fig_radar, use_container_width=True)


# === GOVERNANCE STATUS (Intervention Priority) ===
if GOVERNANCE_AVAILABLE:
    gov_df = load_governance_state()
    if gov_df is not None and not gov_df.empty:
        subject_key_val = subject_info.get('subject_key', None)
        gov_row = None
        if subject_key_val is not None:
            gov_match = gov_df[gov_df['subject_key'] == subject_key_val]
            if len(gov_match) > 0:
                gov_row = gov_match.iloc[0]
        
        if gov_row is not None:
            g_readiness = gov_row.get('data_readiness_category', 'N/A')
            g_risk = gov_row.get('risk_level', 'N/A')
            g_priority = gov_row.get('intervention_priority', 'N/A')
            r_color = get_readiness_color(g_readiness)
            k_color = get_risk_color(g_risk)
            p_color = get_priority_color(g_priority)

            st.markdown(f"""
            <div style="background:#1E2530; padding:16px; border-radius:10px; border-left:4px solid {p_color}; margin-bottom:16px;">
                <strong style="color:#E8EDF5;">Intervention Priority</strong><br/>
                <span style="display:inline-block;background:{r_color};color:white;padding:4px 12px;border-radius:12px;font-size:0.8rem;font-weight:600;margin:4px 4px 4px 0;">📊 {g_readiness}</span>
                <span style="display:inline-block;background:{k_color};color:white;padding:4px 12px;border-radius:12px;font-size:0.8rem;font-weight:600;margin:4px 4px 4px 0;">🚨 {g_risk}</span>
                <span style="display:inline-block;background:{p_color};color:white;padding:4px 12px;border-radius:12px;font-size:0.8rem;font-weight:600;margin:4px 4px 4px 0;">🎯 {g_priority}</span>
            </div>
            """, unsafe_allow_html=True)

            with st.expander("📝 Governance Explanation", expanded=True):
                exp_col1, exp_col2 = st.columns(2)
                with exp_col1:
                    st.markdown(f"**Quality:** {gov_row.get('explain_why_quality', 'N/A')}")
                    st.markdown(f"**Risk:** {gov_row.get('explain_why_risk', 'N/A')}")
                    st.markdown(f"**At Stake:** {gov_row.get('explain_what_is_at_stake', 'N/A')}")
                    if gov_row.get('explain_regulatory_exposure', False):
                        st.error("⚖️ Regulatory exposure — GCP/ICH compliance risk")
                with exp_col2:
                    st.markdown(f"**Action:** {gov_row.get('explain_recommended_action', 'N/A')}")
                    st.markdown(f"**Assigned To:** {gov_row.get('explain_assigned_to', 'N/A')}")
                    st.markdown(f"**Timeline:** {gov_row.get('explain_timeline', 'N/A')}")
                    st.markdown(f"**Escalation:** {gov_row.get('explain_escalation_path', 'N/A')}")
                    st.markdown(f"**Impact:** {gov_row.get('explain_impact_if_resolved', 'N/A')}")

            # === WHAT-IF SIMULATION SLIDER ===
            _max_dqi_delta = gov_row.get('max_recoverable_dqi', None)
            if _max_dqi_delta is not None and pd.notna(_max_dqi_delta) and float(_max_dqi_delta) > 0:
                st.markdown("#### 🔮 What-If Simulation")
                st.caption("Drag the slider to see projected DQI if issues are resolved")
                sim_pct = st.slider("% of issues resolved", 0, 100, 50, 5, key="whatif_slider")
                # max_recoverable_dqi is a DELTA (improvement), not a target value
                sim_delta = float(_max_dqi_delta) * (sim_pct / 100.0)
                sim_dqi = min(dqi_score + sim_delta, 100.0)

                # Projected category
                if sim_dqi >= 90:
                    _sim_cat = "Excellent"
                elif sim_dqi >= 75:
                    _sim_cat = "Good"
                elif sim_dqi >= 50:
                    _sim_cat = "Needs Attention"
                else:
                    _sim_cat = "Critical"

                sim_c1, sim_c2, sim_c3 = st.columns(3)
                with sim_c1:
                    st.metric("Projected DQI", f"{sim_dqi:.1f}", delta=f"+{sim_delta:.1f} pts" if sim_delta > 0 else "0 pts", delta_color="normal")
                with sim_c2:
                    st.metric("Projected Category", _sim_cat)
                with sim_c3:
                    _max_possible = min(dqi_score + float(_max_dqi_delta), 100.0)
                    st.metric("Max Achievable DQI", f"{_max_possible:.1f}")


# === ACTIVE SIGNALS ===
st.markdown("---")
st.markdown("### 🚨 Active Signals")

signal_cols = [col for col in subject_info.index if col.startswith('signal_')]
active_signals = []
active_signal_types = []  # Store signal type IDs for issue creation

for col in signal_cols:
    if subject_info.get(col, False):
        signal_name = col.replace('signal_', '').replace('_', ' ').title()
        config = SIGNAL_CONFIG.get(col, {})
        active_signals.append({
            'name': config.get('name', signal_name),
            'icon': config.get('icon', '⚠️'),
            'color': config.get('color', '#ffc107'),
            'description': config.get('description', ''),
            'type': col  # Store the signal type ID
        })
        active_signal_types.append(col)

if active_signals:
    # Display signals with Create Issue buttons
    for signal in active_signals:
        col1, col2 = st.columns([5, 1])
        with col1:
            st.markdown(f"""
            <div style="background: #1E2530; border: 2px solid {signal['color']}; 
                        padding: 12px; border-radius: 8px; color: #E8EDF5;">
                <span style="font-size: 1.5rem;">{signal['icon']}</span>
                <strong> {signal['name']}</strong><br/>
                <small style="color: #B0B8C4;">{signal['description']}</small>
            </div>
            """, unsafe_allow_html=True)
        with col2:
            # Create Issue button for each signal
            if st.button("📋 Create Issue", key=f"create_issue_{signal['type']}", help=f"Create an issue for {signal['name']}"):
                # Store pre-fill data in session state
                st.session_state['create_issue_subject'] = selected_subject
                st.session_state['create_issue_signal'] = signal['type']
                st.session_state['create_issue_study'] = selected_study
                st.session_state['create_issue_site'] = selected_site
                # Navigate to Issue Tracker
                st.switch_page("pages/9_Issue_Tracker.py")
else:
    st.success("✅ No active signals for this subject")


# =============================================================================
# AI SUBJECT DOSSIER (Feature 5)
# =============================================================================

st.markdown("---")

if AI_AVAILABLE:
    client = get_gemini_client()
    
    if client.is_available():
        st.markdown("### 📋 AI Subject Dossier")
        st.caption("Generate a CRA follow-up summary for site communication")
        
        col_btn, col_space = st.columns([1, 3])
        
        with col_btn:
            generate_dossier = st.button(
                "📋 Generate CRA Summary",
                help="Generate an AI-powered subject follow-up dossier",
                type="primary",
                key="generate_dossier_btn"
            )
        
        if generate_dossier:
            with st.spinner("🔄 Generating subject dossier..."):
                # Determine DQI category
                dqi = float(subject_info.get('dqi_score', 0))
                if dqi >= 90:
                    dqi_category = "Excellent"
                elif dqi >= 75:
                    dqi_category = "Good"
                elif dqi >= 50:
                    dqi_category = "Needs Attention"
                else:
                    dqi_category = "Critical"
                
                # Build active signals list
                active_signal_names = [s['name'] for s in active_signals]
                
                # Build subject context
                subject_data = {
                    "subject_id": str(selected_subject),
                    "study_id": str(selected_study),
                    "site_id": str(selected_site),
                    "dqi_score": round(dqi, 1),
                    "dqi_category": dqi_category,
                    "active_signals": active_signal_names,
                    "sae_issues": int(subject_info.get('sae_issues', 0)),
                    "open_queries": int(subject_info.get('open_queries', 0)),
                    "signature_issues": int(subject_info.get('signature_issues', 0)),
                    "missing_pages": int(subject_info.get('missing_pages', 0)),
                    "missing_visits": int(subject_info.get('missing_visits', 0)),
                    "lab_issues": int(subject_info.get('lab_issues', 0)),
                    "uncoded_terms": int(subject_info.get('uncoded_terms', 0)),
                    "edrr_issues": int(subject_info.get('edrr_issues', 0))
                }
                
                # Generate dossier
                dossier = client.generate_subject_dossier(SUBJECT_DOSSIER_PROMPT, subject_data)
                
                if dossier and not dossier.startswith("⚠️"):
                    st.session_state[f'subject_dossier_{selected_subject}'] = dossier
                else:
                    st.error(dossier or "Failed to generate dossier.")
        
        # Display saved dossier
        if f'subject_dossier_{selected_subject}' in st.session_state:
            st.markdown(
                """
                <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                            padding: 15px; border-radius: 10px; border-left: 4px solid #17a2b8; margin: 10px 0;">
                    <p style="color: #a0a0a0; font-size: 12px; margin-bottom: 10px;">
                        🤖 AI Subject Dossier powered by Gemini
                    </p>
                </div>
                """,
                unsafe_allow_html=True
            )
            st.markdown(st.session_state[f'subject_dossier_{selected_subject}'])
            
            # Download and clear buttons
            col_download, col_clear, col_space2 = st.columns([1, 1, 2])
            with col_download:
                st.download_button(
                    "📥 Download Dossier",
                    data=f"Subject Dossier - {selected_subject}\n\n{st.session_state[f'subject_dossier_{selected_subject}']}",
                    file_name=f"subject_dossier_{selected_subject}.txt",
                    mime="text/plain"
                )
            with col_clear:
                if st.button("🗑️ Clear Dossier", key="clear_dossier"):
                    del st.session_state[f'subject_dossier_{selected_subject}']
                    st.rerun()
    else:
        st.markdown("---")
        st.info("💡 **AI Subject Dossier** — Configure your Gemini API key in `.streamlit/secrets.toml` to enable")
else:
    if AI_IMPORT_ERROR:
        st.markdown("---")
        st.warning(f"⚠️ AI features disabled: {AI_IMPORT_ERROR}")

st.markdown("---")


# =============================================================================
# SILVER LAYER — DETAILED RECORDS
# =============================================================================

st.markdown("## 📋 Detailed Records (Silver Layer)")
st.markdown("*Drill down into individual issue records*")

# Tabs for different record types
tab_sae, tab_edc, tab_lab, tab_pages, tab_visits, tab_coding, tab_edrr, tab_inact = st.tabs([
    "🔴 SAE Records",
    "📝 EDC Quality",
    "🧪 Lab Issues",
    "📄 Missing Pages",
    "📅 Visits",
    "💊 Coding",
    "🔄 EDRR",
    "❌ Inactivated"
])


# === SAE RECORDS ===
with tab_sae:
    st.markdown("### SAE Discrepancy Records")
    
    try:
        sae_records = get_subject_sae_records(selected_study, selected_site, selected_subject)
        
        if len(sae_records) > 0:
            st.markdown(f"**{len(sae_records)} SAE record(s) found**")
            
            # Display each record
            for idx, record in sae_records.iterrows():
                with st.expander(f"SAE Record #{idx + 1}", expanded=idx < 3):
                    col1, col2 = st.columns(2)
                    
                    # Display all non-null fields
                    fields = record.dropna().to_dict()
                    field_list = list(fields.items())
                    mid = len(field_list) // 2
                    
                    with col1:
                        for key, value in field_list[:mid]:
                            if key not in ['study_id', 'site_id', 'subject_id']:
                                st.markdown(f"**{key.replace('_', ' ').title()}:** {value}")
                    
                    with col2:
                        for key, value in field_list[mid:]:
                            if key not in ['study_id', 'site_id', 'subject_id']:
                                st.markdown(f"**{key.replace('_', ' ').title()}:** {value}")
        else:
            st.success("✅ No SAE discrepancies for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load SAE records: {e}")


# === EDC QUALITY ===
with tab_edc:
    st.markdown("### EDC Quality Metrics")
    
    try:
        # Use the filter function that handles ID format mismatches
        fact_edc = load_fact_edc_quality()
        edc_record = _filter_by_subject(fact_edc, selected_study, selected_site, selected_subject)
        
        if len(edc_record) > 0:
            record = edc_record.iloc[0]
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown("##### Query Metrics")
                st.markdown(f"- **DM Queries:** {record.get('dm_queries', 0):,.0f}")
                st.markdown(f"- **Clinical Queries:** {record.get('clinical_queries', 0):,.0f}")
                st.markdown(f"- **Medical Queries:** {record.get('medical_queries', 0):,.0f}")
                st.markdown(f"- **Total Queries:** {record.get('total_queries', 0):,.0f}")
            
            with col2:
                st.markdown("##### Signature Metrics")
                st.markdown(f"- **CRFs Signed:** {record.get('crfs_signed', 0):,.0f}")
                st.markdown(f"- **Overdue 45 Days:** {record.get('crfs_overdue_45_days', 0):,.0f}")
                st.markdown(f"- **Overdue 90+ Days:** {record.get('crfs_overdue_90_plus_days', 0):,.0f}")
                st.markdown(f"- **Broken Signatures:** {record.get('broken_signatures', 0):,.0f}")
            
            with col3:
                st.markdown("##### Compliance")
                st.markdown(f"- **Never Signed:** {record.get('crfs_never_signed', 0):,.0f}")
                st.markdown(f"- **Require SDV:** {record.get('crfs_require_sdv', 0):,.0f}")
                st.markdown(f"- **CRFs Frozen:** {record.get('crfs_frozen', 0):,.0f}")
                st.markdown(f"- **CRFs Locked:** {record.get('crfs_locked', 0):,.0f}")
            
            # Full record
            with st.expander("View Full EDC Record"):
                st.dataframe(sanitize_for_display(edc_record.T))
        else:
            st.info("No EDC quality record for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load EDC data: {e}")


# === LAB ISSUES ===
with tab_lab:
    st.markdown("### Lab Data Issues")
    
    try:
        lab_records = get_subject_lab_issues(selected_study, selected_site, selected_subject)
        
        if len(lab_records) > 0:
            st.markdown(f"**{len(lab_records)} lab issue(s) found**")
            
            # Summary
            col1, col2, col3 = st.columns(3)
            with col1:
                missing_names = lab_records.get('missing_lab_name', pd.Series([0])).sum()
                st.metric("Missing Lab Names", f"{missing_names:,.0f}")
            with col2:
                missing_ranges = lab_records.get('missing_normal_range', pd.Series([0])).sum()
                st.metric("Missing Ranges", f"{missing_ranges:,.0f}")
            with col3:
                missing_units = lab_records.get('missing_units', pd.Series([0])).sum()
                st.metric("Missing Units", f"{missing_units:,.0f}")
            
            # Detail table
            st.dataframe(sanitize_for_display(lab_records), width='stretch', height=300)
        else:
            st.success("✅ No lab issues for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load lab data: {e}")


# === MISSING PAGES ===
with tab_pages:
    st.markdown("### Missing CRF Pages")
    
    try:
        pages_records = get_subject_missing_pages(selected_study, selected_site, selected_subject)
        
        if len(pages_records) > 0:
            st.markdown(f"**{len(pages_records)} missing page record(s)**")
            
            # Display as table
            display_cols = [col for col in pages_records.columns 
                          if col not in ['study_id', 'site_id', 'subject_id']]
            
            st.dataframe(sanitize_for_display(pages_records[display_cols]), width='stretch', height=300)
        else:
            st.success("✅ No missing pages for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load missing pages data: {e}")


# === VISITS ===
with tab_visits:
    st.markdown("### Visit Tracking")
    
    try:
        visit_records = get_subject_visits(selected_study, selected_site, selected_subject)
        
        if len(visit_records) > 0:
            st.markdown(f"**{len(visit_records)} visit record(s)**")
            
            # Display as table
            display_cols = [col for col in visit_records.columns 
                          if col not in ['study_id', 'site_id', 'subject_id']]
            
            st.dataframe(sanitize_for_display(visit_records[display_cols]), width='stretch', height=300)
        else:
            st.success("✅ No visit tracking issues for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load visit data: {e}")


# === CODING RECORDS ===
with tab_coding:
    st.markdown("### Uncoded Medical/Drug Terms")
    
    try:
        coding_records = get_subject_coding_records(selected_study, selected_site, selected_subject)
        
        if len(coding_records) > 0:
            st.markdown(f"**{len(coding_records)} uncoded term(s)**")
            
            # Separate MedDRA and WHODrug if possible
            if 'dictionary' in coding_records.columns:
                meddra = coding_records[coding_records['dictionary'].str.contains('MedDRA', case=False, na=False)]
                whodrug = coding_records[coding_records['dictionary'].str.contains('WHO', case=False, na=False)]
                
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"##### MedDRA ({len(meddra)})")
                    if len(meddra) > 0:
                        st.dataframe(sanitize_for_display(meddra), width='stretch', height=200)
                with col2:
                    st.markdown(f"##### WHODrug ({len(whodrug)})")
                    if len(whodrug) > 0:
                        st.dataframe(sanitize_for_display(whodrug), width='stretch', height=200)
            else:
                st.dataframe(sanitize_for_display(coding_records), width='stretch', height=300)
        else:
            st.success("✅ No uncoded terms for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load coding data: {e}")


# === EDRR ===
with tab_edrr:
    st.markdown("### Third-Party Data Reconciliation (EDRR)")
    
    try:
        edrr_records = get_subject_edrr_records(selected_study, selected_site, selected_subject)
        
        if len(edrr_records) > 0:
            st.markdown(f"**{len(edrr_records)} EDRR record(s)**")
            
            display_cols = [col for col in edrr_records.columns 
                          if col not in ['study_id', 'site_id', 'subject_id']]
            
            st.dataframe(sanitize_for_display(edrr_records[display_cols]), width='stretch', height=300)
        else:
            st.success("✅ No EDRR issues for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load EDRR data: {e}")


# === INACTIVATED ===
with tab_inact:
    st.markdown("### Inactivated Forms & Loglines")
    
    try:
        inact_records = get_subject_inactivated_records(selected_study, selected_site, selected_subject)
        
        if len(inact_records) > 0:
            st.markdown(f"**{len(inact_records)} inactivated record(s)**")
            
            display_cols = [col for col in inact_records.columns 
                          if col not in ['study_id', 'site_id', 'subject_id']]
            
            st.dataframe(sanitize_for_display(inact_records[display_cols]), width='stretch', height=300)
        else:
            st.success("✅ No inactivated records for this subject")
            
    except Exception as e:
        st.warning(f"Unable to load inactivated data: {e}")


# =============================================================================
# FOOTER
# =============================================================================

st.markdown("---")

st.caption("NEST 2.0 — Subject 360° | Complete subject dossier with all data layers")
