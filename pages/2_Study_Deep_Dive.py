"""
NEST 2.0 — Study Deep Dive (Dashboard v2.0)
Study-level analysis with site comparison and drill-down to sites.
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
    load_dim_study, load_dim_site, load_fact_sae, load_fact_edc_quality,
    get_study_sites, get_site_subjects, sanitize_for_display, get_dqi_config
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_site, navigate_to_subject,
    render_breadcrumb, get_selected_study, render_quick_nav_sidebar
)
from src.visualization.components.charts import gauge_chart, bar_chart, radar_chart, heatmap
from src.visualization.config import COLORS, DQI_COLORS, SIGNAL_COLORS, ISSUE_TYPES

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

# Page config
st.set_page_config(
    page_title="Study Deep Dive — NEST 2.0",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()


# =============================================================================
# COLLABORATION CONFIG (for issue dialog)
# =============================================================================

@st.cache_data
def _load_collab_config():
    with open('config/collaboration_config.yaml', 'r') as f:
        return yaml.safe_load(f)

_collab_cfg = _load_collab_config()


# =============================================================================
# CREATE SITE ISSUE DIALOG
# =============================================================================

@st.dialog("Create Site Issue", width="large")
def _open_site_issue_dialog(study_id: str, site_id: str, dqi: float, badge_text: str,
                            subjects: int,
                            worst_risk: str = "", iar_count: int = 0, pro_count: int = 0):
    """Issue creation dialog triggered from a site row in Study Deep Dive."""
    # Determine default signal/severity from governance risk
    if iar_count > 0:
        default_signal = "signal_dqi_critical"
        default_severity = "Critical"
    elif pro_count > 0:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "High"
    elif dqi < 50:
        default_signal = "signal_dqi_critical"
        default_severity = "Critical"
    elif dqi < 75:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "High"
    else:
        default_signal = "signal_dqi_needs_attention"
        default_severity = "Medium"

    signal_options = list(_collab_cfg['signal_display_names'].keys())
    default_signal_idx = signal_options.index(default_signal) if default_signal in signal_options else 0

    severity_options = _collab_cfg['severities']
    default_sev_idx = severity_options.index(default_severity) if default_severity in severity_options else 0

    role_options = _collab_cfg['roles']
    default_role_idx = role_options.index('Site Coordinator') if 'Site Coordinator' in role_options else 0

    # --- Summary ---
    st.markdown(f"### 📋 New Issue for **{site_id}** in {study_id}")
    _ctx_parts = [f"DQI: **{dqi:.1f}** ({badge_text})", f"👥 {subjects} subjects"]
    if iar_count > 0:
        _ctx_parts.append(f"🔴 {iar_count} IAR")
    if pro_count > 0:
        _ctx_parts.append(f"🟠 {pro_count} Proactive")
    if worst_risk and worst_risk in ('Critical', 'High'):
        _ctx_parts.append(f"⚠️ {worst_risk} Risk")
    st.markdown(" · ".join(_ctx_parts))
    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        sel_signal = st.selectbox(
            "Signal Type", options=signal_options,
            format_func=lambda x: _collab_cfg['signal_display_names'][x],
            index=default_signal_idx, key="dlg_site_signal"
        )
    with c2:
        sel_severity = st.selectbox(
            "Severity", options=severity_options,
            index=default_sev_idx, key="dlg_site_severity"
        )

    c3, c4 = st.columns(2)
    with c3:
        sel_role = st.selectbox(
            "Assign To", options=role_options,
            index=default_role_idx, key="dlg_site_role"
        )
    with c4:
        created_by = st.text_input("Created By", value="Study Lead", key="dlg_site_creator")

    note = st.text_area(
        "Note (optional)",
        value=(
            f"Issue raised from Study Deep Dive — {site_id} in {study_id}, "
            f"DQI {dqi:.1f} ({badge_text})"
            f"{', IAR subjects: ' + str(iar_count) if iar_count > 0 else ''}"
            f"{', Proactive: ' + str(pro_count) if pro_count > 0 else ''}."
        ),
        key="dlg_site_note"
    )

    st.divider()

    if st.button("✅ Confirm & Create Issue", type="primary", use_container_width=True, key="dlg_site_confirm"):
        issue_id = _create_issue_fn(
            subject_id=f"{study_id}_{site_id}_ALL",
            study_id=study_id,
            site_id=site_id,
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
    """Load all required data for Study Deep Dive."""
    studies = load_study_metrics()
    subjects = load_subject_metrics()
    sites = load_site_metrics()
    dim_study = load_dim_study()
    return studies, subjects, sites, dim_study


# Load data
try:
    studies_df, subjects_df, sites_df, dim_study_df = load_all_data()
    
    if studies_df.empty:
        st.error("⚠️ No study data available.")
        st.stop()
        
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    st.stop()


# =============================================================================
# SIDEBAR — STUDY SELECTOR
# =============================================================================

# Check if navigation was triggered from another page
if st.session_state.pop('_nav_triggered', False):
    # Clear widget keys to allow navigation context to take effect
    if 'study_selector' in st.session_state:
        del st.session_state['study_selector']

with st.sidebar:
    st.markdown("### 📚 Study Selection")
    
    # Get list of studies
    study_list = sorted(studies_df['study_id'].unique().tolist())
    
    # Check if study was pre-selected via navigation
    default_study = get_selected_study()
    default_idx = 0
    if default_study and default_study in study_list:
        default_idx = study_list.index(default_study)
    
    selected_study = st.selectbox(
        "Select Study",
        options=study_list,
        index=default_idx,
        key="study_selector"
    )
    
    # Update session state
    if selected_study:
        st.session_state.selected_study = selected_study
    
    st.markdown("---")
    
    # Quick stats for selected study
    if selected_study:
        study_row = studies_df[studies_df['study_id'] == selected_study].iloc[0]
        
        st.markdown("#### Quick Stats")
        st.metric("Avg DQI", f"{study_row.get('avg_dqi_score', 0):.1f}")
        st.metric("Subjects", f"{study_row.get('subject_count', 0):,}")
        st.metric("Sites", f"{study_row.get('site_count', 0):,}")
        
        # Signals
        flagged = study_row.get('flagged_subject_count', 0)
        st.metric("Flagged Subjects", f"{flagged:,}")


# =============================================================================
# MAIN CONTENT
# =============================================================================

st.markdown(f"# 📚 Study Deep Dive: {selected_study}")
st.markdown("*Comprehensive study analysis with site-level drill-down*")

# Breadcrumb
render_breadcrumb()

st.markdown("---")


# =============================================================================
# STUDY OVERVIEW
# =============================================================================

# Get study data
study_data = studies_df[studies_df['study_id'] == selected_study].iloc[0] if len(studies_df[studies_df['study_id'] == selected_study]) > 0 else None
study_subjects = subjects_df[subjects_df['study_id'] == selected_study]
study_sites = sites_df[sites_df['study_id'] == selected_study]

if study_data is None:
    st.error(f"No data found for study: {selected_study}")
    st.stop()


# === KPI ROW ===
st.markdown("### 📈 Study Performance Metrics")

col1, col2, col3, col4, col5, col6 = st.columns(6)

with col1:
    avg_dqi = study_data.get('avg_dqi_score', 0)
    st.metric("Avg DQI Score", f"{avg_dqi:.1f}")

with col2:
    st.metric("Total Subjects", f"{study_data.get('subject_count', 0):,}")

with col3:
    st.metric("Total Sites", f"{study_data.get('site_count', 0):,}")

with col4:
    flagged = study_data.get('flagged_subject_count', 0)
    total = study_data.get('subject_count', 1)
    flagged_pct = (flagged / total * 100) if total > 0 else 0
    st.metric("Flagged", f"{flagged:,}", delta=f"{flagged_pct:.1f}%", delta_color="inverse")

with col5:
    safety_alerts = study_data.get('safety_alerts', 0)
    st.metric("Safety Alerts", f"{safety_alerts:,}", delta_color="inverse")

with col6:
    open_queries = study_data.get('total_open_queries', 0)
    st.metric("Open Queries", f"{open_queries:,}")


st.markdown("---")


# =============================================================================
# ANALYSIS TABS
# =============================================================================

tab1, tab2, tab3, tab4 = st.tabs(["🏥 Site Comparison", "📊 DQI Analysis", "🔔 Signals & Issues", "👥 Subject List"])


# === TAB 1: SITE COMPARISON ===
with tab1:
    st.markdown("### Site Performance Ranking")
    
    if len(study_sites) > 0:
        site_ranking = study_sites.copy()

        # ── Merge governance signal intelligence at site level ──
        _gov_site_agg = None
        _has_site_gov = False
        if GOVERNANCE_AVAILABLE:
            _gov_df = load_governance_state()
            if _gov_df is not None and not _gov_df.empty:
                _gov_study = _gov_df[_gov_df['study_id'] == selected_study].copy()
                if not _gov_study.empty:
                    _gov_study['_iar'] = (_gov_study['intervention_priority'] == 'Immediate Action Required').astype(int)
                    _gov_study['_pro'] = (_gov_study['intervention_priority'] == 'Proactive Correction').astype(int)
                    _gov_study['_wat'] = (_gov_study['intervention_priority'] == 'Watchlist').astype(int)
                    _gov_site_agg = _gov_study.groupby('site_id').agg(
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
                    ).reset_index()
                    _gov_site_agg['site_priority_score'] = (
                        _gov_site_agg['iar_count'] * 4
                        + _gov_site_agg['proactive_count'] * 3
                        + _gov_site_agg['watchlist_count'] * 2
                    )
                    site_ranking = site_ranking.merge(_gov_site_agg, on='site_id', how='left')
                    site_ranking['site_priority_score'] = site_ranking['site_priority_score'].fillna(0)
                    _has_site_gov = True

        # Sort by governance priority (high first), DQI as tiebreaker
        if _has_site_gov and 'site_priority_score' in site_ranking.columns:
            site_ranking = site_ranking.sort_values(
                ['site_priority_score', 'avg_dqi_score'], ascending=[False, True]
            )
        else:
            site_ranking = site_ranking.sort_values('avg_dqi_score', ascending=False)
        
        # Create comparison chart
        col_chart, col_table = st.columns([1.4, 1])
        
        with col_chart:
            # Color by governance risk if available, else DQI category
            def _site_bar_color(row):
                if _has_site_gov and 'worst_risk' in row.index:
                    _rmap = {'Critical': '#dc3545', 'High': '#fd7e14', 'Medium': '#ffc107', 'Low': '#28a745'}
                    return _rmap.get(row.get('worst_risk', ''), '#17a2b8')
                dqi = row['avg_dqi_score']
                if dqi >= 90: return '#28a745'
                elif dqi >= 75: return '#17a2b8'
                elif dqi >= 50: return '#ffc107'
                else: return '#dc3545'

            site_ranking['color'] = site_ranking.apply(_site_bar_color, axis=1)

            _bar_text = site_ranking.apply(
                lambda r: f"{r['avg_dqi_score']:.1f}" + (
                    f" | IAR:{int(r.get('iar_count', 0))}" if _has_site_gov and r.get('iar_count', 0) > 0 else ""
                ),
                axis=1,
            )

            fig = go.Figure(go.Bar(
                x=site_ranking['avg_dqi_score'],
                y=site_ranking['site_id'],
                orientation='h',
                marker_color=site_ranking['color'],
                text=_bar_text,
                textposition='outside'
            ))
            
            _chart_title = "Site Rankings — Signal Intelligence Priority" if _has_site_gov else "Site DQI Scores"
            fig.update_layout(
                title=_chart_title,
                height=max(400, len(site_ranking) * 25),
                margin=dict(t=50, b=20, l=150, r=50),
                xaxis_title="DQI Score",
                xaxis=dict(range=[0, 105]),
                yaxis_title="",
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            # Add reference lines
            fig.add_vline(x=90, line_dash="dash", line_color="green", annotation_text="Excellent")
            fig.add_vline(x=75, line_dash="dash", line_color="orange")
            fig.add_vline(x=50, line_dash="dash", line_color="red")
            
            st.plotly_chart(fig, width='stretch')
        
        with col_table:
            _tbl_title = "##### Site Summary — Priority Order" if _has_site_gov else "##### Site Summary"
            st.markdown(_tbl_title)
            st.markdown("**Click a site to drill down — or create an issue →**")
            
            for idx, site in enumerate(site_ranking.itertuples()):
                site_id = site.site_id
                dqi = site.avg_dqi_score
                subjects = getattr(site, 'subject_count', 0)
                _iar_raw = getattr(site, 'iar_count', 0) if _has_site_gov else 0
                _pro_raw = getattr(site, 'proactive_count', 0) if _has_site_gov else 0
                _iar = int(_iar_raw) if pd.notna(_iar_raw) else 0
                _pro = int(_pro_raw) if pd.notna(_pro_raw) else 0
                _wrisk = getattr(site, 'worst_risk', '') if _has_site_gov else ''
                _wrisk = _wrisk if pd.notna(_wrisk) else ''
                
                # DQI badge text
                if dqi >= 90:
                    badge_text = "Excellent"
                    badge_class = "dqi-excellent"
                elif dqi >= 75:
                    badge_text = "Good"
                    badge_class = "dqi-good"
                elif dqi >= 50:
                    badge_text = "Attention"
                    badge_class = "dqi-attention"
                else:
                    badge_text = "Critical"
                    badge_class = "dqi-critical"

                # Column layout like Command Center: site, gov tags, DQI badge, issue btn, view btn
                if _has_site_gov:
                    col_site, col_gov, col_dqi, col_issue, col_btn = st.columns([2.5, 3, 2, 1.2, 1])
                else:
                    col_site, col_dqi, col_issue, col_btn = st.columns([3, 2, 1.2, 1])
                    col_gov = None

                with col_site:
                    st.markdown(f"**{site_id}** ({subjects} subj)")

                if col_gov is not None:
                    with col_gov:
                        _parts = []
                        if _iar > 0:
                            _parts.append(f'<span style="background:#dc3545;color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">🔴 {_iar} IAR</span>')
                        if _pro > 0:
                            _parts.append(f'<span style="background:#fd7e14;color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">🟠 {_pro} Pro</span>')
                        if _wrisk and _wrisk in ('Critical', 'High'):
                            _rclr = '#dc3545' if _wrisk == 'Critical' else '#fd7e14'
                            _parts.append(f'<span style="background:{_rclr};color:#fff;padding:1px 6px;border-radius:4px;font-size:0.78em">⚠️ {_wrisk}</span>')
                        if not _parts:
                            _parts.append('<span style="color:#28a745;font-size:0.78em">✅ Low Risk</span>')
                        st.markdown(' '.join(_parts), unsafe_allow_html=True)

                with col_dqi:
                    _badge_colors = {
                        'dqi-excellent': ('background:#d4edda;color:#155724', '🟢'),
                        'dqi-good': ('background:#d1ecf1;color:#0c5460', '🔵'),
                        'dqi-attention': ('background:#fff3cd;color:#856404', '🟡'),
                        'dqi-critical': ('background:#f8d7da;color:#721c24', '🔴'),
                    }
                    _bstyle, _bemoji = _badge_colors.get(badge_class, ('background:#d1ecf1;color:#0c5460', '🔵'))
                    st.markdown(
                        f'<span style="{_bstyle};padding:2px 8px;border-radius:12px;font-size:0.82em">{_bemoji} {dqi:.1f}</span>',
                        unsafe_allow_html=True
                    )

                with col_issue:
                    if st.button("🆕", key=f"iss_{idx}_{site_id}", help="Create Issue"):
                        _open_site_issue_dialog(
                            study_id=selected_study,
                            site_id=site_id,
                            dqi=dqi,
                            badge_text=badge_text,
                            subjects=int(subjects),
                            worst_risk=str(_wrisk),
                            iar_count=_iar,
                            pro_count=_pro,
                        )

                with col_btn:
                    if st.button("→", key=f"site_{idx}_{site_id}", help=f"View {site_id}"):
                        navigate_to_site(selected_study, site_id)
                        st.switch_page("pages/3_Site_Explorer.py")
    else:
        st.info("No site data available for this study")


# === TAB 2: DQI ANALYSIS ===
with tab2:
    st.markdown("### DQI Score Distribution")
    
    col_hist, col_gauge = st.columns([2, 1])
    
    with col_hist:
        if len(study_subjects) > 0 and 'dqi_score' in study_subjects.columns:
            fig = px.histogram(
                study_subjects,
                x='dqi_score',
                nbins=25,
                color_discrete_sequence=[COLORS['primary']]
            )
            
            fig.update_layout(
                title="Subject DQI Distribution",
                xaxis_title="DQI Score",
                yaxis_title="Number of Subjects",
                height=350,
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            # Add category lines
            fig.add_vline(x=90, line_dash="dash", line_color="green", annotation_text="Excellent")
            fig.add_vline(x=75, line_dash="dash", line_color="orange", annotation_text="Good")
            fig.add_vline(x=50, line_dash="dash", line_color="red", annotation_text="Critical")
            
            st.plotly_chart(fig, width='stretch')
    
    with col_gauge:
        st.markdown("##### Study DQI")
        avg_dqi = study_data.get('avg_dqi_score', 0)
        fig = gauge_chart(avg_dqi, title="Average DQI", height=250)
        st.plotly_chart(fig, width='stretch')
        
        # Category breakdown
        if len(study_subjects) > 0 and 'dqi_score' in study_subjects.columns:
            excellent = (study_subjects['dqi_score'] >= 90).sum()
            good = ((study_subjects['dqi_score'] >= 75) & (study_subjects['dqi_score'] < 90)).sum()
            attention = ((study_subjects['dqi_score'] >= 50) & (study_subjects['dqi_score'] < 75)).sum()
            critical = (study_subjects['dqi_score'] < 50).sum()
            
            st.markdown("##### Category Breakdown")
            st.markdown(f"- 🟢 Excellent: {excellent:,}")
            st.markdown(f"- 🔵 Good: {good:,}")
            st.markdown(f"- 🟡 Attention: {attention:,}")
            st.markdown(f"- 🔴 Critical: {critical:,}")
    
    st.markdown("---")
    
    # DQI Components Breakdown
    st.markdown("### DQI Components Analysis")
    
    if len(study_subjects) > 0:
        _dqi_cfg2 = get_dqi_config()
        _w2 = _dqi_cfg2['weights']
        _t2 = _dqi_cfg2['thresholds']

        component_cols = ['open_queries', 'signature_issues', 'sae_issues', 
                         'missing_pages', 'missing_visits', 'lab_issues', 'uncoded_terms',
                         'edrr_issues']
        
        available_components = [c for c in component_cols if c in study_subjects.columns]
        
        if available_components:
            component_sums = {col: study_subjects[col].sum() for col in available_components}
            
            # Build labels with weight %
            _comp_display = {
                'open_queries': 'Open Queries (20%)', 'signature_issues': 'Signature Issues (20%)',
                'sae_issues': 'SAE Issues (15%)', 'missing_pages': 'Missing Pages (10%)',
                'missing_visits': 'Missing Visits (10%)', 'lab_issues': 'Lab Issues (10%)',
                'uncoded_terms': 'Uncoded Terms (10%)', 'edrr_issues': 'EDRR Issues (5%)',
            }
            component_df = pd.DataFrame({
                'Component': [_comp_display.get(c, c.replace('_', ' ').title()) for c in available_components],
                'Total Issues': [component_sums[c] for c in available_components],
                'key': available_components
            }).sort_values('Total Issues', ascending=True)
            
            fig = go.Figure(go.Bar(
                x=component_df['Total Issues'],
                y=component_df['Component'],
                orientation='h',
                marker_color=COLORS['primary'],
                text=component_df['Total Issues'].apply(lambda x: f'{x:,.0f}'),
                textposition='outside'
            ))
            
            fig.update_layout(
                title="Issue Totals by Component (with DQI Weight)",
                height=350,
                margin=dict(t=50, b=20, l=200, r=50),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            st.plotly_chart(fig, width='stretch')

            # --- DQI Interpretation ---
            # Find top deductor by average penalty
            _avg_pen2 = {}
            for c in available_components:
                _mn = study_subjects[c].mean()
                _avg_pen2[c] = _w2.get(c, 0) * min(_mn / _t2.get(c, 1), 1.0) * 100
            _top_comp = max(_avg_pen2, key=_avg_pen2.get)
            _top_name = _comp_display.get(_top_comp, _top_comp)
            _attn_count = int(((study_subjects['dqi_score'] >= 50) & (study_subjects['dqi_score'] < 75)).sum()) if 'dqi_score' in study_subjects.columns else 0
            _crit_count = int((study_subjects['dqi_score'] < 50).sum()) if 'dqi_score' in study_subjects.columns else 0

            st.info(
                f"📊 **DQI Interpretation:** This study's DQI is primarily impacted by "
                f"**{_top_name}** (avg penalty -{_avg_pen2[_top_comp]:.1f} pts). "
                f"{_crit_count} subjects are Critical, {_attn_count} need attention."
            )


# === TAB 3: SIGNALS & ISSUES ===
with tab3:
    st.markdown("### Active Signals")
    
    if len(study_subjects) > 0:
        # Signal summary
        signal_cols = [col for col in study_subjects.columns if col.startswith('signal_')]
        
        if signal_cols:
            signal_counts = {}
            for col in signal_cols:
                count = study_subjects[col].sum()
                if count > 0:
                    name = col.replace('signal_', '').replace('_', ' ').title()
                    signal_counts[name] = count
            
            if signal_counts:
                col_signals, col_detail = st.columns([1, 2])
                
                with col_signals:
                    for signal_name, count in sorted(signal_counts.items(), key=lambda x: -x[1]):
                        severity = 'critical' if 'Safety' in signal_name or 'Critical' in signal_name else \
                                  'high' if 'High' in signal_name or 'Overdue' in signal_name else 'medium'
                        color = SIGNAL_COLORS.get(severity, '#666')
                        
                        st.markdown(f"""
                        <div style="background: #1E2530; border-left: 4px solid {color}; 
                                    padding: 8px 12px; margin: 5px 0; border-radius: 0 5px 5px 0; color: #E8EDF5;">
                            <strong>{signal_name}</strong>: {count:,} subjects
                        </div>
                        """, unsafe_allow_html=True)
                
                with col_detail:
                    st.markdown("##### Subjects with Signals")
                    
                    # Get flagged subjects
                    flagged_subjects = study_subjects[study_subjects.get('any_signal', False) == True].head(20)
                    
                    # Merge governance data if available for priority sorting + badges
                    gov_df = None
                    if GOVERNANCE_AVAILABLE:
                        gov_df = load_governance_state()
                    
                    if len(flagged_subjects) > 0:
                        # Merge priority data if governance available
                        if gov_df is not None and not gov_df.empty and 'subject_key' in flagged_subjects.columns:
                            gov_cols = ['subject_key', 'intervention_priority', 'priority_order',
                                        'data_readiness_category', 'risk_level']
                            gov_cols = [c for c in gov_cols if c in gov_df.columns]
                            flagged_subjects = flagged_subjects.merge(
                                gov_df[gov_cols], on='subject_key', how='left'
                            )
                            flagged_subjects = flagged_subjects.sort_values(
                                ['priority_order', 'dqi_score'], ascending=[True, True]
                            )
                        
                        for idx, row in flagged_subjects.iterrows():
                            subject_id = row.get('subject_id', 'N/A')
                            site_id = row.get('site_id', 'N/A')
                            dqi = row.get('dqi_score', 0)
                            
                            # Active signals for this subject
                            active_signals = []
                            for col in signal_cols:
                                if row.get(col, False):
                                    active_signals.append(col.replace('signal_', '').replace('_', ' ').title()[:15])
                            
                            col_subj, col_action = st.columns([4, 1])
                            with col_subj:
                                # Show priority badge if available
                                priority_badge = ""
                                if 'intervention_priority' in row.index and pd.notna(row.get('intervention_priority')):
                                    p = row['intervention_priority']
                                    p_color = get_priority_color(p)
                                    short_label = 'Action' if 'Immediate' in p else 'Proactive' if 'Proactive' in p else 'Watch' if 'Watch' in p else 'Routine'
                                    priority_badge = f' <span style="background:{p_color};color:white;padding:2px 8px;border-radius:10px;font-size:0.7rem;">{short_label}</span>'
                                st.markdown(f"**{subject_id}** ({site_id}) — DQI: {dqi:.1f}{priority_badge}", unsafe_allow_html=True)
                                st.caption(", ".join(active_signals[:3]))
                            with col_action:
                                if st.button("View", key=f"sig_{idx}"):
                                    navigate_to_subject(selected_study, site_id, subject_id)
                                    st.switch_page("pages/4_Subject_360.py")
                    else:
                        st.success("No flagged subjects")
            else:
                st.success("✅ No active signals in this study")
        else:
            st.info("Signal data not available")
    else:
        st.info("No subject data available")


# === TAB 4: SUBJECT LIST ===
with tab4:
    st.markdown("### Subject Directory")
    
    if len(study_subjects) > 0:
        # Filters
        col_filter1, col_filter2, col_filter3 = st.columns(3)
        
        with col_filter1:
            site_filter = st.multiselect(
                "Filter by Site",
                options=sorted(study_subjects['site_id'].unique()),
                key="site_filter"
            )
        
        with col_filter2:
            dqi_filter = st.selectbox(
                "Filter by DQI Category",
                options=["All", "Critical (<50)", "Needs Attention (50-74)", "Good (75-89)", "Excellent (≥90)"],
                key="dqi_filter"
            )
        
        with col_filter3:
            signal_filter = st.selectbox(
                "Filter by Signal",
                options=["All", "Flagged Only", "No Signals"],
                key="signal_filter"
            )
        
        # Apply filters
        filtered_subjects = study_subjects.copy()
        
        if site_filter:
            filtered_subjects = filtered_subjects[filtered_subjects['site_id'].isin(site_filter)]
        
        if dqi_filter != "All":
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
        
        st.markdown(f"**Showing {len(filtered_subjects):,} subjects**")
        
        # Display columns
        display_cols = ['subject_id', 'site_id', 'dqi_score']
        issue_cols = ['open_queries', 'signature_issues', 'sae_issues', 'missing_pages']
        
        for col in issue_cols:
            if col in filtered_subjects.columns:
                display_cols.append(col)
        
        if 'any_signal' in filtered_subjects.columns:
            display_cols.append('any_signal')
        
        # Sort by DQI
        display_df = filtered_subjects[display_cols].sort_values('dqi_score', ascending=True).head(100)
        
        # Color DQI
        def highlight_dqi(row):
            dqi = row['dqi_score']
            if dqi < 50:
                return ['background-color: #f8d7da; color: #721c24'] * len(row)  # Dark red text
            elif dqi < 75:
                return ['background-color: #fff3cd; color: #856404'] * len(row)  # Dark yellow text
            elif dqi < 90:
                return ['background-color: #d1ecf1; color: #0c5460'] * len(row)  # Dark cyan text
            else:
                return ['background-color: #d4edda; color: #155724'] * len(row)  # Dark green text
        
        styled_df = sanitize_for_display(display_df).style.apply(highlight_dqi, axis=1).format({
            'dqi_score': '{:.1f}'
        })
        
        st.dataframe(styled_df, width='stretch', height=400)
        
        # Subject quick view
        st.markdown("---")
        st.markdown("##### Quick Subject View")
        
        subject_select = st.selectbox(
            "Select subject to view details",
            options=filtered_subjects['subject_id'].tolist()[:100],
            key="subject_quick_view"
        )
        
        if subject_select:
            col_view, col_action = st.columns([4, 1])
            with col_view:
                subject_row = filtered_subjects[filtered_subjects['subject_id'] == subject_select].iloc[0]
                site_id = subject_row.get('site_id', 'N/A')
                st.markdown(f"**Subject:** {subject_select} | **Site:** {site_id} | **DQI:** {subject_row.get('dqi_score', 0):.1f}")
            with col_action:
                if st.button("Open Subject 360° →", key="open_subject_360"):
                    navigate_to_subject(selected_study, site_id, subject_select)
                    st.switch_page("pages/4_Subject_360.py")
    else:
        st.info("No subject data available for this study")


# =============================================================================
# FOOTER
# =============================================================================

st.markdown("---")
st.caption("NEST 2.0 — Study Deep Dive | Navigate to Site Explorer for detailed site analysis")
