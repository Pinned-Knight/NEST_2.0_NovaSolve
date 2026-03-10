"""
NEST 2.0 — Signal Intelligence Dashboard
=========================================
Transforms threshold-based signals into actionable, prioritized recommendations.

Features:
- Signal Stability Classification (Emerging/Persistent/Chronic)
- Risk Context with proportional issue rates
- Decision Classification (Act Now/Prepare/Monitor)
- Role-based Action Plans
- DQI Impact Simulation
- LLM-powered Rationale Generation

Views:
- Executive View: Portfolio overview with top priorities
- CRA Action Queue: Subject-level signal cards
- Data Manager Queue: Coding/Query/Page-focused view
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sys
import json
from pathlib import Path
from datetime import datetime

# Add parent directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import (
    load_subject_metrics, load_site_metrics, load_study_metrics,
    load_dim_study
)
from src.visualization.utils.navigation import init_session_state
from src.visualization.config import COLORS

# Signal Intelligence imports
from src.transformation.signal_intelligence import (
    run_signal_intelligence_pipeline,
    get_signal_display_name,
    get_stability_color,
    get_severity_color,
    get_decision_color,
    load_signal_history
)

# AI Module imports
AI_AVAILABLE = False
try:
    from src.ai import get_gemini_client
    from src.ai.prompts import SIGNAL_RATIONALE_PROMPT, SIGNAL_PORTFOLIO_SUMMARY_PROMPT
    from src.ai.context_builders import (
        build_signal_rationale_context,
        build_portfolio_signals_context,
        build_site_signals_context
    )
    AI_AVAILABLE = True
except ImportError:
    pass

# Initialize session state
init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()

# Pagination default
ITEMS_PER_PAGE = 15

# Custom CSS
st.markdown("""
<style>
    .signal-card {
        background: #1E2530;
        padding: 16px;
        border-radius: 10px;
        margin: 8px 0;
        border-left: 4px solid #667eea;
        color: #E8EDF5;
    }
    .signal-card.act-now { border-left-color: #dc3545; }
    .signal-card.prepare { border-left-color: #ffc107; }
    .signal-card.monitor { border-left-color: #17a2b8; }
    .badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
        margin-right: 6px;
    }
    .badge-emerging { background: #17a2b8; color: white; }
    .badge-persistent { background: #ffc107; color: #212529; }
    .badge-chronic { background: #dc3545; color: white; }
    .badge-low { background: #28a745; color: white; }
    .badge-medium { background: #ffc107; color: #212529; }
    .badge-high { background: #fd7e14; color: white; }
    .badge-critical { background: #dc3545; color: white; }
    .badge-act-now { background: #dc3545; color: white; }
    .badge-prepare { background: #ffc107; color: #212529; }
    .badge-monitor { background: #17a2b8; color: white; }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 12px;
        color: white;
        text-align: center;
    }
    .stat-value { font-size: 2.2rem; font-weight: bold; }
    .stat-label { font-size: 0.9rem; opacity: 0.9; }
    .dqi-improvement { color: #28a745; font-weight: bold; }
</style>
""", unsafe_allow_html=True)


# =============================================================================
# DATA LOADING & PIPELINE
# =============================================================================

@st.cache_data(ttl=300)
def load_all_data():
    """Load all required data."""
    subjects = load_subject_metrics()
    sites = load_site_metrics()
    studies = load_study_metrics()
    dim_study = load_dim_study()
    return subjects, sites, studies, dim_study


@st.cache_data(ttl=60)
def load_enriched_signals():
    """Load pre-computed enriched signals if available."""
    path = Path(__file__).parent.parent / "data" / "collaboration" / "enriched_signals.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return None


def run_pipeline_on_demand(subjects, dim_study, resolved_fraction=0.5):
    """Run the signal intelligence pipeline on demand."""
    history_path = Path(__file__).parent.parent / "data" / "collaboration" / "signal_history.parquet"
    silver_path = Path(__file__).parent.parent / "data" / "silver"
    aging_data = {}

    for fact in ['fact_visits', 'fact_missing_pages', 'fact_sae']:
        fact_path = silver_path / f"{fact}.parquet"
        if fact_path.exists():
            aging_data[fact] = pd.read_parquet(fact_path)

    enriched_signals, signal_history = run_signal_intelligence_pipeline(
        subject_metrics=subjects,
        signal_history_path=history_path,
        aging_data=aging_data if aging_data else None,
        study_metadata=dim_study,
        resolved_fraction=resolved_fraction
    )

    output_path = Path(__file__).parent.parent / "data" / "collaboration" / "enriched_signals.parquet"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not enriched_signals.empty:
        enriched_signals.to_parquet(output_path, index=False)

    return enriched_signals


# =============================================================================
# VISUALIZATION HELPERS
# =============================================================================

def render_signal_badge(stability, severity, decision):
    """Render HTML badges for signal classification."""
    stability_class = stability.lower() if stability else 'emerging'
    severity_class = severity.lower() if severity else 'medium'
    decision_class = decision.lower().replace(' ', '-') if decision else 'monitor'
    return (
        f'<span class="badge badge-{stability_class}">{stability}</span>'
        f'<span class="badge badge-{severity_class}">{severity}</span>'
        f'<span class="badge badge-{decision_class}">{decision}</span>'
    )


def create_decision_donut(signals_df):
    """Create donut chart for decision distribution."""
    if signals_df.empty:
        return None
    decision_counts = signals_df['decision'].value_counts()
    colors = {'Act Now': '#dc3545', 'Prepare': '#ffc107', 'Monitor': '#17a2b8'}
    fig = go.Figure(data=[go.Pie(
        labels=decision_counts.index,
        values=decision_counts.values,
        hole=0.5,
        marker_colors=[colors.get(d, '#6c757d') for d in decision_counts.index]
    )])
    fig.update_layout(
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.1),
        margin=dict(l=20, r=20, t=30, b=30),
        height=250
    )
    return fig


def create_stability_bar(signals_df):
    """Create grouped bar chart of signals by stability and signal type."""
    if signals_df.empty:
        return None
    agg = signals_df.groupby(['stability', 'signal_type']).size().reset_index(name='count')
    agg['signal_display'] = agg['signal_type'].apply(get_signal_display_name)
    fig = px.bar(
        agg,
        x='signal_display',
        y='count',
        color='stability',
        barmode='group',
        color_discrete_map={
            'Emerging': '#17a2b8',
            'Persistent': '#ffc107',
            'Chronic': '#dc3545'
        },
        labels={'signal_display': 'Signal Type', 'count': 'Count', 'stability': 'Stability'}
    )
    fig.update_layout(
        margin=dict(l=10, r=10, t=30, b=10),
        height=300,
        xaxis_tickangle=-30
    )
    return fig


def create_severity_heatmap(signals_df):
    """Create heatmap of signals by study and severity."""
    if signals_df.empty:
        return None
    pivot = signals_df.groupby(['study_id', 'severity']).size().unstack(fill_value=0)
    severity_order = ['Low', 'Medium', 'High', 'Critical']
    for s in severity_order:
        if s not in pivot.columns:
            pivot[s] = 0
    pivot = pivot[severity_order]
    fig = px.imshow(
        pivot.values,
        x=severity_order,
        y=pivot.index,
        color_continuous_scale=['#28a745', '#ffc107', '#fd7e14', '#dc3545'],
        labels=dict(x="Severity", y="Study", color="Signal Count")
    )
    fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), height=300)
    return fig


def create_dqi_impact_bar(signals_df, top_n=10):
    """Create bar chart showing top DQI improvement opportunities."""
    if signals_df.empty or 'dqi_improvement' not in signals_df.columns:
        return None
    subj_improvement = signals_df.groupby('subject_key').agg({
        'dqi_improvement': 'sum',
        'current_dqi': 'first',
        'study_id': 'first',
        'site_id': 'first'
    }).reset_index()
    top_subj = subj_improvement.nlargest(top_n, 'dqi_improvement')
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=top_subj['subject_key'], x=top_subj['current_dqi'],
        name='Current DQI', orientation='h', marker_color='#6c757d'
    ))
    fig.add_trace(go.Bar(
        y=top_subj['subject_key'], x=top_subj['dqi_improvement'],
        name='Projected Improvement', orientation='h', marker_color='#28a745'
    ))
    fig.update_layout(
        barmode='stack', xaxis_title='DQI Score', yaxis_title='Subject',
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=10, r=10, t=50, b=10), height=350
    )
    return fig


# =============================================================================
# VIEW: EXECUTIVE
# =============================================================================

def render_executive_view(signals_df, subjects, sites, studies):
    """Render the Executive Overview tab."""
    st.markdown("### Portfolio Signal Intelligence Overview")

    if signals_df.empty:
        st.info("No active signals found. Run the pipeline to analyze current signals.")
        return

    # Key metrics row
    col1, col2, col3, col4 = st.columns(4)
    act_now_count = int((signals_df['decision'] == 'Act Now').sum())
    prepare_count = int((signals_df['decision'] == 'Prepare').sum())
    monitor_count = int((signals_df['decision'] == 'Monitor').sum())
    avg_improvement = signals_df['dqi_improvement'].mean() if 'dqi_improvement' in signals_df.columns else 0

    with col1:
        st.markdown(f'<div class="stat-card" style="background:linear-gradient(135deg,#dc3545,#c82333);"><div class="stat-value">{act_now_count}</div><div class="stat-label">Act Now</div></div>', unsafe_allow_html=True)
    with col2:
        st.markdown(f'<div class="stat-card" style="background:linear-gradient(135deg,#ffc107,#e0a800);"><div class="stat-value">{prepare_count}</div><div class="stat-label">Prepare</div></div>', unsafe_allow_html=True)
    with col3:
        st.markdown(f'<div class="stat-card" style="background:linear-gradient(135deg,#17a2b8,#138496);"><div class="stat-value">{monitor_count}</div><div class="stat-label">Monitor</div></div>', unsafe_allow_html=True)
    with col4:
        st.markdown(f'<div class="stat-card" style="background:linear-gradient(135deg,#28a745,#218838);"><div class="stat-value">+{avg_improvement:.1f}</div><div class="stat-label">Avg DQI Gain</div></div>', unsafe_allow_html=True)

    st.markdown("---")

    # Charts
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Decision Distribution")
        fig = create_decision_donut(signals_df)
        if fig:
            st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("#### Signal Stability by Type")
        fig = create_stability_bar(signals_df)
        if fig:
            st.plotly_chart(fig, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Severity by Study")
        fig = create_severity_heatmap(signals_df)
        if fig:
            st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("#### Top DQI Improvement Opportunities")
        fig = create_dqi_impact_bar(signals_df)
        if fig:
            st.plotly_chart(fig, use_container_width=True)

    # Top Act Now table (fast - no per-row rendering)
    st.markdown("---")
    st.markdown("### Priority Actions Required")

    act_now_items = signals_df[signals_df['decision'] == 'Act Now'].sort_values('days_active', ascending=False)

    if act_now_items.empty:
        st.success("No immediate actions required!")
    else:
        display_cols = ['study_id', 'site_id', 'subject_key', 'signal_type',
                        'stability', 'severity', 'days_active', 'assigned_role',
                        'timeline', 'current_dqi', 'projected_dqi', 'dqi_improvement']
        display_df = act_now_items[[c for c in display_cols if c in act_now_items.columns]].head(50).copy()
        display_df['signal_type'] = display_df['signal_type'].apply(get_signal_display_name)
        display_df.columns = [c.replace('_', ' ').title() for c in display_df.columns]

        st.dataframe(display_df, use_container_width=True, height=400)

        # Show details for a selected signal
        st.markdown("#### Signal Detail")
        top10 = act_now_items.head(10)
        options = [
            f"{row['study_id']} / {row['site_id']} / {get_signal_display_name(row['signal_type'])}"
            for _, row in top10.iterrows()
        ]
        if options:
            selected = st.selectbox("Select a signal to view details", options, key="exec_detail")
            idx = options.index(selected)
            row = top10.iloc[idx]
            col1, col2, col3 = st.columns([2, 2, 1])
            with col1:
                st.markdown(f"**Subject:** {row['subject_key']}")
                st.markdown(f"**Days Active:** {row['days_active']}")
                st.markdown(f"**Stability:** {row['stability']}")
            with col2:
                st.markdown(f"**Severity:** {row['severity']}")
                st.markdown(f"**Assigned To:** {row['assigned_role']}")
                st.markdown(f"**Timeline:** {row.get('adjusted_timeline', row['timeline'])}")
            with col3:
                current = row.get('current_dqi', 0) or 0
                projected = row.get('projected_dqi', 0) or 0
                improvement = row.get('dqi_improvement', 0) or 0
                st.metric("DQI Impact", f"{projected:.1f}", f"+{improvement:.1f}")
            st.info(f"**Recommended Action:** {row['recommended_action']}")

            if AI_AVAILABLE:
                if st.button("Explain Rationale", key="exec_explain"):
                    with st.spinner("Generating rationale..."):
                        try:
                            context = build_signal_rationale_context(row)
                            client = get_gemini_client()
                            issue_rate = row.get('issue_rate_pct', 0)
                            if issue_rate is None or (isinstance(issue_rate, float) and __import__('math').isnan(issue_rate)):
                                issue_rate = 0
                            prompt = SIGNAL_RATIONALE_PROMPT.format(
                                signal_context_json=json.dumps(context, indent=2),
                                stability=row['stability'],
                                stability_explanation=context.get('stability_explanation', ''),
                                severity=row['severity'],
                                issue_rate_pct=round(float(issue_rate), 1),
                                decision=row['decision']
                            )
                            response = client.generate_content(prompt)
                            st.markdown(response)
                        except Exception as e:
                            st.error(f"Error generating rationale: {str(e)}")


# =============================================================================
# VIEW: CRA ACTION QUEUE
# =============================================================================

def render_cra_action_queue(signals_df, subjects):
    """Render the CRA Action Queue tab — uses dataframe + paginated detail."""
    st.markdown("### CRA Action Queue")

    if signals_df.empty:
        st.info("No active signals found.")
        return

    # Filters
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        study_list = ['All'] + sorted(signals_df['study_id'].unique().tolist())
        selected_study = st.selectbox("Study", study_list, key="cra_study")
    with col2:
        site_pool = signals_df if selected_study == 'All' else signals_df[signals_df['study_id'] == selected_study]
        site_list = ['All'] + sorted(site_pool['site_id'].unique().tolist())
        selected_site = st.selectbox("Site", site_list, key="cra_site")
    with col3:
        selected_decision = st.selectbox("Decision", ['All', 'Act Now', 'Prepare', 'Monitor'], key="cra_dec")
    with col4:
        cra_signals = [
            'signal_safety_alert', 'signal_overdue_signatures', 'signal_never_signed_crfs',
            'signal_pending_sdv', 'signal_visit_compliance_risk', 'signal_lab_data_gap'
        ]
        show_cra_only = st.checkbox("CRA Signals Only", value=True, key="cra_only")

    # Apply filters
    filtered = signals_df.copy()
    if selected_study != 'All':
        filtered = filtered[filtered['study_id'] == selected_study]
    if selected_site != 'All':
        filtered = filtered[filtered['site_id'] == selected_site]
    if selected_decision != 'All':
        filtered = filtered[filtered['decision'] == selected_decision]
    if show_cra_only:
        filtered = filtered[filtered['signal_type'].isin(cra_signals)]

    filtered = filtered.sort_values(['decision_priority', 'days_active'], ascending=[True, False])
    st.markdown(f"**Showing {len(filtered)} signals**")

    # DQI impact slider
    resolution_pct = st.slider(
        "Simulate resolution impact",
        min_value=25, max_value=100, value=50, step=25,
        format="%d%%", key="cra_slider"
    )

    st.markdown("---")

    if filtered.empty:
        st.info("No signals match the selected filters.")
        return

    # Show as dataframe (fast rendering)
    # Use max_recoverable_dqi (the actual penalty incurred) × slider fraction
    # This is the corrected formula — we can only recover what was actually lost.
    f_r = resolution_pct / 100.0

    display_cols = ['study_id', 'site_id', 'subject_key', 'signal_type',
                    'stability', 'severity', 'decision', 'days_active',
                    'assigned_role', 'timeline', 'current_dqi', 'max_recoverable_dqi']
    table_df = filtered[[c for c in display_cols if c in filtered.columns]].copy()
    table_df['signal_type'] = table_df['signal_type'].apply(get_signal_display_name)

    # Compute improvement for chosen slider value
    if 'max_recoverable_dqi' in table_df.columns:
        table_df['dqi_improvement'] = (table_df['max_recoverable_dqi'] * f_r).round(2)
        table_df['projected_dqi'] = (
            table_df['current_dqi'] + table_df['dqi_improvement']
        ).clip(upper=100).round(2)
        table_df = table_df.drop(columns=['max_recoverable_dqi'])

    table_df.columns = [c.replace('_', ' ').title() for c in table_df.columns]
    st.dataframe(table_df, use_container_width=True, height=400)

    # Paginated detail expanders
    st.markdown("---")
    st.markdown("#### Action Plan Details")

    page_size = ITEMS_PER_PAGE
    total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
    page_num = st.number_input("Page", min_value=1, max_value=total_pages, value=1, key="cra_page")

    page_data = filtered.iloc[(page_num - 1) * page_size : page_num * page_size]

    for i, (_, row) in enumerate(page_data.iterrows()):
        with st.expander(
            f"{row['decision']} | {get_signal_display_name(row['signal_type'])} — {row['study_id']} / {row['site_id']}",
            expanded=False
        ):
            c1, c2, c3 = st.columns([2, 2, 1])
            with c1:
                st.markdown(f"**Subject:** {row['subject_key']}")
                st.markdown(f"**Stability:** {row['stability']} ({row['days_active']} days)")
                st.markdown(render_signal_badge(row['stability'], row['severity'], row['decision']), unsafe_allow_html=True)
            with c2:
                st.markdown(f"**Assigned To:** {row['assigned_role']}")
                st.markdown(f"**Timeline:** {row.get('adjusted_timeline', row['timeline'])}")
                st.markdown(f"**Escalation:** {row['escalation_path']}")
            with c3:
                max_rec = row.get('max_recoverable_dqi', 0) or 0
                improvement = round(max_rec * f_r, 2)
                current = row.get('current_dqi', 0) or 0
                projected = min(100.0, current + improvement)
                st.metric("DQI", f"{projected:.1f}", f"+{improvement:.1f}")
                st.caption(f"Max possible: +{max_rec:.1f}")
            st.info(f"**Action:** {row['recommended_action']}")

    st.caption(f"Page {page_num} of {total_pages}")


# =============================================================================
# VIEW: DATA MANAGER QUEUE
# =============================================================================

def render_dm_queue(signals_df, subjects):
    """Render the Data Manager Queue tab."""
    st.markdown("### Data Management Queue")

    if signals_df.empty:
        st.info("No active signals found.")
        return

    dm_signals = [
        'signal_high_open_queries', 'signal_page_completion_risk',
        'signal_coding_backlog', 'signal_edrr_block'
    ]
    dm_filtered = signals_df[signals_df['signal_type'].isin(dm_signals)].copy()

    if dm_filtered.empty:
        st.success("No data management signals currently active!")
        return

    # Summary table
    st.markdown("#### Signal Summary")
    summary = dm_filtered.groupby('signal_type').agg(
        Total_Signals=('subject_key', 'count'),
        Avg_Days_Active=('days_active', 'mean'),
        Act_Now_Count=('decision', lambda x: (x == 'Act Now').sum())
    ).reset_index()
    summary['signal_type'] = summary['signal_type'].apply(get_signal_display_name)
    summary['Avg_Days_Active'] = summary['Avg_Days_Active'].round(1)
    summary.columns = ['Signal Type', 'Total Signals', 'Avg Days Active', 'Act Now Count']
    st.dataframe(summary, use_container_width=True)

    st.markdown("---")
    st.markdown("#### Bulk Actions by Site")

    col1, col2 = st.columns(2)
    with col1:
        signal_options = ['All'] + [get_signal_display_name(s) for s in dm_signals]
        signal_filter = st.selectbox("Signal Type", signal_options, key="dm_sig")
    with col2:
        decision_filter = st.selectbox("Priority", ['All', 'Act Now', 'Prepare', 'Monitor'], key="dm_dec")

    display_df = dm_filtered.copy()
    if signal_filter != 'All':
        for sig in dm_signals:
            if get_signal_display_name(sig) == signal_filter:
                display_df = display_df[display_df['signal_type'] == sig]
                break
    if decision_filter != 'All':
        display_df = display_df[display_df['decision'] == decision_filter]

    site_summary = display_df.groupby(['study_id', 'site_id']).agg(
        Subjects_Affected=('subject_key', 'nunique'),
        Total_Signals=('signal_type', 'count'),
        Potential_DQI_Gain=('dqi_improvement', 'sum')
    ).reset_index()
    site_summary['Potential_DQI_Gain'] = site_summary['Potential_DQI_Gain'].round(1)
    site_summary.columns = ['Study', 'Site', 'Subjects Affected', 'Total Signals', 'Potential DQI Gain']
    st.dataframe(site_summary.sort_values('Total Signals', ascending=False), use_container_width=True, height=350)

    # Export
    st.markdown("---")
    export_cols = ['study_id', 'site_id', 'subject_key', 'signal_type',
                   'stability', 'severity', 'decision', 'days_active',
                   'assigned_role', 'recommended_action', 'timeline',
                   'current_dqi', 'projected_dqi', 'dqi_improvement']
    export_df = display_df[[c for c in export_cols if c in display_df.columns]].copy()
    export_df['signal_type'] = export_df['signal_type'].apply(get_signal_display_name)

    st.download_button(
        "Download CSV Export",
        export_df.to_csv(index=False).encode('utf-8'),
        "dm_action_queue.csv",
        "text/csv",
        key="dm_export"
    )


# =============================================================================
# VIEW: STUDY LEAD
# =============================================================================

def render_study_lead_view(signals_df, subjects, sites, studies):
    """Render the Study Lead View tab."""
    st.markdown("### Study Lead Intelligence")

    if signals_df.empty:
        st.info("No active signals found.")
        return

    study_list = sorted(signals_df['study_id'].unique().tolist())
    selected_study = st.selectbox("Select Study", study_list, key="lead_study")
    study_signals = signals_df[signals_df['study_id'] == selected_study]

    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Signals", len(study_signals))
    with col2:
        st.metric("Act Now Items", int((study_signals['decision'] == 'Act Now').sum()))
    with col3:
        st.metric("Sites Affected", study_signals['site_id'].nunique())
    with col4:
        avg_gain = study_signals['dqi_improvement'].mean() if 'dqi_improvement' in study_signals.columns else 0
        st.metric("Avg DQI Opportunity", f"+{avg_gain:.1f}")

    st.markdown("---")
    st.markdown("#### Site-Level Signal Breakdown")

    site_breakdown = study_signals.groupby('site_id').agg(
        Subjects=('subject_key', 'nunique'),
        Total_Signals=('signal_type', 'count'),
        Act_Now=('decision', lambda x: (x == 'Act Now').sum()),
        DQI_Opportunity=('dqi_improvement', 'sum')
    ).reset_index()
    site_breakdown['DQI_Opportunity'] = site_breakdown['DQI_Opportunity'].round(1)
    site_breakdown.columns = ['Site', 'Subjects', 'Total Signals', 'Act Now', 'DQI Opportunity']

    st.dataframe(
        site_breakdown.sort_values('Act Now', ascending=False),
        use_container_width=True,
        column_config={
            "Act Now": st.column_config.ProgressColumn(
                "Act Now", min_value=0,
                max_value=int(site_breakdown['Act Now'].max()) if site_breakdown['Act Now'].max() > 0 else 1
            )
        }
    )

    st.markdown("---")
    st.markdown("#### Signal Type Distribution")

    type_counts = study_signals['signal_type'].value_counts().reset_index()
    type_counts.columns = ['Signal Type', 'Count']
    type_counts['Signal Type'] = type_counts['Signal Type'].apply(get_signal_display_name)

    fig = px.bar(type_counts, y='Signal Type', x='Count', orientation='h',
                 color='Count', color_continuous_scale='Reds')
    fig.update_layout(height=300, showlegend=False)
    st.plotly_chart(fig, use_container_width=True)


# =============================================================================
# MAIN APP
# =============================================================================

def main():
    st.title("Signal Intelligence Dashboard")
    st.markdown("Transform signals into actionable insights with stability analysis, risk context, and impact simulation.")

    # Load data
    subjects, sites, studies, dim_study = load_all_data()

    if subjects.empty:
        st.error("No subject data found. Please run the Gold transformation pipeline first.")
        return

    # Sidebar controls
    st.sidebar.markdown("### Pipeline Controls")

    enriched_signals = load_enriched_signals()

    if enriched_signals is not None and not enriched_signals.empty:
        st.sidebar.success(f"{len(enriched_signals)} enriched signals loaded")
        if 'pipeline_run_timestamp' in enriched_signals.columns:
            last_run = enriched_signals['pipeline_run_timestamp'].max()
            st.sidebar.caption(f"Last run: {last_run}")
    else:
        st.sidebar.warning("No enriched signals found")

    if st.sidebar.button("Run Signal Intelligence Pipeline", type="primary"):
        with st.spinner("Running pipeline — this may take a few seconds..."):
            enriched_signals = run_pipeline_on_demand(subjects, dim_study)
            if enriched_signals is not None and not enriched_signals.empty:
                st.sidebar.success(f"Pipeline complete! {len(enriched_signals)} signals enriched.")
                st.rerun()
            else:
                st.sidebar.info("No active signals found in current data.")

    st.sidebar.markdown("---")
    st.sidebar.markdown("### Impact Simulation")
    resolved_fraction = st.sidebar.slider(
        "Resolution %", min_value=25, max_value=100, value=50, step=25,
        help="Projected improvement if this % of issues are resolved"
    )

    # If no enriched signals, show raw stats only
    if enriched_signals is None or enriched_signals.empty:
        st.info("Click **Run Signal Intelligence Pipeline** in the sidebar to analyze current signals.")

        st.markdown("### Current Signal Overview (Raw)")
        signal_cols = [col for col in subjects.columns if col.startswith('signal_') and col != 'any_signal']
        signal_counts = {}
        for col in signal_cols:
            count = int(subjects[col].sum())
            if count > 0:
                signal_counts[get_signal_display_name(col)] = count

        if signal_counts:
            c1, c2 = st.columns(2)
            with c1:
                st.metric("Subjects with Signals", int(subjects['any_signal'].sum()))
            with c2:
                st.metric("Total Signal Instances", sum(signal_counts.values()))
            signal_bar = pd.DataFrame(list(signal_counts.items()), columns=['Signal Type', 'Count'])
            st.bar_chart(signal_bar.set_index('Signal Type'))
        else:
            st.success("No active signals in current data!")
        return

    # Main tabs
    tab1, tab2, tab3, tab4 = st.tabs([
        "Executive View", "CRA Action Queue", "Data Manager Queue", "Study Lead View"
    ])

    with tab1:
        render_executive_view(enriched_signals, subjects, sites, studies)
    with tab2:
        render_cra_action_queue(enriched_signals, subjects)
    with tab3:
        render_dm_queue(enriched_signals, subjects)
    with tab4:
        render_study_lead_view(enriched_signals, subjects, sites, studies)


if __name__ == "__main__":
    main()
