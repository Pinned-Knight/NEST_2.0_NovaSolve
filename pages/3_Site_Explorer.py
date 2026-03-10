"""
NEST 2.0 — Site Explorer (Dashboard v2.0)
Site-level performance with subject listing and drill-down capability.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path

# Add project root to path (this file is in /pages, root is parent)
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Import from src.visualization modules
from src.visualization.utils.data_loader import (
    load_study_metrics, load_subject_metrics, load_site_metrics,
    load_dim_site, load_fact_sae, load_fact_edc_quality,
    get_site_subjects, sanitize_for_display, get_dqi_config
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_subject, navigate_to_study,
    render_breadcrumb, get_selected_study, get_selected_site
)
from src.visualization.components.charts import gauge_chart, radar_chart
from src.visualization.config import COLORS, DQI_COLORS, SIGNAL_COLORS

# Intervention Priority / Governance imports (graceful fallback)
GOVERNANCE_AVAILABLE = False
try:
    from src.transformation.intervention_priority import (
        load_governance_state, PRIORITY_ORDER, PRIORITY_COLORS,
        get_priority_color, get_readiness_color, get_risk_color,
    )
    GOVERNANCE_AVAILABLE = True
except ImportError:
    pass

# AI Module imports - now from root path
AI_AVAILABLE = False
AI_IMPORT_ERROR = None

try:
    from src.ai import get_gemini_client, SITE_SUMMARY_PROMPT, SUBJECT_PRIORITIZATION_PROMPT, build_site_context
    AI_AVAILABLE = True
except ImportError as e:
    AI_IMPORT_ERROR = str(e)

# Page config
st.set_page_config(
    page_title="Site Explorer — NEST 2.0",
    page_icon="📍",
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
def load_all_data():
    """Load all required data for Site Explorer."""
    studies = load_study_metrics()
    subjects = load_subject_metrics()
    sites = load_site_metrics()
    return studies, subjects, sites


# Load data
try:
    studies_df, subjects_df, sites_df = load_all_data()
    
    if sites_df.empty:
        st.error("⚠️ No site data available.")
        st.stop()
        
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    st.stop()


# =============================================================================
# SIDEBAR — STUDY & SITE SELECTORS
# =============================================================================

if st.session_state.pop('_nav_triggered', False):
    for key in ['site_study_selector', 'site_selector']:
        if key in st.session_state:
            del st.session_state[key]

with st.sidebar:
    st.markdown("### 📍 Site Selection")
    
    study_list = sorted(studies_df['study_id'].unique().tolist())
    
    default_study = get_selected_study()
    default_study_idx = 0
    if default_study and default_study in study_list:
        default_study_idx = study_list.index(default_study)
    
    selected_study = st.selectbox(
        "Select Study",
        options=study_list,
        index=default_study_idx,
        key="site_study_selector"
    )
    
    st.session_state.selected_study = selected_study
    
    study_sites = sites_df[sites_df['study_id'] == selected_study]
    site_list = sorted(study_sites['site_id'].unique().tolist())
    
    default_site = get_selected_site()
    default_site_idx = 0
    if default_site and default_site in site_list:
        default_site_idx = site_list.index(default_site)
    
    selected_site = st.selectbox(
        "Select Site",
        options=site_list,
        index=default_site_idx,
        key="site_selector"
    )
    
    st.session_state.selected_site = selected_site
    
    st.markdown("---")
    
    if st.button("← Back to Study", width='stretch'):
        st.switch_page("pages/2_Study_Deep_Dive.py")


# =============================================================================
# MAIN CONTENT
# =============================================================================

st.markdown(f"# 📍 Site Explorer: {selected_site}")
st.markdown(f"*Study: {selected_study}*")

render_breadcrumb()

st.markdown("---")


# =============================================================================
# SITE OVERVIEW
# =============================================================================

site_data = sites_df[(sites_df['study_id'] == selected_study) & (sites_df['site_id'] == selected_site)]
site_subjects = subjects_df[(subjects_df['study_id'] == selected_study) & (subjects_df['site_id'] == selected_site)]

# ── Merge governance signal intelligence into site_subjects ──
_GOV_MERGED = False
if GOVERNANCE_AVAILABLE:
    try:
        _gov_df = load_governance_state()
        if _gov_df is not None and not _gov_df.empty and 'subject_key' in site_subjects.columns:
            _gov_site = _gov_df[
                (_gov_df['study_id'] == selected_study) & (_gov_df['site_id'] == selected_site)
            ][['subject_key', 'intervention_priority', 'priority_order', 'risk_level',
               'worst_signal_type', 'active_signal_count', 'data_readiness_category']].copy()
            if not _gov_site.empty:
                site_subjects = site_subjects.merge(_gov_site, on='subject_key', how='left')
                site_subjects['priority_order'] = site_subjects['priority_order'].fillna(99).astype(int)
                _GOV_MERGED = True
    except Exception:
        pass

if len(site_data) == 0:
    st.error(f"No data found for site: {selected_site}")
    st.stop()

site_info = site_data.iloc[0]

# KPI ROW
st.markdown("### 📈 Site Performance Metrics")

col1, col2, col3, col4, col5, col6 = st.columns(6)

with col1:
    avg_dqi = site_info.get('avg_dqi_score', 0)
    st.metric("Site DQI", f"{avg_dqi:.1f}")

with col2:
    st.metric("Subjects", f"{site_info.get('subject_count', 0):,}")

with col3:
    flagged = site_info.get('flagged_count', 0)
    total = site_info.get('subject_count', 1)
    flagged_pct = (flagged / total * 100) if total > 0 else 0
    st.metric("Flagged", f"{flagged:,}", delta=f"{flagged_pct:.1f}%", delta_color="inverse")

with col4:
    safety = site_info.get('safety_alert_count', 0)
    st.metric("Safety Alerts", f"{safety:,}", delta_color="inverse")

with col5:
    queries = site_info.get('total_open_queries', 0)
    st.metric("Open Queries", f"{queries:,}")

with col6:
    signatures = site_info.get('total_signature_issues', 0)
    st.metric("Signature Issues", f"{signatures:,}")


# =============================================================================
# AI SITE HEALTH SUMMARY (Feature 1)
# =============================================================================

if AI_AVAILABLE:
    st.markdown("### 🤖 AI-Powered Site Analysis")
    
    client = get_gemini_client()
    
    if client.is_available():
        col_ai_btn, col_ai_space = st.columns([1, 3])
        
        with col_ai_btn:
            generate_summary = st.button(
                "🧠 Generate AI Summary",
                help="Get an AI-generated analysis of this site's health status",
                type="primary"
            )
        
        if generate_summary:
            with st.spinner("🔄 Analyzing site data with AI..."):
                site_context = {
                    'site_id': selected_site,
                    'study_id': selected_study,
                    'subject_count': int(site_info.get('subject_count', 0)),
                    'avg_dqi_score': float(site_info.get('avg_dqi_score', 0)),
                    'flagged_count': int(site_info.get('flagged_count', 0)),
                    'safety_alert_count': int(site_info.get('safety_alert_count', 0)),
                    'total_open_queries': int(site_info.get('total_open_queries', 0)),
                    'total_signature_issues': int(site_info.get('total_signature_issues', 0)),
                    'total_sae_count': int(site_info.get('total_sae_count', 0)),
                    'total_missing_pages': int(site_info.get('total_missing_pages', 0)),
                    'total_missing_visits': int(site_info.get('total_missing_visits', 0)),
                    'total_lab_issues': int(site_info.get('total_lab_issues', 0)),
                    'total_uncoded_terms': int(site_info.get('total_uncoded_terms', 0)),
                    'total_edrr_issues': int(site_info.get('total_edrr_issues', 0))
                }
                
                total_subjects = site_context['subject_count']
                if total_subjects > 0:
                    site_context['flagged_percentage'] = round(site_context['flagged_count'] / total_subjects * 100, 1)
                    site_context['queries_per_subject'] = round(site_context['total_open_queries'] / total_subjects, 2)
                else:
                    site_context['flagged_percentage'] = 0
                    site_context['queries_per_subject'] = 0
                
                summary = client.generate_site_summary(SITE_SUMMARY_PROMPT, site_context)
                
                if summary:
                    st.session_state[f'ai_summary_{selected_site}'] = summary
                else:
                    st.error("Failed to generate AI summary. Please try again.")
        
        if f'ai_summary_{selected_site}' in st.session_state:
            with st.container():
                st.markdown(
                    """
                    <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                                padding: 20px; border-radius: 10px; border-left: 4px solid #00d4ff; margin: 10px 0;">
                        <p style="color: #a0a0a0; font-size: 12px; margin-bottom: 10px;">
                            🤖 AI Analysis powered by Gemini
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                # Display the AI response as proper markdown
                st.markdown(st.session_state[f'ai_summary_{selected_site}'])
                
                if st.button("🗑️ Clear Summary", key="clear_ai_summary"):
                    del st.session_state[f'ai_summary_{selected_site}']
                    st.rerun()
    else:
        st.info("💡 **AI Analysis Unavailable** — Configure your Gemini API key in `.streamlit/secrets.toml`")
else:
    st.markdown("### 🤖 AI-Powered Site Analysis")
    if AI_IMPORT_ERROR:
        st.warning(f"⚠️ AI features disabled: {AI_IMPORT_ERROR}")
    else:
        st.info("💡 **AI Module Not Available**")


st.markdown("---")


# =============================================================================
# SITE ANALYSIS
# =============================================================================

col_gauge, col_components = st.columns([1, 2])

with col_gauge:
    st.markdown("### DQI Score")
    fig = gauge_chart(avg_dqi, title="Site Average", height=280)
    st.plotly_chart(fig, width='stretch')
    
    if avg_dqi >= 90:
        st.success("✅ Excellent — Site performing well")
    elif avg_dqi >= 75:
        st.info("🔵 Good — Minor improvements needed")
    elif avg_dqi >= 50:
        st.warning("⚠️ Needs Attention — Address flagged issues")
    else:
        st.error("🔴 Critical — Immediate action required")

with col_components:
    st.markdown("### Issue Breakdown")
    
    if len(site_subjects) > 0:
        _dqi_cfg3 = get_dqi_config()
        _w3 = _dqi_cfg3['weights']
        _t3 = _dqi_cfg3['thresholds']

        issue_cols = {
            'open_queries': f'Open Queries ({int(_w3.get("open_queries",0)*100)}%)',
            'signature_issues': f'Signature Issues ({int(_w3.get("signature_issues",0)*100)}%)',
            'sae_issues': f'SAE Issues ({int(_w3.get("sae_issues",0)*100)}%)',
            'missing_pages': f'Missing Pages ({int(_w3.get("missing_pages",0)*100)}%)',
            'missing_visits': f'Missing Visits ({int(_w3.get("missing_visits",0)*100)}%)',
            'lab_issues': f'Lab Issues ({int(_w3.get("lab_issues",0)*100)}%)',
            'uncoded_terms': f'Uncoded Terms ({int(_w3.get("uncoded_terms",0)*100)}%)',
            'edrr_issues': f'EDRR Issues ({int(_w3.get("edrr_issues",0)*100)}%)'
        }
        
        issue_data = []
        _avail_keys3 = []
        for col, name in issue_cols.items():
            if col in site_subjects.columns:
                total = site_subjects[col].sum()
                issue_data.append({'Issue Type': name, 'Total': total, 'key': col})
                _avail_keys3.append(col)
        
        if issue_data:
            issue_df = pd.DataFrame(issue_data)
            issue_df = issue_df.sort_values('Total', ascending=True)
            
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=issue_df['Total'],
                y=issue_df['Issue Type'],
                orientation='h',
                marker_color=COLORS['primary'],
                text=issue_df['Total'].apply(lambda x: f'{x:,.0f}'),
                textposition='outside'
            ))
            
            fig.update_layout(
                title="Issue Totals by Component (with DQI Weight)",
                height=350,
                margin=dict(t=50, b=20, l=200, r=50),
                xaxis_title="Count",
                yaxis_title="",
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                showlegend=False
            )
            
            st.plotly_chart(fig, width='stretch')

            # --- DQI Interpretation ---
            _avg_pen3 = {}
            for c in _avail_keys3:
                _mn = site_subjects[c].mean()
                _avg_pen3[c] = _w3.get(c, 0) * min(_mn / _t3.get(c, 1), 1.0) * 100
            _top_c3 = max(_avg_pen3, key=_avg_pen3.get)
            _top_n3 = issue_cols.get(_top_c3, _top_c3)
            _attn3 = int(((site_subjects['dqi_score'] >= 50) & (site_subjects['dqi_score'] < 75)).sum()) if 'dqi_score' in site_subjects.columns else 0
            _crit3 = int((site_subjects['dqi_score'] < 50).sum()) if 'dqi_score' in site_subjects.columns else 0

            st.info(
                f"📊 **DQI Interpretation:** This site's quality is primarily impacted by "
                f"**{_top_n3}** (avg penalty −{_avg_pen3[_top_c3]:.1f} pts). "
                f"{_crit3} subjects Critical, {_attn3} need attention."
            )
        else:
            st.info("No issue data available")
    else:
        st.info("No subjects enrolled at this site")


# --- Site Quality Profile (Radar Chart) ---
if len(site_subjects) > 0:
    _dqi_cfg3r = get_dqi_config()
    _w3r = _dqi_cfg3r['weights']
    _t3r = _dqi_cfg3r['thresholds']
    _radar_cats3 = []
    _radar_vals3 = []
    for c in ['open_queries', 'signature_issues', 'sae_issues', 'missing_pages',
              'missing_visits', 'lab_issues', 'uncoded_terms', 'edrr_issues']:
        if c in site_subjects.columns:
            _radar_cats3.append(c.replace('_', ' ').title())
            _radar_vals3.append(site_subjects[c].mean())
    if _radar_cats3:
        _radar_max3 = max(max(_radar_vals3), 1)
        st.markdown("### 🕸️ Site Quality Profile")
        _rfig3 = radar_chart(
            categories=_radar_cats3,
            values=_radar_vals3,
            title=f"Site Quality Profile (lower = better)",
            max_value=_radar_max3,
            height=380
        )
        _rfig3.update_layout(paper_bgcolor='white', font_color='#333333')
        st.plotly_chart(_rfig3, width='stretch')

st.markdown("---")


# =============================================================================
# SUBJECT LIST
# =============================================================================

st.markdown("### 👥 Enrolled Subjects")

# =============================================================================
# AI SUBJECT PRIORITIZATION (Feature 2)
# =============================================================================

if AI_AVAILABLE and len(site_subjects) > 0:
    client = get_gemini_client()
    
    if client.is_available():
        if 'any_signal' in site_subjects.columns:
            flagged_subjects = site_subjects[site_subjects['any_signal'] == True]
        else:
            signal_cols = [col for col in site_subjects.columns if col.startswith('signal_')]
            if signal_cols:
                flagged_subjects = site_subjects[site_subjects[signal_cols].any(axis=1)]
            else:
                flagged_subjects = pd.DataFrame()
        
        if len(flagged_subjects) > 0:
            st.markdown("#### 🤖 AI-Powered Subject Prioritization")
            
            col_pri_btn, col_pri_info = st.columns([1, 3])
            
            with col_pri_btn:
                generate_prioritization = st.button(
                    "📊 Prioritize Subjects",
                    help="AI will rank flagged subjects by urgency",
                    type="secondary",
                    key="prioritize_btn"
                )
            
            with col_pri_info:
                st.caption(f"🔍 {len(flagged_subjects)} subjects with active signals")
            
            if generate_prioritization:
                with st.spinner("🔄 Analyzing subjects..."):
                    subjects_for_ai = flagged_subjects.nsmallest(15, 'dqi_score')
                    
                    subjects_data = []
                    for _, row in subjects_for_ai.iterrows():
                        active_signals = []
                        for col in row.index:
                            if col.startswith('signal_') and row.get(col, False):
                                active_signals.append(col)
                        
                        subject_context = {
                            'subject_id': str(row.get('subject_id', 'Unknown')),
                            'dqi_score': round(float(row.get('dqi_score', 0)), 1),
                            'dqi_category': row.get('dqi_category', 'Unknown'),
                            'signals': active_signals,
                            'open_queries': int(row.get('open_queries', 0)),
                            'signature_issues': int(row.get('signature_issues', 0)),
                            'sae_issues': int(row.get('sae_issues', 0)),
                            'missing_pages': int(row.get('missing_pages', 0)),
                            'missing_visits': int(row.get('missing_visits', 0)),
                            'lab_issues': int(row.get('lab_issues', 0)),
                            'uncoded_terms': int(row.get('uncoded_terms', 0)),
                            'edrr_issues': int(row.get('edrr_issues', 0))
                        }
                        subjects_data.append(subject_context)
                    
                    prioritization = client.generate_subject_prioritization(
                        SUBJECT_PRIORITIZATION_PROMPT,
                        selected_site,
                        subjects_data
                    )
                    
                    if prioritization and not prioritization.startswith("⚠️"):
                        st.session_state[f'ai_prioritization_{selected_site}'] = prioritization
                    else:
                        st.error(prioritization or "Failed to generate prioritization.")
            
            if f'ai_prioritization_{selected_site}' in st.session_state:
                with st.container():
                    st.markdown(
                        """
                        <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                                    padding: 20px; border-radius: 10px; border-left: 4px solid #ff6b6b; margin: 10px 0;">
                            <p style="color: #a0a0a0; font-size: 12px; margin-bottom: 10px;">
                                🤖 AI Subject Prioritization powered by Gemini
                            </p>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                    # Display the AI response as proper markdown
                    st.markdown(st.session_state[f'ai_prioritization_{selected_site}'])
                    
                    if st.button("🗑️ Clear Prioritization", key="clear_prioritization"):
                        del st.session_state[f'ai_prioritization_{selected_site}']
                        st.rerun()
            
            st.markdown("---")
        else:
            st.caption("ℹ️ No flagged subjects to prioritize at this site.")
    else:
        st.info("💡 Configure your Gemini API key to enable AI prioritization.")

if len(site_subjects) > 0:
    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    
    with col_f1:
        dqi_filter = st.selectbox(
            "DQI Category",
            ["All", "Critical (<50)", "Needs Attention (50-74)", "Good (75-89)", "Excellent (≥90)"],
            key="site_dqi_filter"
        )
    
    with col_f2:
        signal_filter = st.selectbox(
            "Signal Status",
            ["All", "Flagged Only", "No Signals"],
            key="site_signal_filter"
        )

    with col_f3:
        # Priority filter — only show if governance merged
        _priority_opts = ["All"]
        if _GOV_MERGED and 'intervention_priority' in site_subjects.columns:
            _priority_opts += ["Immediate Action Required", "Proactive Correction", "Watchlist", "Routine Monitoring"]
        priority_filter = st.selectbox(
            "Priority Tier" if _GOV_MERGED else "Priority Tier (N/A)",
            _priority_opts,
            key="site_priority_filter",
            disabled=(not _GOV_MERGED),
        )
    
    with col_f4:
        _sort_opts = ["Priority (Highest First)", "DQI (Low to High)", "DQI (High to Low)", "Subject ID"] if _GOV_MERGED else ["DQI (Low to High)", "DQI (High to Low)", "Subject ID"]
        sort_by = st.selectbox(
            "Sort By",
            _sort_opts,
            key="site_sort"
        )
    
    filtered_subjects = site_subjects.copy()
    
    # Priority filter
    if _GOV_MERGED and priority_filter != "All" and 'intervention_priority' in filtered_subjects.columns:
        filtered_subjects = filtered_subjects[filtered_subjects['intervention_priority'] == priority_filter]

    if dqi_filter != "All" and 'dqi_score' in filtered_subjects.columns:
        if "Critical" in dqi_filter:
            filtered_subjects = filtered_subjects[filtered_subjects['dqi_score'] < 50]
        elif "Needs Attention" in dqi_filter:
            filtered_subjects = filtered_subjects[(filtered_subjects['dqi_score'] >= 50) & (filtered_subjects['dqi_score'] < 75)]
        elif "Good" in dqi_filter:
            filtered_subjects = filtered_subjects[(filtered_subjects['dqi_score'] >= 75) & (filtered_subjects['dqi_score'] < 90)]
        elif "Excellent" in dqi_filter:
            filtered_subjects = filtered_subjects[filtered_subjects['dqi_score'] >= 90]
    
    if signal_filter == "Flagged Only" and 'any_signal' in filtered_subjects.columns:
        filtered_subjects = filtered_subjects[filtered_subjects['any_signal'] == True]
    elif signal_filter == "No Signals" and 'any_signal' in filtered_subjects.columns:
        filtered_subjects = filtered_subjects[filtered_subjects['any_signal'] == False]
    
    # Sorting
    if "Priority" in sort_by and _GOV_MERGED and 'priority_order' in filtered_subjects.columns:
        filtered_subjects = filtered_subjects.sort_values(['priority_order', 'dqi_score'], ascending=[True, True])
    elif 'dqi_score' in filtered_subjects.columns:
        if "Low to High" in sort_by:
            filtered_subjects = filtered_subjects.sort_values('dqi_score', ascending=True)
        elif "High to Low" in sort_by:
            filtered_subjects = filtered_subjects.sort_values('dqi_score', ascending=False)
        else:
            filtered_subjects = filtered_subjects.sort_values('subject_id')
    
    st.markdown(f"**Showing {len(filtered_subjects):,} of {len(site_subjects):,} subjects**")
    
    subjects_per_row = 3
    subject_list = filtered_subjects.head(30).to_dict('records')
    
    for i in range(0, len(subject_list), subjects_per_row):
        row_subjects = subject_list[i:i+subjects_per_row]
        cols = st.columns(subjects_per_row)
        
        for j, subject in enumerate(row_subjects):
            with cols[j]:
                subject_id = subject.get('subject_id', 'N/A')
                dqi = subject.get('dqi_score', 0)
                flagged = subject.get('any_signal', False)

                # Governance priority context
                _priority = subject.get('intervention_priority', '') if _GOV_MERGED else ''
                _risk = subject.get('risk_level', '') if _GOV_MERGED else ''

                # Background color — prioritize governance risk, fallback to DQI
                if _GOV_MERGED and _priority:
                    _prio_bg = {
                        'Immediate Action Required': '#f8d7da',
                        'Proactive Correction': '#ffe5d0',
                        'Watchlist': '#fff3cd',
                        'Routine Monitoring': '#d4edda',
                    }
                    bg_color = _prio_bg.get(_priority, '#d1ecf1')
                else:
                    if dqi >= 90:
                        bg_color = '#d4edda'
                    elif dqi >= 75:
                        bg_color = '#d1ecf1'
                    elif dqi >= 50:
                        bg_color = '#fff3cd'
                    else:
                        bg_color = '#f8d7da'

                # Badge — governance priority badge if available
                if _GOV_MERGED and _priority:
                    _prio_badge = {
                        'Immediate Action Required': '🔴',
                        'Proactive Correction': '🟠',
                        'Watchlist': '🟡',
                        'Routine Monitoring': '🟢',
                    }
                    badge = _prio_badge.get(_priority, '🔵')
                else:
                    if dqi >= 90:
                        badge = '🟢'
                    elif dqi >= 75:
                        badge = '🔵'
                    elif dqi >= 50:
                        badge = '🟡'
                    else:
                        badge = '🔴'
                
                flag_icon = ' ⚠️' if flagged else ''

                # Build card HTML with governance context
                _info_line = f"DQI: {dqi:.1f}"
                if _GOV_MERGED and _priority:
                    _short_prio = {'Immediate Action Required': 'IAR', 'Proactive Correction': 'Proactive', 'Watchlist': 'Watchlist', 'Routine Monitoring': 'Routine'}
                    _info_line += f" · {_short_prio.get(_priority, _priority)}"
                if _GOV_MERGED and _risk and _risk in ('Critical', 'High'):
                    _info_line += f" · {_risk} Risk"

                st.markdown(
                    f'<div style="background: {bg_color}; padding: 12px; border-radius: 8px; margin-bottom: 10px; border: 1px solid rgba(0,0,0,0.1); color: #1a1a1a;"><strong>{badge} {subject_id}</strong>{flag_icon}<br/><small>{_info_line}</small></div>',
                    unsafe_allow_html=True
                )
                
                if st.button("View Details", key=f"subj_{subject_id}", width='stretch'):
                    navigate_to_subject(selected_study, selected_site, subject_id)
                    st.switch_page("pages/4_Subject_360.py")
    
    if len(filtered_subjects) > 30:
        st.info(f"Showing first 30 of {len(filtered_subjects)} subjects.")
    
    st.markdown("---")
    
    with st.expander("📋 View Full Subject Table", expanded=False):
        display_cols = ['subject_id', 'dqi_score']

        # Add governance columns if available
        if _GOV_MERGED:
            for gc in ['intervention_priority', 'risk_level']:
                if gc in filtered_subjects.columns:
                    display_cols.append(gc)

        optional_cols = ['open_queries', 'signature_issues', 'sae_issues', 
                        'missing_pages', 'lab_issues', 'any_signal']
        for col in optional_cols:
            if col in filtered_subjects.columns:
                display_cols.append(col)
        
        st.dataframe(
            sanitize_for_display(filtered_subjects[display_cols]).style.format({'dqi_score': '{:.1f}'}),
            width='stretch',
            height=400
        )
else:
    st.info("No subjects enrolled at this site")


# =============================================================================
# SIGNAL SUMMARY
# =============================================================================

st.markdown("---")
st.markdown("### 🚨 Active Signals at Site")

if len(site_subjects) > 0:
    signal_cols = [col for col in site_subjects.columns if col.startswith('signal_')]
    
    if signal_cols:
        col_signals, col_affected = st.columns([1, 2])
        
        with col_signals:
            signal_summary = {}
            for col in signal_cols:
                count = site_subjects[col].sum()
                if count > 0:
                    name = col.replace('signal_', '').replace('_', ' ').title()
                    signal_summary[name] = count
            
            if signal_summary:
                for signal, count in sorted(signal_summary.items(), key=lambda x: -x[1]):
                    severity = 'critical' if 'Safety' in signal or 'Critical' in signal else \
                              'high' if 'High' in signal or 'Overdue' in signal else 'medium'
                    color = SIGNAL_COLORS.get(severity, '#666')
                    
                    st.markdown(f"""
                    <div style="border-left: 4px solid {color}; padding: 8px; margin: 5px 0; 
                                background: #1E2530; border-radius: 0 5px 5px 0; color: #E8EDF5;">
                        <strong>{signal}</strong>: {count} subject(s)
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.success("✅ No active signals")
        
        with col_affected:
            st.markdown("##### Affected Subjects")
            
            if 'any_signal' in site_subjects.columns:
                flagged = site_subjects[site_subjects['any_signal'] == True].head(10)
            else:
                flagged = pd.DataFrame()
            
            if len(flagged) > 0:
                for idx, row in flagged.iterrows():
                    subject_id = row['subject_id']
                    dqi = row.get('dqi_score', 0)
                    
                    active = []
                    for col in signal_cols:
                        if row.get(col, False):
                            active.append(col.replace('signal_', '').replace('_', ' ')[:12])
                    
                    col_info, col_btn = st.columns([4, 1])
                    with col_info:
                        st.markdown(f"**{subject_id}** — DQI: {dqi:.1f}")
                        st.caption(", ".join(active[:3]))
                    with col_btn:
                        if st.button("→", key=f"flag_{idx}"):
                            navigate_to_subject(selected_study, selected_site, subject_id)
                            st.switch_page("pages/4_Subject_360.py")
            else:
                st.success("No flagged subjects at this site")
    else:
        st.info("Signal data not available")
else:
    st.info("No subject data to analyze")


st.markdown("---")
st.caption("NEST 2.0 — Site Explorer | Click on a subject to view complete 360° profile")
