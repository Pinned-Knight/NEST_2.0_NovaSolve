"""
NEST 2.0 — Command Center (Dashboard v2.0)
Immersive home page with KPIs, health matrix, alerts, and drill-down navigation.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import yaml
import sys
from pathlib import Path

# Add parent directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import (
    load_study_metrics, load_subject_metrics, load_site_metrics,
    load_dim_study, load_fact_sae, load_fact_edc_quality,
    get_issue_counts, get_signal_columns, get_dqi_config
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_study, navigate_to_subject,
    render_breadcrumb, get_selected_study
)
from src.visualization.components.charts import gauge_chart, bar_chart, horizontal_bar_chart
from src.visualization.config import (
    COLORS, DQI_COLORS, SIGNAL_CONFIG, SIGNAL_COLORS,
    ISSUE_TYPES, PAGES, DQI_CATEGORIES
)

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

# Issue creation import
from src.collaboration import create_issue as _create_issue_fn

# AI Module imports
AI_AVAILABLE = False
AI_IMPORT_ERROR = None

try:
    from src.ai import get_gemini_client, EXECUTIVE_SUMMARY_PROMPT
    AI_AVAILABLE = True
except ImportError as e:
    AI_IMPORT_ERROR = str(e)

# Page config
st.set_page_config(
    page_title="Command Center — NEST 2.0",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()

# Custom CSS for cards and styling
st.markdown("""
<style>
    /* Card styling */
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 12px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
    }
    .metric-value {
        font-size: 2.5rem;
        font-weight: bold;
        margin: 10px 0;
    }
    .metric-label {
        font-size: 0.9rem;
        opacity: 0.9;
    }
    
    /* Alert card */
    .alert-card {
        background: #1E2530;
        border-left: 4px solid #dc3545;
        padding: 12px 16px;
        margin: 8px 0;
        border-radius: 0 8px 8px 0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.2);
        color: #E8EDF5;
    }
    .alert-card.critical { border-left-color: #dc3545; }
    .alert-card.high { border-left-color: #fd7e14; }
    .alert-card.medium { border-left-color: #ffc107; }
    
    /* Study card */
    .study-card {
        background: #1E2530;
        padding: 16px;
        border-radius: 10px;
        margin: 8px 0;
        border: 1px solid #3D4654;
        cursor: pointer;
        transition: all 0.2s;
        color: #E8EDF5;
    }
    .study-card:hover {
        background: #2D3748;
        box-shadow: 0 4px 8px rgba(0,0,0,0.3);
    }
    
    /* DQI badge */
    .dqi-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: bold;
        font-size: 0.85rem;
    }
    .dqi-excellent { background: #d4edda; color: #155724; }
    .dqi-good { background: #d1ecf1; color: #0c5460; }
    .dqi-attention { background: #fff3cd; color: #856404; }
    .dqi-critical { background: #f8d7da; color: #721c24; }
    
    /* Section headers */
    .section-header {
        font-size: 1.3rem;
        font-weight: 600;
        color: #E8EDF5;
        margin: 20px 0 10px 0;
        padding-bottom: 8px;
        border-bottom: 2px solid #667eea;
    }
    
    /* Quick access button */
    div.stButton > button {
        width: 100%;
        border-radius: 8px;
        padding: 12px;
    }
</style>
""", unsafe_allow_html=True)


# =============================================================================
# COLLABORATION CONFIG (for issue dialog)
# =============================================================================

@st.cache_data
def _load_collab_config():
    with open('config/collaboration_config.yaml', 'r') as f:
        return yaml.safe_load(f)

_collab_cfg = _load_collab_config()


# =============================================================================
# CREATE ISSUE DIALOG
# =============================================================================

@st.dialog("Create Issue", width="large")
def _open_create_issue_dialog(study_id: str, dqi: float, badge_text: str,
                              subjects: int, sites: int,
                              worst_signal: str = "", risk_level: str = "",
                              priority_tier: str = "", iar_count: int = 0):
    """One-click auto-filled issue creation dialog triggered from a study row.
    Now uses governance signal intelligence context for smarter defaults."""
    # Determine signal type & severity from governance context first, DQI as fallback
    if worst_signal and worst_signal != 'none':
        default_signal = worst_signal
        # Map risk level to severity
        _risk_sev_map = {'Critical': 'Critical', 'High': 'High', 'Medium': 'Medium', 'Low': 'Low'}
        default_severity = _risk_sev_map.get(risk_level, 'High')
    elif dqi < 50:
        default_signal = "signal_dqi_critical"
        default_severity = "Critical"
    elif dqi < 75:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "High"
    elif dqi < 90:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "Medium"
    else:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "Low"

    signal_options = list(_collab_cfg['signal_display_names'].keys())
    signal_labels = [_collab_cfg['signal_display_names'][s] for s in signal_options]
    default_signal_idx = signal_options.index(default_signal) if default_signal in signal_options else 0

    severity_options = _collab_cfg['severities']
    default_sev_idx = severity_options.index(default_severity) if default_severity in severity_options else 0

    role_options = _collab_cfg['roles']
    # Study Lead is the default assignee for executive-created issues
    default_role_idx = role_options.index('Study Lead') if 'Study Lead' in role_options else 0

    # --- Visible summary (read-only context) ---
    st.markdown(f"### 📋 New Issue for **{study_id}**")
    _ctx_parts = [f"DQI: **{dqi:.1f}** ({badge_text})"]
    if priority_tier:
        _ctx_parts.append(f"Priority: **{priority_tier}**")
    if risk_level:
        _ctx_parts.append(f"Risk: **{risk_level}**")
    if iar_count > 0:
        _ctx_parts.append(f"🔴 {iar_count} subjects need immediate action")
    _ctx_parts.append(f"👥 {subjects} subjects · 📍 {sites} sites")
    st.markdown(" · ".join(_ctx_parts))
    st.divider()

    # --- Editable fields (all pre-filled, user just confirms) ---
    c1, c2 = st.columns(2)
    with c1:
        sel_signal = st.selectbox(
            "Signal Type", options=signal_options,
            format_func=lambda x: _collab_cfg['signal_display_names'][x],
            index=default_signal_idx, key="dlg_signal"
        )
    with c2:
        sel_severity = st.selectbox(
            "Severity", options=severity_options,
            index=default_sev_idx, key="dlg_severity"
        )

    c3, c4 = st.columns(2)
    with c3:
        sel_role = st.selectbox(
            "Assign To", options=role_options,
            index=default_role_idx, key="dlg_role"
        )
    with c4:
        created_by = st.text_input("Created By", value="Executive", key="dlg_creator")

    note = st.text_area(
        "Note (optional)",
        value=(
            f"Issue raised from Command Center — {study_id} "
            f"{'Priority: ' + priority_tier + ', ' if priority_tier else ''}"
            f"DQI is {dqi:.1f} ({badge_text})"
            f"{', Risk: ' + risk_level if risk_level else ''}"
            f"{', IAR subjects: ' + str(iar_count) if iar_count > 0 else ''}."
        ),
        key="dlg_note"
    )

    st.divider()

    if st.button("✅ Confirm & Create Issue", type="primary", use_container_width=True):
        issue_id = _create_issue_fn(
            subject_id=f"{study_id}_ALL",
            study_id=study_id,
            site_id="ALL",
            signal_type=sel_signal,
            severity=sel_severity,
            assigned_to=sel_role,
            created_by=created_by,
            initial_note=note,
        )
        st.success(f"Issue **{issue_id}** created and visible in Issue Tracker!")
        st.balloons()


# =============================================================================
# DATA LOADING
# =============================================================================

@st.cache_data(ttl=300)
def load_all_data():
    """Load all required data for Command Center."""
    studies = load_study_metrics()
    subjects = load_subject_metrics()
    sites = load_site_metrics()
    dim_study = load_dim_study()
    return studies, subjects, sites, dim_study


# Load data
try:
    studies_df, subjects_df, sites_df, dim_study_df = load_all_data()
    
    if studies_df.empty or subjects_df.empty:
        st.error("⚠️ No data available. Please run the transformation pipeline first.")
        st.stop()
        
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    st.stop()


# =============================================================================
# HEADER
# =============================================================================

st.markdown("# 🏠 Command Center")
st.markdown("*NEST 2.0 — Clinical Trial Data Intelligence Platform*")

# Breadcrumb
render_breadcrumb()

st.markdown("---")


# =============================================================================
# KEY METRICS ROW
# =============================================================================

st.markdown('<p class="section-header">📈 Portfolio Overview</p>', unsafe_allow_html=True)

# Calculate KPIs
total_studies = len(studies_df)
total_sites = len(sites_df)
total_subjects = len(subjects_df)
avg_dqi = subjects_df['dqi_score'].mean() if 'dqi_score' in subjects_df.columns else 0

# Signal counts
signal_cols = get_signal_columns()
critical_signals = 0
high_signals = 0

if 'signal_safety_alert' in subjects_df.columns:
    critical_signals += subjects_df['signal_safety_alert'].sum()
if 'signal_dqi_critical' in subjects_df.columns:
    critical_signals += subjects_df['signal_dqi_critical'].sum()
if 'signal_high_open_queries' in subjects_df.columns:
    high_signals += subjects_df['signal_high_open_queries'].sum()
if 'signal_overdue_signatures' in subjects_df.columns:
    high_signals += subjects_df['signal_overdue_signatures'].sum()

# Flagged subjects
if 'any_signal' in subjects_df.columns:
    flagged_count = subjects_df['any_signal'].sum()
    flagged_pct = (flagged_count / total_subjects) * 100
else:
    flagged_count = 0
    flagged_pct = 0

# KPI Columns
col1, col2, col3, col4, col5, col6 = st.columns(6)

with col1:
    st.metric(
        label="📚 Studies",
        value=f"{total_studies}",
        help="Total number of clinical studies"
    )

with col2:
    st.metric(
        label="📍 Sites",
        value=f"{total_sites:,}",
        help="Total investigator sites across all studies"
    )

with col3:
    st.metric(
        label="👥 Subjects",
        value=f"{total_subjects:,}",
        help="Total enrolled subjects"
    )

with col4:
    # Color-coded DQI
    dqi_color = "normal"
    if avg_dqi < 50:
        dqi_color = "inverse"
    st.metric(
        label="📊 Portfolio DQI",
        value=f"{avg_dqi:.1f}",
        delta=f"{'Excellent' if avg_dqi >= 90 else 'Good' if avg_dqi >= 75 else 'Attention' if avg_dqi >= 50 else 'Critical'}",
        delta_color="off"
    )

with col5:
    # If governance state exists, show Immediate Action Required count instead
    governance_df = None
    if GOVERNANCE_AVAILABLE:
        governance_df = load_governance_state()
    if governance_df is not None and not governance_df.empty:
        immediate_count = (governance_df['intervention_priority'] == 'Immediate Action Required').sum()
        st.metric(
            label="🔴 Immediate Action",
            value=f"{immediate_count:,}",
            delta="Intervention Priority",
            delta_color="off"
        )
    else:
        st.metric(
            label="🔴 Critical Alerts",
            value=f"{critical_signals:,}",
            delta=f"Subjects with safety/DQI issues",
            delta_color="off"
        )

with col6:
    st.metric(
        label="⚠️ Flagged Subjects",
        value=f"{flagged_count:,}",
        delta=f"{flagged_pct:.1f}% of total",
        delta_color="inverse" if flagged_pct > 20 else "off"
    )

# === DQI INSIGHT CARD ===
_dqi_cfg = get_dqi_config()
_dqi_w = _dqi_cfg['weights']
_dqi_t = _dqi_cfg['thresholds']

# Compute portfolio-level average penalty per component
_comp_labels_p1 = {
    'open_queries': 'Open Queries', 'signature_issues': 'Signature Issues',
    'sae_issues': 'SAE Issues', 'missing_pages': 'Missing Pages',
    'missing_visits': 'Missing Visits', 'lab_issues': 'Lab Issues',
    'uncoded_terms': 'Uncoded Terms', 'edrr_issues': 'EDRR Issues',
}
_avg_penalties = {}
for _comp, _w in _dqi_w.items():
    if _comp in subjects_df.columns:
        _mean_count = subjects_df[_comp].mean()
        _avg_penalties[_comp] = round(_w * min(_mean_count / _dqi_t[_comp], 1.0) * 100, 2)
    else:
        _avg_penalties[_comp] = 0.0

_top3 = sorted(_avg_penalties.items(), key=lambda x: x[1], reverse=True)[:3]
_needs_attn = int(((subjects_df['dqi_score'] >= 50) & (subjects_df['dqi_score'] < 75)).sum()) if 'dqi_score' in subjects_df.columns else 0
_critical_n = int((subjects_df['dqi_score'] < 50).sum()) if 'dqi_score' in subjects_df.columns else 0

_icon_map = {0: '🔴', 1: '🟠', 2: '🟡'}
_top3_html = ''.join(
    f"<div style='margin:4px 0;'>{_icon_map.get(i,'⚪')} <strong>{_comp_labels_p1[c]}</strong> "
    f"&nbsp;-{v} pts avg &nbsp;({int(_dqi_w[c]*100)}% weight)</div>"
    for i, (c, v) in enumerate(_top3)
)

st.markdown(f"""
<div style="background:#1E2530; padding:16px 20px; border-radius:10px; border-left:4px solid #667eea; margin:12px 0;">
    <strong style="color:#E8EDF5; font-size:1.05rem;">📊 DQI Insight</strong>
    <div style="color:#B0B8C4; margin-top:8px;">
        <strong>Top penalty drivers (portfolio avg):</strong>
        {_top3_html}
    </div>
    <div style="color:#B0B8C4; margin-top:8px;">
        🟡 <strong>{_needs_attn:,}</strong> subjects need attention (DQI 50–74) &nbsp;·&nbsp;
        🔴 <strong>{_critical_n:,}</strong> critical (DQI &lt; 50)
    </div>
</div>
""", unsafe_allow_html=True)


# =============================================================================
# AI EXECUTIVE SUMMARY (Feature 4)
# =============================================================================

st.markdown("---")

if AI_AVAILABLE:
    client = get_gemini_client()
    
    if client.is_available():
        st.markdown('<p class="section-header">📋 AI Weekly Summary</p>', unsafe_allow_html=True)
        st.caption("Generate a portfolio-wide weekly update for stakeholders")
        
        col_btn, col_space = st.columns([1, 3])
        
        with col_btn:
            generate_summary = st.button(
                "📋 Generate Weekly Summary",
                help="Generate an AI-powered weekly summary of portfolio health",
                type="primary"
            )
        
        if generate_summary:
            with st.spinner("🔄 Generating executive summary..."):
                # Find worst and best performing studies
                if 'avg_dqi_score' in studies_df.columns:
                    worst_study = studies_df.loc[studies_df['avg_dqi_score'].idxmin()]
                    best_study = studies_df.loc[studies_df['avg_dqi_score'].idxmax()]
                else:
                    worst_study = {'study_id': 'N/A', 'avg_dqi_score': 0}
                    best_study = {'study_id': 'N/A', 'avg_dqi_score': 100}
                
                # Calculate flagged percentages for studies
                worst_flagged_pct = 0
                best_flagged_pct = 0
                if 'flagged_count' in studies_df.columns and 'subject_count' in studies_df.columns:
                    if worst_study['subject_count'] > 0:
                        worst_flagged_pct = (worst_study.get('flagged_count', 0) / worst_study['subject_count']) * 100
                    if best_study['subject_count'] > 0:
                        best_flagged_pct = (best_study.get('flagged_count', 0) / best_study['subject_count']) * 100
                
                # Build top issues list
                top_issues = []
                if 'signal_safety_alert' in subjects_df.columns:
                    safety_count = int(subjects_df['signal_safety_alert'].sum())
                    if safety_count > 0:
                        top_issues.append({"type": "Safety Alerts", "count": safety_count})
                
                if 'signature_issues' in subjects_df.columns:
                    sig_count = int(subjects_df['signature_issues'].sum())
                    if sig_count > 0:
                        top_issues.append({"type": "Signature Issues", "count": sig_count})
                
                if 'open_queries' in subjects_df.columns:
                    query_count = int(subjects_df['open_queries'].sum())
                    if query_count > 0:
                        top_issues.append({"type": "Open Queries", "count": query_count})
                
                if 'sae_issues' in subjects_df.columns:
                    sae_count = int(subjects_df['sae_issues'].sum())
                    if sae_count > 0:
                        top_issues.append({"type": "SAE Issues", "count": sae_count})
                
                # Sort by count descending
                top_issues = sorted(top_issues, key=lambda x: x['count'], reverse=True)[:3]
                
                # Build portfolio context
                portfolio_data = {
                    "total_studies": int(total_studies),
                    "total_sites": int(total_sites),
                    "total_subjects": int(total_subjects),
                    "avg_dqi": round(float(avg_dqi), 1),
                    "subjects_with_signals": int(flagged_count),
                    "pct_flagged": round(float(flagged_pct), 1),
                    "critical_subjects": int(critical_signals),
                    "worst_study": {
                        "id": str(worst_study['study_id']),
                        "avg_dqi": round(float(worst_study.get('avg_dqi_score', 0)), 1),
                        "pct_flagged": round(float(worst_flagged_pct), 1)
                    },
                    "best_study": {
                        "id": str(best_study['study_id']),
                        "avg_dqi": round(float(best_study.get('avg_dqi_score', 100)), 1),
                        "pct_flagged": round(float(best_flagged_pct), 1)
                    },
                    "top_issues": top_issues
                }
                
                # Generate summary
                summary = client.generate_executive_summary(EXECUTIVE_SUMMARY_PROMPT, portfolio_data)
                
                if summary and not summary.startswith("⚠️"):
                    st.session_state['executive_summary'] = summary
                else:
                    st.error(summary or "Failed to generate summary.")
        
        # Display saved summary
        if 'executive_summary' in st.session_state:
            st.markdown(
                """
                <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                            padding: 15px; border-radius: 10px; border-left: 4px solid #ffc107; margin: 10px 0;">
                    <p style="color: #a0a0a0; font-size: 12px; margin-bottom: 10px;">
                        🤖 AI Executive Summary powered by Gemini
                    </p>
                </div>
                """,
                unsafe_allow_html=True
            )
            st.markdown(st.session_state['executive_summary'])
            
            # Copy button and clear
            col_copy, col_clear, col_space2 = st.columns([1, 1, 2])
            with col_copy:
                st.download_button(
                    "📥 Download Summary",
                    data=st.session_state['executive_summary'],
                    file_name="executive_summary.txt",
                    mime="text/plain"
                )
            with col_clear:
                if st.button("🗑️ Clear Summary", key="clear_exec_summary"):
                    del st.session_state['executive_summary']
                    st.rerun()
    else:
        st.markdown("---")
        st.info("💡 **AI Executive Summary** — Configure your Gemini API key in `.streamlit/secrets.toml` to enable")
else:
    if AI_IMPORT_ERROR:
        st.markdown("---")
        st.warning(f"⚠️ AI features disabled: {AI_IMPORT_ERROR}")

st.markdown("---")


# =============================================================================
# STUDY HEALTH MATRIX & ALERTS
# =============================================================================

col_matrix, col_alerts = st.columns([2, 1])

with col_matrix:
    st.markdown('<p class="section-header">🏥 Study Health Matrix</p>', unsafe_allow_html=True)
    
    # Prepare study data for heatmap-style view
    study_health = studies_df.copy()

    # ── Merge governance signal intelligence at study level ──
    _gov_study_agg = None
    if governance_df is not None and not governance_df.empty:
        _gdf = governance_df.copy()
        _gdf['_iar'] = (_gdf['intervention_priority'] == 'Immediate Action Required').astype(int)
        _gdf['_pro'] = (_gdf['intervention_priority'] == 'Proactive Correction').astype(int)
        _gdf['_wat'] = (_gdf['intervention_priority'] == 'Watchlist').astype(int)
        _gov_study_agg = _gdf.groupby('study_id').agg(
            iar_count=('_iar', 'sum'),
            proactive_count=('_pro', 'sum'),
            watchlist_count=('_wat', 'sum'),
            avg_signals=('active_signal_count', 'mean'),
            worst_risk=('risk_level', lambda x: (
                'Critical' if (x == 'Critical').any()
                else 'High' if (x == 'High').any()
                else 'Medium' if (x == 'Medium').any()
                else 'Low'
            )),
            dominant_signal=('worst_signal_type', lambda x: x.value_counts().index[0] if len(x) > 0 else ''),
        ).reset_index()
        _gov_study_agg['priority_score'] = (
            _gov_study_agg['iar_count'] * 4
            + _gov_study_agg['proactive_count'] * 3
            + _gov_study_agg['watchlist_count'] * 2
        )
        study_health = study_health.merge(_gov_study_agg, on='study_id', how='left')
        study_health['priority_score'] = study_health['priority_score'].fillna(0)

    available_cols = ['study_id', 'subject_count', 'site_count', 'avg_dqi_score']
    study_display = study_health[available_cols].copy()

    # Copy governance columns if available
    _has_gov = _gov_study_agg is not None
    if _has_gov:
        for gc in ['iar_count', 'proactive_count', 'watchlist_count', 'priority_score', 'worst_risk', 'dominant_signal', 'avg_signals']:
            if gc in study_health.columns:
                study_display[gc] = study_health[gc]

    # Sort by governance priority score (highest first), DQI as tiebreaker
    if _has_gov and 'priority_score' in study_display.columns:
        study_display = study_display.sort_values(
            ['priority_score', 'avg_dqi_score'], ascending=[False, True]
        )
    else:
        study_display = study_display.sort_values('avg_dqi_score', ascending=True)

    # Display with selection
    sort_label = "Ranked by Signal Intelligence Priority" if _has_gov else "Ranked by DQI (worst first)"
    st.markdown(f"**{sort_label} — Click a study to drill down →**")

    # Create rows for each study
    for idx, row in study_display.iterrows():
        study_id = row['study_id']
        dqi = row['avg_dqi_score']
        subjects = row['subject_count']
        sites = row['site_count']

        # DQI badge
        if dqi >= 90:
            badge_class = "dqi-excellent"
            badge_text = "Excellent"
        elif dqi >= 75:
            badge_class = "dqi-good"
            badge_text = "Good"
        elif dqi >= 50:
            badge_class = "dqi-attention"
            badge_text = "Attention"
        else:
            badge_class = "dqi-critical"
            badge_text = "Critical"

        # Governance context per study
        _iar = int(row.get('iar_count', 0)) if _has_gov else 0
        _pro = int(row.get('proactive_count', 0)) if _has_gov else 0
        _wrisk = row.get('worst_risk', '') if _has_gov else ''
        _dsig = row.get('dominant_signal', '') if _has_gov else ''
        _pscore = row.get('priority_score', 0) if _has_gov else 0

        if _has_gov:
            col_study, col_signal, col_info, col_dqi, col_issue, col_btn = st.columns([2.5, 3, 2, 2, 1.5, 1.5])
        else:
            col_study, col_info, col_dqi, col_issue, col_btn = st.columns([3, 3, 2, 1.5, 1.5])
            col_signal = None

        with col_study:
            st.markdown(f"**{study_id}**")

        if col_signal is not None:
            with col_signal:
                _parts = []
                if _iar > 0:
                    _parts.append(f'<span style="background:#dc3545;color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">🔴 {_iar} IAR</span>')
                if _pro > 0:
                    _parts.append(f'<span style="background:#fd7e14;color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">🟠 {_pro} Proactive</span>')
                if _wrisk and _wrisk in ('Critical', 'High'):
                    _rclr = '#dc3545' if _wrisk == 'Critical' else '#fd7e14'
                    _parts.append(f'<span style="background:{_rclr};color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">⚠️ {_wrisk} Risk</span>')
                if not _parts:
                    _parts.append('<span style="color:#28a745;font-size:0.78em">✅ Low Risk</span>')
                st.markdown(' '.join(_parts), unsafe_allow_html=True)

        with col_info:
            st.markdown(f"👥 {subjects:,.0f} · 📍 {sites:,.0f}")
        with col_dqi:
            st.markdown(f'<span class="dqi-badge {badge_class}">{dqi:.1f} - {badge_text}</span>',
                       unsafe_allow_html=True)
        with col_issue:
            if st.button("🆕 Issue", key=f"iss_{study_id}", use_container_width=True):
                _open_create_issue_dialog(
                    study_id=study_id, dqi=dqi, badge_text=badge_text,
                    subjects=int(subjects), sites=int(sites),
                    worst_signal=str(_dsig), risk_level=str(_wrisk),
                    priority_tier=('Immediate Action Required' if _iar > 0
                                   else 'Proactive Correction' if _pro > 0
                                   else 'Routine Monitoring'),
                    iar_count=_iar,
                )
        with col_btn:
            if st.button("View →", key=f"btn_{study_id}", use_container_width=True):
                navigate_to_study(study_id)
                st.switch_page("pages/2_Study_Deep_Dive.py")


with col_alerts:
    st.markdown('<p class="section-header">🚨 Critical Alerts</p>', unsafe_allow_html=True)
    
    # Get subjects with critical signals — use governance state if available
    if governance_df is not None and not governance_df.empty:
        # Use Intervention Priority Engine: Immediate Action Required subjects
        critical_gov = governance_df[
            governance_df['intervention_priority'] == 'Immediate Action Required'
        ].sort_values('priority_order').head(10)

        if len(critical_gov) > 0:
            for g_idx, g_row in critical_gov.iterrows():
                g_study = g_row.get('study_id', 'N/A')
                g_subject = g_row.get('subject_key', 'N/A')
                g_site = g_row.get('site_id', 'N/A')
                g_dqi = g_row.get('data_readiness_score', 0)
                g_readiness = g_row.get('data_readiness_category', '?')
                g_risk = g_row.get('risk_level', '?')
                r_color = get_readiness_color(g_readiness)
                k_color = get_risk_color(g_risk)

                with st.container():
                    col_alert, col_action = st.columns([4, 1])
                    with col_alert:
                        st.markdown(f"""
                        <div class="alert-card critical">
                            <strong>🔴 Immediate Action Required</strong><br/>
                            <small>{g_study} / {g_site} / {g_subject}</small><br/>
                            <small>DQI: {g_dqi:.1f} &nbsp;
                            <span style="background:{r_color};color:white;padding:2px 8px;border-radius:10px;font-size:0.75rem;">{g_readiness}</span>
                            <span style="background:{k_color};color:white;padding:2px 8px;border-radius:10px;font-size:0.75rem;">Risk: {g_risk}</span>
                            </small>
                        </div>
                        """, unsafe_allow_html=True)
                    with col_action:
                        if st.button("→", key=f"gov_alert_{g_idx}", help="View subject details"):
                            navigate_to_subject(g_study, g_site, g_subject)
                            st.switch_page("pages/4_Subject_360.py")
        else:
            st.success("✅ No immediate action required")
    else:
        # Fallback to original gold-layer logic
        critical_subjects = subjects_df[
            (subjects_df.get('signal_safety_alert', False) == True) |
            (subjects_df.get('signal_dqi_critical', False) == True)
        ].head(10)

        if len(critical_subjects) > 0:
            for idx, row in critical_subjects.iterrows():
                study_id = row.get('study_id', 'N/A')
                subject_id = row.get('subject_id', 'N/A')
                site_id = row.get('site_id', 'N/A')
                dqi = row.get('dqi_score', 0)

                is_safety = row.get('signal_safety_alert', False)
                alert_type = "🔴 Safety Alert" if is_safety else "🔴 DQI Critical"

                with st.container():
                    col_alert, col_action = st.columns([4, 1])
                    with col_alert:
                        st.markdown(f"""
                        <div class="alert-card critical">
                            <strong>{alert_type}</strong><br/>
                            <small>{study_id} / {site_id} / {subject_id}</small><br/>
                            <small>DQI: {dqi:.1f}</small>
                        </div>
                        """, unsafe_allow_html=True)
                    with col_action:
                        if st.button("→", key=f"alert_{idx}", help="View subject details"):
                            navigate_to_subject(study_id, site_id, subject_id)
                            st.switch_page("pages/4_Subject_360.py")
        else:
            st.success("✅ No critical alerts at this time")
    
    st.markdown("---")
    
    # High priority alerts
    st.markdown("**⚠️ High Priority**")
    high_priority_subjects = subjects_df[
        (subjects_df.get('signal_high_open_queries', False) == True) |
        (subjects_df.get('signal_overdue_signatures', False) == True)
    ].head(5)
    
    if len(high_priority_subjects) > 0:
        for idx, row in high_priority_subjects.iterrows():
            study_id = row.get('study_id', 'N/A')
            subject_id = row.get('subject_id', 'N/A')
            
            st.markdown(f"""
            <div class="alert-card high">
                <small>{study_id} / {subject_id}</small>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info("No high priority alerts")


st.markdown("---")


# =============================================================================
# CHARTS ROW
# =============================================================================

st.markdown('<p class="section-header">📊 Analytics Overview</p>', unsafe_allow_html=True)

col_chart1, col_chart2, col_chart3 = st.columns(3)

with col_chart1:
    st.markdown("##### DQI Distribution")
    
    # Create DQI category counts
    dqi_cats = pd.DataFrame({
        'Category': ['Excellent (≥90)', 'Good (75-89)', 'Needs Attention (50-74)', 'Critical (<50)'],
        'Count': [
            (subjects_df['dqi_score'] >= 90).sum(),
            ((subjects_df['dqi_score'] >= 75) & (subjects_df['dqi_score'] < 90)).sum(),
            ((subjects_df['dqi_score'] >= 50) & (subjects_df['dqi_score'] < 75)).sum(),
            (subjects_df['dqi_score'] < 50).sum()
        ],
        'Color': ['#28a745', '#17a2b8', '#ffc107', '#dc3545']
    })
    
    fig = go.Figure(data=[go.Pie(
        labels=dqi_cats['Category'],
        values=dqi_cats['Count'],
        hole=0.5,
        marker_colors=dqi_cats['Color'],
        textinfo='percent+value',
        textposition='outside'
    )])
    
    fig.update_layout(
        height=300,
        margin=dict(t=20, b=20, l=20, r=20),
        showlegend=False,
        paper_bgcolor='rgba(0,0,0,0)',
        annotations=[dict(text=f'{avg_dqi:.0f}', x=0.5, y=0.5, font_size=24, showarrow=False)]
    )
    
    st.plotly_chart(fig, width='stretch')


with col_chart2:
    st.markdown("##### Issue Breakdown")
    
    # Aggregate issue counts
    issue_data = {
        'Issue Type': [],
        'Count': [],
        'Color': []
    }
    
    issue_mapping = {
        'open_queries': ('Open Queries', '#fd7e14'),
        'signature_issues': ('Signatures', '#fd7e14'),
        'sae_issues': ('SAE Issues', '#dc3545'),
        'missing_pages': ('Missing Pages', '#ffc107'),
        'missing_visits': ('Missing Visits', '#ffc107'),
        'lab_issues': ('Lab Issues', '#ffc107'),
        'uncoded_terms': ('Uncoded Terms', '#17a2b8')
    }
    
    for col, (name, color) in issue_mapping.items():
        if col in subjects_df.columns:
            total = subjects_df[col].sum()
            if total > 0:
                issue_data['Issue Type'].append(name)
                issue_data['Count'].append(total)
                issue_data['Color'].append(color)
    
    if issue_data['Issue Type']:
        issue_df = pd.DataFrame(issue_data)
        issue_df = issue_df.sort_values('Count', ascending=True)
        
        fig = go.Figure(go.Bar(
            x=issue_df['Count'],
            y=issue_df['Issue Type'],
            orientation='h',
            marker_color=issue_df['Color'],
            text=issue_df['Count'].apply(lambda x: f'{x:,.0f}'),
            textposition='outside'
        ))
        
        fig.update_layout(
            height=300,
            margin=dict(t=20, b=20, l=100, r=40),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            xaxis=dict(showgrid=False, showticklabels=False),
            yaxis=dict(showgrid=False)
        )
        
        st.plotly_chart(fig, width='stretch')
    else:
        st.info("No issue data available")


with col_chart3:
    st.markdown("##### Signal Distribution")
    
    # Count signals by type
    signal_data = {
        'Signal': [],
        'Count': [],
        'Severity': []
    }
    
    signal_mapping = {
        'signal_safety_alert': ('Safety Alert', 'critical'),
        'signal_dqi_critical': ('DQI Critical', 'critical'),
        'signal_high_open_queries': ('High Queries', 'high'),
        'signal_overdue_signatures': ('Overdue Signatures', 'high'),
        'signal_dqi_needs_attention': ('DQI Attention', 'high'),
        'signal_visit_compliance_risk': ('Visit Risk', 'medium'),
        'signal_page_completion_risk': ('Page Risk', 'medium'),
        'signal_lab_data_gap': ('Lab Gap', 'medium'),
        'signal_coding_backlog': ('Coding Backlog', 'medium'),
        'signal_edrr_block': ('EDRR Block', 'medium')
    }
    
    for col, (name, severity) in signal_mapping.items():
        if col in subjects_df.columns:
            count = subjects_df[col].sum()
            if count > 0:
                signal_data['Signal'].append(name)
                signal_data['Count'].append(count)
                signal_data['Severity'].append(severity)
    
    if signal_data['Signal']:
        signal_df = pd.DataFrame(signal_data)
        signal_df['Color'] = signal_df['Severity'].map(SIGNAL_COLORS)
        signal_df = signal_df.sort_values('Count', ascending=False).head(6)
        
        fig = go.Figure(go.Bar(
            x=signal_df['Signal'],
            y=signal_df['Count'],
            marker_color=signal_df['Color'],
            text=signal_df['Count'].apply(lambda x: f'{x:,.0f}'),
            textposition='outside'
        ))
        
        fig.update_layout(
            height=300,
            margin=dict(t=20, b=60, l=40, r=20),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            xaxis=dict(showgrid=False, tickangle=45),
            yaxis=dict(showgrid=True, gridcolor='#f0f0f0')
        )
        
        st.plotly_chart(fig, width='stretch')
    else:
        st.info("No active signals")


st.markdown("---")


# =============================================================================
# QUICK ACCESS CARDS
# =============================================================================

st.markdown('<p class="section-header">🚀 Quick Access</p>', unsafe_allow_html=True)

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown("##### 🔴 SAE Tracker")
    st.markdown("Browse all SAE discrepancy records across studies")
    if st.button("Open SAE Tracker →", key="nav_sae", width='stretch'):
        st.switch_page("pages/5_SAE_Tracker.py")

with col2:
    st.markdown("##### 📝 Query Monitor")
    st.markdown("View open queries and signature compliance")
    if st.button("Open Query Monitor →", key="nav_query", width='stretch'):
        st.switch_page("pages/6_Query_Signature.py")

with col3:
    st.markdown("##### 📄 Data Gaps")
    st.markdown("Missing pages, visits, lab data, EDRR issues")
    if st.button("Open Data Gaps →", key="nav_gaps", width='stretch'):
        st.switch_page("pages/7_Data_Gaps.py")

with col4:
    st.markdown("##### 💊 Coding Backlog")
    st.markdown("MedDRA and WHODrug uncoded terms")
    if st.button("Open Coding Backlog →", key="nav_coding", width='stretch'):
        st.switch_page("pages/8_Coding_Backlog.py")


st.markdown("---")


# =============================================================================
# DATA LAYER STATUS
# =============================================================================

with st.expander("📦 Data Layer Status", expanded=False):
    col_gold, col_silver, col_bronze = st.columns(3)
    
    with col_gold:
        st.markdown("### 🥇 Gold Layer")
        st.markdown(f"- **Studies:** {len(studies_df):,}")
        st.markdown(f"- **Sites:** {len(sites_df):,}")
        st.markdown(f"- **Subjects:** {len(subjects_df):,}")
    
    with col_silver:
        st.markdown("### 🥈 Silver Layer")
        try:
            from src.visualization.utils.data_loader import (
                load_fact_sae, load_fact_coding, load_fact_lab_issues,
                load_fact_missing_pages, load_fact_visits, load_fact_edrr
            )
            sae_count = len(load_fact_sae())
            coding_count = len(load_fact_coding())
            lab_count = len(load_fact_lab_issues())
            pages_count = len(load_fact_missing_pages())
            visits_count = len(load_fact_visits())
            edrr_count = len(load_fact_edrr())
            
            st.markdown(f"- **SAE Records:** {sae_count:,}")
            st.markdown(f"- **Coding Records:** {coding_count:,}")
            st.markdown(f"- **Lab Issues:** {lab_count:,}")
            st.markdown(f"- **Missing Pages:** {pages_count:,}")
            st.markdown(f"- **Visits:** {visits_count:,}")
            st.markdown(f"- **EDRR Records:** {edrr_count:,}")
        except Exception as e:
            st.warning(f"Unable to load Silver layer: {e}")
    
    with col_bronze:
        st.markdown("### 🥉 Bronze Layer")
        st.markdown("Raw data ingested from 207 Excel files")
        st.markdown("- EDC Metrics")
        st.markdown("- SAE Dashboard")
        st.markdown("- Visit Tracker")
        st.markdown("- Lab Issues")
        st.markdown("- MedDRA/WHODrug")


# =============================================================================
# FOOTER
# =============================================================================

st.markdown("---")
st.markdown(
    "<div style='text-align: center; color: #666; font-size: 0.85rem;'>"
    "NEST 2.0 — Clinical Trial Data Intelligence Platform | "
    "Novartis Hackathon 2024"
    "</div>",
    unsafe_allow_html=True
)
