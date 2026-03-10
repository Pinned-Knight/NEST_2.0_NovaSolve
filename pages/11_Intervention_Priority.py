"""
NEST 2.0 — Intervention Priority Dashboard
=============================================
2-axis governance model:
  Axis 1 → Data Readiness (DQI quality)
  Axis 2 → Risk Level (Signal Intelligence)
  Result  → Intervention Priority (deterministic matrix)

Tabs:
  1. Executive View — portfolio heatmap, quadrant, top priorities
  2. CRA View — subject cards with simulation and explanation
  3. Data Manager View — signal-type groups with bulk simulation

Author: NEST 2.0 Team
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import sys
import math
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import load_subject_metrics
from src.visualization.utils.navigation import init_session_state, navigate_to_subject
from src.visualization.config import COLORS

from src.transformation.intervention_priority import (
    PRIORITY_MATRIX, PRIORITY_ORDER, PRIORITY_COLORS,
    READINESS_COLORS, RISK_COLORS, DATA_READINESS_MAP,
    RISK_SEVERITY_ORDER, RISK_SEVERITY_RANK,
    load_governance_state,
    get_priority_color, get_readiness_color, get_risk_color,
    classify_intervention_priority,
    simulate_intervention_projection,
)

# AI Module imports
AI_AVAILABLE = False
try:
    from src.ai import get_gemini_client
    AI_AVAILABLE = True
except ImportError:
    pass

init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()

ITEMS_PER_PAGE = 15

# =============================================================================
# CSS
# =============================================================================
st.markdown("""
<style>
    .gov-badge {
        display: inline-block;
        padding: 5px 12px;
        border-radius: 14px;
        font-size: 0.8rem;
        font-weight: 600;
        margin-right: 6px;
        color: white;
    }
    .gov-card {
        background: #1E2530;
        padding: 16px;
        border-radius: 10px;
        margin: 8px 0;
        border-left: 4px solid #667eea;
        color: #E8EDF5;
    }
    .gov-card.immediate { border-left-color: #dc3545; }
    .gov-card.proactive { border-left-color: #fd7e14; }
    .gov-card.watchlist { border-left-color: #ffc107; }
    .gov-card.routine { border-left-color: #28a745; }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 12px;
        color: white;
        text-align: center;
    }
    .stat-value { font-size: 2.2rem; font-weight: bold; }
    .stat-label { font-size: 0.9rem; opacity: 0.9; }
    .explain-panel {
        background: #1a1f2c;
        border: 1px solid #2d3748;
        border-radius: 8px;
        padding: 14px;
        color: #cbd5e0;
        margin-top: 8px;
    }
    .explain-panel h5 { color: #e2e8f0; margin-bottom: 4px; }
    .explain-panel .label { color: #a0aec0; font-size: 0.85rem; }
    .explain-panel .value { color: #e8edf5; font-weight: 500; }
    .projection-positive { color: #28a745; font-weight: bold; }
    .projection-neutral { color: #6c757d; }
</style>
""", unsafe_allow_html=True)


# =============================================================================
# DATA LOADING
# =============================================================================

@st.cache_data(ttl=300)
def load_data():
    governance = load_governance_state()
    return governance


def render_triple_badge(readiness, risk, priority):
    """Render the 3-badge header: Data Readiness | Risk Level | Intervention Priority"""
    r_color = get_readiness_color(readiness)
    k_color = get_risk_color(risk)
    p_color = get_priority_color(priority)
    return (
        f'<span class="gov-badge" style="background:{r_color}">📊 {readiness}</span>'
        f'<span class="gov-badge" style="background:{k_color}">🚨 {risk}</span>'
        f'<span class="gov-badge" style="background:{p_color}">🎯 {priority}</span>'
    )


# =============================================================================
# PAGE START
# =============================================================================

st.markdown("# 🎯 Intervention Priority Engine")
st.caption("2-axis governance: Data Readiness × Risk Level → Deterministic Intervention Priority")

governance_df = load_data()

if governance_df is None or governance_df.empty:
    st.error("⚠️ Governance state not found. Run `python run_intervention_priority.py` first.")
    st.info("This requires Gold layer + Signal Intelligence pipeline to be run beforehand.")
    st.stop()

# =============================================================================
# KPI ROW
# =============================================================================

total = len(governance_df)
immediate = (governance_df['intervention_priority'] == 'Immediate Action Required').sum()
proactive = (governance_df['intervention_priority'] == 'Proactive Correction').sum()
watchlist = (governance_df['intervention_priority'] == 'Watchlist').sum()
routine = (governance_df['intervention_priority'] == 'Routine Monitoring').sum()

col1, col2, col3, col4, col5 = st.columns(5)
with col1:
    st.metric("Total Subjects", f"{total:,}")
with col2:
    st.metric("🔴 Immediate Action", f"{immediate:,}", delta=f"{immediate/total*100:.1f}%", delta_color="inverse")
with col3:
    st.metric("🟠 Proactive Correction", f"{proactive:,}", delta=f"{proactive/total*100:.1f}%", delta_color="off")
with col4:
    st.metric("🟡 Watchlist", f"{watchlist:,}")
with col5:
    st.metric("🟢 Routine Monitoring", f"{routine:,}")

st.markdown("---")


# =============================================================================
# TABS
# =============================================================================

tab_exec, tab_cra, tab_dm = st.tabs(["👔 Executive View", "🧑‍⚕️ CRA View", "📊 Data Manager View"])


# =============================================================================
# TAB 1: EXECUTIVE VIEW
# =============================================================================

with tab_exec:

    exec_col1, exec_col2 = st.columns([3, 2])

    with exec_col1:
        st.markdown("#### Portfolio Heatmap — Study × Intervention Priority")

        # Cross-tab by study
        pivot = governance_df.groupby(['study_id', 'intervention_priority']).size().unstack(fill_value=0)
        priority_cols = ['Immediate Action Required', 'Proactive Correction', 'Watchlist', 'Routine Monitoring']
        for col in priority_cols:
            if col not in pivot.columns:
                pivot[col] = 0
        pivot = pivot[priority_cols]

        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=priority_cols,
            y=pivot.index.tolist(),
            colorscale=[
                [0, '#1a1f2c'],
                [0.33, '#ffc107'],
                [0.66, '#fd7e14'],
                [1, '#dc3545']
            ],
            text=pivot.values,
            texttemplate="%{text}",
            hovertemplate="Study: %{y}<br>Priority: %{x}<br>Count: %{z}<extra></extra>",
        ))
        fig.update_layout(
            height=max(300, len(pivot) * 40),
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis_title="", yaxis_title="",
            font=dict(color='#E8EDF5'),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
        )
        st.plotly_chart(fig, use_container_width=True)

    with exec_col2:
        st.markdown("#### Priority Distribution")
        priority_counts = governance_df['intervention_priority'].value_counts()
        fig_donut = go.Figure(data=[go.Pie(
            labels=priority_counts.index,
            values=priority_counts.values,
            hole=0.55,
            marker_colors=[PRIORITY_COLORS.get(p, '#6c757d') for p in priority_counts.index],
        )])
        fig_donut.update_layout(
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=-0.15),
            margin=dict(l=20, r=20, t=30, b=40),
            height=300,
            paper_bgcolor='rgba(0,0,0,0)',
            font=dict(color='#E8EDF5'),
        )
        st.plotly_chart(fig_donut, use_container_width=True)

        # Projected portfolio DQI lift
        immediate_subjects = governance_df[governance_df['intervention_priority'] == 'Immediate Action Required']
        if not immediate_subjects.empty:
            total_lift = immediate_subjects['readiness_delta'].sum()
            avg_lift = immediate_subjects['readiness_delta'].mean()
            improved_count = (immediate_subjects['priority_change'] > 0).sum()
            st.markdown(f"""
            **📈 If all Immediate Action subjects resolved (50%):**
            - Average DQI improvement: **+{avg_lift:.1f}** points
            - Total portfolio DQI lift: **+{total_lift:.0f}** points
            - **{improved_count:,}** subjects would improve priority tier
            """)

    st.markdown("---")

    # Quadrant scatter
    st.markdown("#### Quality × Risk Quadrant")
    risk_numeric = governance_df['risk_level'].map(RISK_SEVERITY_RANK)
    quad_df = governance_df[['subject_key', 'study_id', 'data_readiness_score', 'risk_level', 'intervention_priority']].copy()
    quad_df['risk_numeric'] = risk_numeric

    fig_quad = px.scatter(
        quad_df,
        x='data_readiness_score',
        y='risk_numeric',
        color='intervention_priority',
        color_discrete_map=PRIORITY_COLORS,
        hover_data=['subject_key', 'study_id', 'risk_level'],
        labels={'data_readiness_score': 'DQI Score (Quality →)', 'risk_numeric': 'Risk Level →'},
        opacity=0.5,
    )
    fig_quad.update_layout(
        height=400,
        yaxis=dict(
            tickvals=[0, 1, 2, 3],
            ticktext=['Low', 'Medium', 'High', 'Critical'],
        ),
        xaxis=dict(range=[0, 105]),
        legend_title_text='Intervention Priority',
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(color='#E8EDF5'),
    )
    # Add quadrant lines
    fig_quad.add_hline(y=1.5, line_dash="dash", line_color="rgba(255,255,255,0.2)")
    fig_quad.add_vline(x=75, line_dash="dash", line_color="rgba(255,255,255,0.2)")
    st.plotly_chart(fig_quad, use_container_width=True)

    # Top 10 table
    st.markdown("#### Top 10 Highest-Priority Subjects")
    top10 = governance_df.sort_values(['priority_order', 'data_readiness_score'], ascending=[True, True]).head(10)
    display_cols = ['subject_key', 'study_id', 'site_id', 'data_readiness_category',
                    'risk_level', 'intervention_priority', 'data_readiness_score',
                    'worst_signal_type', 'assigned_role', 'timeline']
    display_cols = [c for c in display_cols if c in top10.columns]
    st.dataframe(
        top10[display_cols].rename(columns={
            'subject_key': 'Subject',
            'study_id': 'Study',
            'site_id': 'Site',
            'data_readiness_category': 'Readiness',
            'risk_level': 'Risk',
            'intervention_priority': 'Priority',
            'data_readiness_score': 'DQI',
            'worst_signal_type': 'Worst Signal',
            'assigned_role': 'Assigned To',
            'timeline': 'Timeline',
        }),
        use_container_width=True,
        hide_index=True,
    )


# =============================================================================
# TAB 2: CRA VIEW
# =============================================================================

with tab_cra:
    st.markdown("#### 🧑‍⚕️ CRA Action Queue")

    # Filters
    cra_col_filter1, cra_col_filter2, cra_col_filter3, cra_col_filter4 = st.columns(4)
    with cra_col_filter1:
        studies = sorted(governance_df['study_id'].dropna().unique())
        selected_study = st.selectbox("Study", ["All"] + studies, key="cra_study")
    with cra_col_filter2:
        if selected_study != "All":
            sites = sorted(governance_df[governance_df['study_id'] == selected_study]['site_id'].dropna().unique())
        else:
            sites = sorted(governance_df['site_id'].dropna().unique())
        selected_site = st.selectbox("Site", ["All"] + list(sites), key="cra_site")
    with cra_col_filter3:
        priority_filter = st.selectbox("Priority", ["All"] + list(PRIORITY_ORDER.keys()), key="cra_priority")
    with cra_col_filter4:
        risk_filter = st.selectbox("Risk Level", ["All"] + RISK_SEVERITY_ORDER, key="cra_risk")

    # Apply filters
    filtered = governance_df.copy()
    if selected_study != "All":
        filtered = filtered[filtered['study_id'] == selected_study]
    if selected_site != "All":
        filtered = filtered[filtered['site_id'] == selected_site]
    if priority_filter != "All":
        filtered = filtered[filtered['intervention_priority'] == priority_filter]
    if risk_filter != "All":
        filtered = filtered[filtered['risk_level'] == risk_filter]

    # Only show subjects with active signals (skip Routine Monitoring with no signals)
    filtered = filtered[filtered['active_signal_count'] > 0]
    filtered = filtered.sort_values(['priority_order', 'data_readiness_score'], ascending=[True, True])

    st.caption(f"Showing {len(filtered):,} subjects with active signals")

    # Simulation slider
    cra_resolution = st.slider(
        "🔮 Simulation: Resolution %",
        min_value=0, max_value=100, value=50, step=25,
        key="cra_sim_slider",
        help="Simulate what happens if this fraction of the worst signal is resolved"
    )
    cra_frac = cra_resolution / 100.0

    # Paginate
    page_key = "cra_page"
    if page_key not in st.session_state:
        st.session_state[page_key] = 0

    total_pages = max(1, math.ceil(len(filtered) / ITEMS_PER_PAGE))
    current_page = st.session_state[page_key]
    start_idx = current_page * ITEMS_PER_PAGE
    end_idx = start_idx + ITEMS_PER_PAGE
    page_data = filtered.iloc[start_idx:end_idx]

    for idx, row in page_data.iterrows():
        priority = row.get('intervention_priority', 'Routine Monitoring')
        card_class = 'immediate' if 'Immediate' in priority else 'proactive' if 'Proactive' in priority else 'watchlist' if 'Watch' in priority else 'routine'

        badges_html = render_triple_badge(
            row.get('data_readiness_category', '?'),
            row.get('risk_level', '?'),
            priority,
        )

        subject_key = row.get('subject_key', 'N/A')
        study_id = row.get('study_id', 'N/A')
        site_id = row.get('site_id', 'N/A')
        dqi = row.get('data_readiness_score', 0)
        worst_signal = row.get('worst_signal_type', 'none')
        signal_display = worst_signal.replace('signal_', '').replace('_', ' ').title() if worst_signal != 'none' else 'None'

        st.markdown(f"""
        <div class="gov-card {card_class}">
            <strong>{subject_key}</strong> &nbsp;|&nbsp; {study_id} / {site_id} &nbsp;|&nbsp; DQI: {dqi:.1f}<br/>
            {badges_html}<br/>
            <small style="color:#a0aec0;">Worst Signal: {signal_display} &nbsp;|&nbsp; 
            Assigned: {row.get('assigned_role', 'N/A')} &nbsp;|&nbsp; 
            Timeline: {row.get('timeline', 'N/A')}</small>
        </div>
        """, unsafe_allow_html=True)

        with st.expander(f"📋 Details & Explanation — {subject_key}", expanded=False):
            det_col1, det_col2 = st.columns(2)

            with det_col1:
                st.markdown("**Why this quality level?**")
                st.write(row.get('explain_why_quality', ''))
                st.markdown("**Why this risk level?**")
                st.write(row.get('explain_why_risk', ''))
                st.markdown("**What is at stake?**")
                st.write(row.get('explain_what_is_at_stake', ''))
                if row.get('explain_regulatory_exposure', False):
                    st.error("⚖️ Regulatory exposure — GCP/ICH compliance risk")

            with det_col2:
                st.markdown("**Recommended Action:**")
                st.write(row.get('explain_recommended_action', ''))
                st.markdown(f"**Assigned To:** {row.get('explain_assigned_to', 'N/A')}")
                st.markdown(f"**Timeline:** {row.get('explain_timeline', 'N/A')}")
                st.markdown(f"**Escalation:** {row.get('explain_escalation_path', 'N/A')}")
                st.markdown("**Impact if resolved:**")
                st.write(row.get('explain_impact_if_resolved', ''))

            # Simulation projection for this subject
            if cra_frac > 0:
                proj_dqi = row.get('data_readiness_score', 0) + row.get('max_recoverable_dqi', 0) * cra_frac
                proj_dqi = min(proj_dqi, 100)

                # Determine projected readiness
                if proj_dqi >= 90:
                    proj_readiness = 'Ready'
                elif proj_dqi >= 75:
                    proj_readiness = 'Stable'
                elif proj_dqi >= 50:
                    proj_readiness = 'At Risk'
                else:
                    proj_readiness = 'Blocked'

                # Projected risk
                risk_rank = RISK_SEVERITY_RANK.get(row.get('risk_level', 'Low'), 0)
                if cra_frac >= 1.0:
                    risk_rank = max(0, risk_rank - 2)
                elif cra_frac >= 0.5:
                    risk_rank = max(0, risk_rank - 1)
                proj_risk = RISK_SEVERITY_ORDER[risk_rank]
                proj_priority = classify_intervention_priority(proj_readiness, proj_risk)

                st.markdown("---")
                st.markdown(f"**🔮 Projection at {cra_resolution}% resolution:**")
                proj_badges = render_triple_badge(proj_readiness, proj_risk, proj_priority)
                st.markdown(f"DQI: {row.get('data_readiness_score', 0):.1f} → **{proj_dqi:.1f}** &nbsp; {proj_badges}", unsafe_allow_html=True)

            # AI explain button
            if AI_AVAILABLE:
                if st.button("🤖 AI Explanation", key=f"ai_explain_{idx}"):
                    try:
                        client = get_gemini_client()
                        prompt = (
                            f"Explain in 3 concise sentences why subject {subject_key} in study {study_id} "
                            f"has intervention priority '{priority}'. "
                            f"Data readiness: {row.get('data_readiness_category', '?')} (DQI={dqi:.1f}). "
                            f"Risk level: {row.get('risk_level', '?')}. "
                            f"Worst signal: {signal_display}. "
                            f"Stability: {row.get('worst_stability', '?')}. "
                            f"What is at stake: {row.get('explain_what_is_at_stake', '')}. "
                            f"Recommend specific next steps."
                        )
                        response = client.generate_content(prompt)
                        st.info(response.text if hasattr(response, 'text') else str(response))
                    except Exception as e:
                        st.error(f"AI error: {e}")

    # Pagination controls
    if total_pages > 1:
        pag_col1, pag_col2, pag_col3 = st.columns([1, 3, 1])
        with pag_col1:
            if st.button("← Previous", key="cra_prev", disabled=(current_page == 0)):
                st.session_state[page_key] = max(0, current_page - 1)
                st.rerun()
        with pag_col2:
            st.markdown(f"<center>Page {current_page + 1} of {total_pages}</center>", unsafe_allow_html=True)
        with pag_col3:
            if st.button("Next →", key="cra_next", disabled=(current_page >= total_pages - 1)):
                st.session_state[page_key] = min(total_pages - 1, current_page + 1)
                st.rerun()


# =============================================================================
# TAB 3: DATA MANAGER VIEW
# =============================================================================

with tab_dm:
    st.markdown("#### 📊 Data Manager — Signal Type Analysis")

    # Filter to DM-relevant subjects (those with active signals)
    dm_df = governance_df[governance_df['active_signal_count'] > 0].copy()

    if dm_df.empty:
        st.success("No subjects with active signals.")
    else:
        # Group by worst signal type
        signal_groups = dm_df.groupby('worst_signal_type').agg(
            subject_count=('subject_key', 'count'),
            median_dqi=('data_readiness_score', 'median'),
            worst_priority_order=('priority_order', 'min'),
            immediate_count=('intervention_priority', lambda x: (x == 'Immediate Action Required').sum()),
            avg_dqi_lift=('readiness_delta', 'mean'),
        ).reset_index()

        signal_groups['worst_priority'] = signal_groups['worst_priority_order'].map(
            {v: k for k, v in PRIORITY_ORDER.items()}
        )
        signal_groups['display_name'] = signal_groups['worst_signal_type'].apply(
            lambda x: x.replace('signal_', '').replace('_', ' ').title()
        )
        signal_groups = signal_groups.sort_values('worst_priority_order')

        # Signal type summary table
        st.dataframe(
            signal_groups[['display_name', 'subject_count', 'median_dqi', 'immediate_count', 'avg_dqi_lift', 'worst_priority']].rename(columns={
                'display_name': 'Signal Type',
                'subject_count': 'Subjects',
                'median_dqi': 'Median DQI',
                'immediate_count': '# Immediate Action',
                'avg_dqi_lift': 'Avg DQI Lift',
                'worst_priority': 'Worst Priority',
            }),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("---")

        # Bulk simulation
        st.markdown("#### 🔮 Bulk Simulation")
        dm_resolution = st.slider(
            "Resolution %",
            min_value=0, max_value=100, value=50, step=25,
            key="dm_sim_slider",
        )
        dm_frac = dm_resolution / 100.0

        if dm_frac > 0:
            # Simulate
            sim_df = simulate_intervention_projection(dm_df, dm_frac)

            before_immediate = (dm_df['intervention_priority'] == 'Immediate Action Required').sum()
            after_immediate = (sim_df['projected_intervention_priority'] == 'Immediate Action Required').sum()
            resolved_count = before_immediate - after_immediate
            avg_lift = sim_df['readiness_delta'].mean()

            sim_col1, sim_col2, sim_col3 = st.columns(3)
            with sim_col1:
                st.metric(
                    "Immediate Action: Before → After",
                    f"{before_immediate:,} → {after_immediate:,}",
                    delta=f"-{resolved_count:,} resolved",
                    delta_color="normal" if resolved_count > 0 else "off",
                )
            with sim_col2:
                st.metric("Avg DQI Improvement", f"+{avg_lift:.1f}")
            with sim_col3:
                improved = (sim_df['priority_change'] > 0).sum()
                st.metric("Subjects Improving Priority", f"{improved:,}")

            # Show before/after breakdown by signal type
            st.markdown("##### Before vs After by Signal Type")
            before_by_signal = dm_df.groupby('worst_signal_type')['intervention_priority'].apply(
                lambda x: (x == 'Immediate Action Required').sum()
            ).reset_index(name='before_immediate')
            after_by_signal = sim_df.groupby('worst_signal_type')['projected_intervention_priority'].apply(
                lambda x: (x == 'Immediate Action Required').sum()
            ).reset_index(name='after_immediate')

            comparison = before_by_signal.merge(after_by_signal, on='worst_signal_type', how='outer').fillna(0)
            comparison['display_name'] = comparison['worst_signal_type'].apply(
                lambda x: x.replace('signal_', '').replace('_', ' ').title()
            )
            comparison['resolved'] = (comparison['before_immediate'] - comparison['after_immediate']).astype(int)
            st.dataframe(
                comparison[['display_name', 'before_immediate', 'after_immediate', 'resolved']].rename(columns={
                    'display_name': 'Signal Type',
                    'before_immediate': 'Before (Immediate)',
                    'after_immediate': 'After (Immediate)',
                    'resolved': 'Resolved',
                }),
                use_container_width=True,
                hide_index=True,
            )

        st.markdown("---")

        # Export
        st.markdown("#### 📥 Export")
        export_cols = [
            'subject_key', 'study_id', 'site_id',
            'data_readiness_score', 'data_readiness_category',
            'risk_level', 'intervention_priority',
            'worst_signal_type', 'assigned_role', 'timeline',
            'active_signal_count',
        ]
        export_cols = [c for c in export_cols if c in dm_df.columns]

        csv = dm_df[export_cols].to_csv(index=False)
        st.download_button(
            label="📥 Download Governance Report (CSV)",
            data=csv,
            file_name="governance_report.csv",
            mime="text/csv",
        )
