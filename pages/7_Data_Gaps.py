"""
NEST 2.0 — Data Gaps Explorer (Dashboard v2.0)
Explore missing pages, visits, lab issues, and EDRR records.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path

# Add parent directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import (
    load_study_metrics, load_subject_metrics,
    load_fact_missing_pages, load_fact_visits,
    load_fact_lab_issues, load_fact_edrr,
    sanitize_for_display
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_subject, render_breadcrumb
)
from src.visualization.config import COLORS

# AI Agent imports
AI_AVAILABLE = False
AI_IMPORT_ERROR = None
try:
    from src.ai import get_gemini_client, DATA_GAP_ISSUE_TRIAGE_PROMPT
    AI_AVAILABLE = True
except ImportError as e:
    AI_IMPORT_ERROR = str(e)

# Issue creation import
try:
    from src.collaboration import create_issue as _create_issue_fn
    COLLAB_AVAILABLE = True
except ImportError:
    COLLAB_AVAILABLE = False

# Page config
st.set_page_config(
    page_title="Data Gaps Explorer — NEST 2.0",
    page_icon="📄",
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
def load_gap_data():
    """Load all data gap fact tables."""
    missing_pages = load_fact_missing_pages()
    visits = load_fact_visits()
    lab_issues = load_fact_lab_issues()
    edrr = load_fact_edrr()
    return missing_pages, visits, lab_issues, edrr


# Load data
try:
    pages_df, visits_df, lab_df, edrr_df = load_gap_data()
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    pages_df = pd.DataFrame()
    visits_df = pd.DataFrame()
    lab_df = pd.DataFrame()
    edrr_df = pd.DataFrame()


# =============================================================================
# HEADER
# =============================================================================

st.markdown("# 📄 Data Gaps Explorer")
st.markdown("*Explore missing pages, visits, lab data issues, and EDRR reconciliation records*")

render_breadcrumb()

st.markdown("---")


# =============================================================================
# OVERVIEW METRICS
# =============================================================================

st.markdown("### 📈 Data Gaps Overview")

col1, col2, col3, col4 = st.columns(4)

with col1:
    count = len(pages_df)
    st.metric("📄 Missing Pages", f"{count:,}", help="Total missing CRF page records")
    
with col2:
    count = len(visits_df)
    st.metric("📅 Visit Issues", f"{count:,}", help="Total visit tracking issues")
    
with col3:
    count = len(lab_df)
    st.metric("🧪 Lab Issues", f"{count:,}", help="Total lab data quality issues")
    
with col4:
    count = len(edrr_df)
    st.metric("🔄 EDRR Records", f"{count:,}", help="Third-party data reconciliation records")


# =============================================================================
# AI AGENT: INTELLIGENT ISSUE TRIAGE
# =============================================================================

if AI_AVAILABLE and COLLAB_AVAILABLE:
    with st.expander("🤖 **AI Agent: Intelligent Issue Triage**", expanded=False):
        st.markdown("""
        <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                    padding: 15px; border-radius: 10px; border-left: 4px solid #667eea; margin-bottom: 15px;">
            <p style="color: #a0a0a0; font-size: 0.9em; margin: 0;">
                <strong>🧠 Agentic AI</strong> — The AI Agent analyzes all data gaps, reasons about severity and impact, 
                and <em>decides</em> which gaps warrant formal issues. It then generates intelligent issue recommendations 
                with context-aware severity, assignee, and rationale.
            </p>
        </div>
        """, unsafe_allow_html=True)

        _ai_col1, _ai_col2 = st.columns([1, 2])

        with _ai_col1:
            _run_triage = st.button(
                "🚀 Run AI Triage Agent",
                type="primary",
                use_container_width=True,
                help="AI will analyze gaps, reason about priorities, and recommend issues to create"
            )

        if _run_triage:
            # Build data gaps context for AI
            _gap_summary = {
                "missing_pages": {
                    "total_count": len(pages_df),
                    "by_study": pages_df.groupby('study_id').size().to_dict() if len(pages_df) > 0 else {},
                    "by_site": pages_df.groupby('site_id').size().head(10).to_dict() if len(pages_df) > 0 else {},
                },
                "visit_issues": {
                    "total_count": len(visits_df),
                    "by_study": visits_df.groupby('study_id').size().to_dict() if len(visits_df) > 0 and 'study_id' in visits_df.columns else {},
                },
                "lab_issues": {
                    "total_count": len(lab_df),
                    "by_study": lab_df.groupby('study_id').size().to_dict() if len(lab_df) > 0 and 'study_id' in lab_df.columns else {},
                    "by_site": lab_df.groupby('site_id').size().head(10).to_dict() if len(lab_df) > 0 and 'site_id' in lab_df.columns else {},
                },
                "edrr_records": {
                    "total_count": len(edrr_df),
                    "by_study": edrr_df.groupby('study_id').size().to_dict() if len(edrr_df) > 0 and 'study_id' in edrr_df.columns else {},
                },
                "total_gaps": len(pages_df) + len(visits_df) + len(lab_df) + len(edrr_df),
            }

            with st.spinner("🤖 AI Agent analyzing data gaps... (Perceiving → Reasoning → Deciding)"):
                client = get_gemini_client()
                _ai_issues = client.triage_data_gaps_for_issues(DATA_GAP_ISSUE_TRIAGE_PROMPT, _gap_summary)

            # Store in session state
            st.session_state['ai_triage_results'] = _ai_issues
            st.session_state['ai_triage_timestamp'] = pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')

        # Display results if available
        if 'ai_triage_results' in st.session_state:
            _ai_issues = st.session_state['ai_triage_results']
            _timestamp = st.session_state.get('ai_triage_timestamp', 'Unknown')

            st.markdown(f"**Last Analysis:** {_timestamp}")
            st.divider()

            # Check for errors
            if len(_ai_issues) == 1 and 'error' in _ai_issues[0]:
                st.error(_ai_issues[0]['error'])
            elif len(_ai_issues) == 0:
                st.success("✅ **AI Agent Decision:** No data gaps warrant formal issues at this time.")
                st.info("The agent analyzed all gaps and determined none meet the severity threshold for escalation.")
            else:
                st.markdown(f"### 📋 AI Recommends **{len(_ai_issues)} Issue(s)**")
                st.caption("Review the AI's reasoning below. Accept to create issues, or dismiss.")

                # Track which issues user wants to create
                _issues_to_create = []

                for i, issue in enumerate(_ai_issues):
                    _sev_color = {'Critical': '#dc3545', 'High': '#fd7e14', 'Medium': '#ffc107', 'Low': '#28a745'}.get(issue.get('severity', ''), '#6c757d')

                    with st.container():
                        st.markdown(f"""
                        <div style="background: #1E2530; padding: 15px; border-radius: 8px; border-left: 4px solid {_sev_color}; margin-bottom: 10px;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-weight: bold; color: #E8EDF5;">
                                    #{i+1} — {issue.get('study_id', 'N/A')} / {issue.get('site_id', 'N/A')}
                                </span>
                                <span style="background: {_sev_color}; color: white; padding: 2px 10px; border-radius: 12px; font-size: 0.85em;">
                                    {issue.get('severity', 'Unknown')}
                                </span>
                            </div>
                            <p style="color: #a0a0a0; margin: 8px 0 4px 0; font-size: 0.9em;">
                                <strong>Signal:</strong> {issue.get('signal_type', 'N/A').replace('signal_', '').replace('_', ' ').title()}
                                &nbsp;|&nbsp; <strong>Assign To:</strong> {issue.get('assigned_to', 'N/A')}
                            </p>
                            <p style="color: #c0c0c0; margin: 4px 0; font-size: 0.9em;">
                                <strong>🧠 AI Rationale:</strong> {issue.get('rationale', 'No rationale provided')}
                            </p>
                            <p style="color: #80d4ff; margin: 4px 0; font-size: 0.9em;">
                                <strong>📌 Action:</strong> {issue.get('recommended_action', 'Review and address')}
                            </p>
                        </div>
                        """, unsafe_allow_html=True)

                        _accept = st.checkbox(f"Accept Issue #{i+1}", value=True, key=f"ai_issue_accept_{i}")
                        if _accept:
                            _issues_to_create.append(issue)

                st.divider()

                _create_col1, _create_col2, _create_col3 = st.columns([2, 1, 1])

                with _create_col1:
                    st.markdown(f"**{len(_issues_to_create)} issue(s) selected for creation**")

                with _create_col2:
                    if st.button("✅ Create Selected Issues", type="primary", disabled=len(_issues_to_create) == 0):
                        _created_count = 0
                        _created_ids = []

                        with st.spinner("Creating issues..."):
                            for issue in _issues_to_create:
                                try:
                                    _issue_id = _create_issue_fn(
                                        subject_id=f"{issue.get('study_id', 'UNKNOWN')}_{issue.get('site_id', 'ALL')}_GAP",
                                        study_id=issue.get('study_id', 'UNKNOWN'),
                                        site_id=issue.get('site_id', 'ALL'),
                                        signal_type=issue.get('signal_type', 'signal_dqi_needs_attention'),
                                        severity=issue.get('severity', 'Medium'),
                                        assigned_to=issue.get('assigned_to', 'Data Manager'),
                                        created_by="AI Agent",
                                        initial_note=f"[AI Triage] {issue.get('rationale', '')} — Recommended Action: {issue.get('recommended_action', 'Review')}",
                                    )
                                    _created_count += 1
                                    _created_ids.append(_issue_id)
                                except Exception as e:
                                    st.error(f"Failed to create issue: {e}")

                        if _created_count > 0:
                            st.success(f"✅ Created {_created_count} issue(s): {', '.join(_created_ids)}")
                            st.balloons()
                            # Clear results after creation
                            del st.session_state['ai_triage_results']
                            st.rerun()

                with _create_col3:
                    if st.button("🗑️ Dismiss All"):
                        del st.session_state['ai_triage_results']
                        st.rerun()

elif not AI_AVAILABLE:
    st.info("💡 **AI Agent** — Configure your Gemini API key in `.streamlit/secrets.toml` to enable intelligent issue triage.")

st.markdown("---")


# =============================================================================
# TABS FOR EACH GAP TYPE
# =============================================================================

tab_pages, tab_visits, tab_lab, tab_edrr = st.tabs([
    "📄 Missing Pages",
    "📅 Visit Issues",
    "🧪 Lab Issues",
    "🔄 EDRR"
])


# === MISSING PAGES TAB ===
with tab_pages:
    st.markdown("### Missing CRF Pages")
    
    if len(pages_df) > 0:
        # Sidebar filters (inline)
        col_f1, col_f2, col_f3 = st.columns(3)
        
        with col_f1:
            study_list = ["All"] + sorted(pages_df['study_id'].unique().tolist())
            pages_study = st.selectbox("Study", study_list, key="pages_study")
        
        with col_f2:
            if pages_study != "All":
                site_options = pages_df[pages_df['study_id'] == pages_study]['site_id'].unique()
            else:
                site_options = pages_df['site_id'].unique()
            site_list = ["All"] + sorted(site_options.tolist())
            pages_site = st.selectbox("Site", site_list, key="pages_site")
        
        with col_f3:
            if 'page_name' in pages_df.columns:
                page_list = ["All"] + sorted(pages_df['page_name'].dropna().unique().tolist())
                pages_page = st.selectbox("Page Type", page_list, key="pages_type")
            else:
                pages_page = "All"
        
        # Apply filters
        filtered = pages_df.copy()
        if pages_study != "All":
            filtered = filtered[filtered['study_id'] == pages_study]
        if pages_site != "All":
            filtered = filtered[filtered['site_id'] == pages_site]
        if pages_page != "All" and 'page_name' in filtered.columns:
            filtered = filtered[filtered['page_name'] == pages_page]
        
        st.markdown(f"**{len(filtered):,} missing page records**")
        
        # Charts
        col_chart1, col_chart2 = st.columns(2)
        
        with col_chart1:
            study_counts = filtered.groupby('study_id').size().reset_index(name='count')
            study_counts = study_counts.sort_values('count', ascending=True)
            
            fig = go.Figure(go.Bar(
                x=study_counts['count'],
                y=study_counts['study_id'],
                orientation='h',
                marker_color=COLORS['warning']
            ))
            fig.update_layout(
                title="Missing Pages by Study",
                height=300,
                margin=dict(t=40, b=20, l=120, r=20),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            st.plotly_chart(fig, width='stretch')
        
        with col_chart2:
            if 'page_name' in filtered.columns:
                page_counts = filtered['page_name'].value_counts().head(10).reset_index()
                page_counts.columns = ['page_name', 'count']
                
                fig = go.Figure(go.Bar(
                    x=page_counts['count'],
                    y=page_counts['page_name'],
                    orientation='h',
                    marker_color=COLORS['info']
                ))
                fig.update_layout(
                    title="Top 10 Missing Page Types",
                    height=300,
                    margin=dict(t=40, b=20, l=150, r=20),
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig, width='stretch')
        
        # Data table
        st.markdown("##### Records")
        display_cols = [c for c in filtered.columns if c not in ['_merge', 'index']]
        st.dataframe(sanitize_for_display(filtered[display_cols].head(100)), width='stretch', height=300)
        
    else:
        st.success("✅ No missing page records found")


# === VISIT ISSUES TAB ===
with tab_visits:
    st.markdown("### Visit Tracking Issues")
    
    if len(visits_df) > 0:
        # Filters
        col_f1, col_f2 = st.columns(2)
        
        with col_f1:
            study_list = ["All"] + sorted(visits_df['study_id'].unique().tolist())
            visits_study = st.selectbox("Study", study_list, key="visits_study")
        
        with col_f2:
            if 'visit_status' in visits_df.columns:
                status_list = ["All"] + sorted(visits_df['visit_status'].dropna().unique().tolist())
                visits_status = st.selectbox("Status", status_list, key="visits_status")
            else:
                visits_status = "All"
        
        # Apply filters
        filtered = visits_df.copy()
        if visits_study != "All":
            filtered = filtered[filtered['study_id'] == visits_study]
        if visits_status != "All" and 'visit_status' in filtered.columns:
            filtered = filtered[filtered['visit_status'] == visits_status]
        
        st.markdown(f"**{len(filtered):,} visit records**")
        
        # Charts
        col_chart1, col_chart2 = st.columns(2)
        
        with col_chart1:
            study_counts = filtered.groupby('study_id').size().reset_index(name='count')
            study_counts = study_counts.sort_values('count', ascending=True)
            
            fig = go.Figure(go.Bar(
                x=study_counts['count'],
                y=study_counts['study_id'],
                orientation='h',
                marker_color=COLORS['warning']
            ))
            fig.update_layout(
                title="Visit Issues by Study",
                height=300,
                margin=dict(t=40, b=20, l=120, r=20),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            st.plotly_chart(fig, width='stretch')
        
        with col_chart2:
            if 'visit_status' in filtered.columns:
                status_counts = filtered['visit_status'].value_counts().reset_index()
                status_counts.columns = ['status', 'count']
                
                fig = go.Figure(go.Pie(
                    labels=status_counts['status'],
                    values=status_counts['count'],
                    hole=0.4
                ))
                fig.update_layout(
                    title="Visit Status Distribution",
                    height=300,
                    paper_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig, width='stretch')
        
        # Data table
        st.markdown("##### Records")
        display_cols = [c for c in filtered.columns if c not in ['_merge', 'index']]
        st.dataframe(sanitize_for_display(filtered[display_cols].head(100)), width='stretch', height=300)
        
    else:
        st.success("✅ No visit tracking issues found")


# === LAB ISSUES TAB ===
with tab_lab:
    st.markdown("### Lab Data Quality Issues")
    
    if len(lab_df) > 0:
        # Filters
        col_f1, col_f2 = st.columns(2)
        
        with col_f1:
            study_list = ["All"] + sorted(lab_df['study_id'].unique().tolist())
            lab_study = st.selectbox("Study", study_list, key="lab_study")
        
        with col_f2:
            issue_types = []
            if 'missing_lab_name' in lab_df.columns:
                issue_types.append("Missing Lab Name")
            if 'missing_normal_range' in lab_df.columns:
                issue_types.append("Missing Normal Range")
            if 'missing_units' in lab_df.columns:
                issue_types.append("Missing Units")
            issue_types = ["All"] + issue_types
            lab_issue = st.selectbox("Issue Type", issue_types, key="lab_issue")
        
        # Apply filters
        filtered = lab_df.copy()
        if lab_study != "All":
            filtered = filtered[filtered['study_id'] == lab_study]
        
        st.markdown(f"**{len(filtered):,} lab issue records**")
        
        # Summary metrics
        col_m1, col_m2, col_m3 = st.columns(3)
        
        with col_m1:
            if 'missing_lab_name' in filtered.columns:
                count = filtered['missing_lab_name'].sum()
                st.metric("Missing Lab Names", f"{count:,.0f}")
        with col_m2:
            if 'missing_normal_range' in filtered.columns:
                count = filtered['missing_normal_range'].sum()
                st.metric("Missing Normal Ranges", f"{count:,.0f}")
        with col_m3:
            if 'missing_units' in filtered.columns:
                count = filtered['missing_units'].sum()
                st.metric("Missing Units", f"{count:,.0f}")
        
        # Charts
        study_counts = filtered.groupby('study_id').size().reset_index(name='count')
        study_counts = study_counts.sort_values('count', ascending=True)
        
        fig = go.Figure(go.Bar(
            x=study_counts['count'],
            y=study_counts['study_id'],
            orientation='h',
            marker_color=COLORS['warning']
        ))
        fig.update_layout(
            title="Lab Issues by Study",
            height=300,
            margin=dict(t=40, b=20, l=120, r=20),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)'
        )
        st.plotly_chart(fig, width='stretch')
        
        # Data table
        st.markdown("##### Records")
        display_cols = [c for c in filtered.columns if c not in ['_merge', 'index']]
        st.dataframe(sanitize_for_display(filtered[display_cols].head(100)), width='stretch', height=300)
        
    else:
        st.success("✅ No lab data issues found")


# === EDRR TAB ===
with tab_edrr:
    st.markdown("### Third-Party Data Reconciliation (EDRR)")
    
    if len(edrr_df) > 0:
        # Filters
        col_f1, col_f2 = st.columns(2)
        
        with col_f1:
            study_list = ["All"] + sorted(edrr_df['study_id'].unique().tolist())
            edrr_study = st.selectbox("Study", study_list, key="edrr_study")
        
        with col_f2:
            if 'vendor' in edrr_df.columns:
                vendor_list = ["All"] + sorted(edrr_df['vendor'].dropna().unique().tolist())
                edrr_vendor = st.selectbox("Vendor", vendor_list, key="edrr_vendor")
            else:
                edrr_vendor = "All"
        
        # Apply filters
        filtered = edrr_df.copy()
        if edrr_study != "All":
            filtered = filtered[filtered['study_id'] == edrr_study]
        if edrr_vendor != "All" and 'vendor' in filtered.columns:
            filtered = filtered[filtered['vendor'] == edrr_vendor]
        
        st.markdown(f"**{len(filtered):,} EDRR records**")
        
        # Charts
        col_chart1, col_chart2 = st.columns(2)
        
        with col_chart1:
            study_counts = filtered.groupby('study_id').size().reset_index(name='count')
            study_counts = study_counts.sort_values('count', ascending=True)
            
            fig = go.Figure(go.Bar(
                x=study_counts['count'],
                y=study_counts['study_id'],
                orientation='h',
                marker_color=COLORS['info']
            ))
            fig.update_layout(
                title="EDRR Records by Study",
                height=300,
                margin=dict(t=40, b=20, l=120, r=20),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            st.plotly_chart(fig, width='stretch')
        
        with col_chart2:
            if 'vendor' in filtered.columns:
                vendor_counts = filtered['vendor'].value_counts().reset_index()
                vendor_counts.columns = ['vendor', 'count']
                
                fig = go.Figure(go.Pie(
                    labels=vendor_counts['vendor'],
                    values=vendor_counts['count'],
                    hole=0.4
                ))
                fig.update_layout(
                    title="Records by Vendor",
                    height=300,
                    paper_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig, width='stretch')
        
        # Data table
        st.markdown("##### Records")
        display_cols = [c for c in filtered.columns if c not in ['_merge', 'index']]
        st.dataframe(sanitize_for_display(filtered[display_cols].head(100)), width='stretch', height=300)
        
    else:
        st.success("✅ No EDRR records found")


# =============================================================================
# FOOTER
# =============================================================================

st.markdown("---")
st.caption("NEST 2.0 — Data Gaps Explorer | Browse missing data and reconciliation issues")
