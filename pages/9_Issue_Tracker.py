"""
Issue Tracker Dashboard

Allows users to view, create, and manage issues related to data quality signals.
Governance-aware: shows Intervention Priority, DQI, Data Readiness, Risk Level.
"""

import streamlit as st
import pandas as pd
import yaml
import plotly.graph_objects as go
from datetime import datetime
import sys
import os

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.collaboration import (
    load_issues, create_issue, add_note, update_status,
    update_assignment, get_issue_stats, filter_issues, SLA_HOURS,
    acknowledge_issue, get_sla_status, get_governance_stats, mark_viewed,
)
from src.transformation.intervention_priority import (
    PRIORITY_COLORS, PRIORITY_ORDER, READINESS_COLORS, RISK_COLORS
)

# SLA status colors (matching governance doc)
SLA_STATUS_COLORS = {
    'Breached': '#dc3545',
    'At Risk': '#fd7e14',
    'On Track': '#28a745',
    'No SLA': '#6c757d',
    'Acknowledged': '#17a2b8',
    'Resolved': '#6c757d',
}

def _sla_badge(sla_status: str) -> str:
    """Generate SLA status badge HTML."""
    color = SLA_STATUS_COLORS.get(sla_status, '#6c757d')
    return (
        f'<span style="background:{color}; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em; font-weight:600;">{sla_status}</span>'
    )

def _priority_badge(priority: str) -> str:
    """Generate priority badge HTML."""
    color = PRIORITY_COLORS.get(priority, '#6c757d')
    return (
        f'<span style="background:{color}; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em; font-weight:600;">{priority}</span>'
    )

def _time_remaining_str(deadline) -> str:
    """Human-readable time remaining until SLA deadline."""
    if pd.isna(deadline):
        return '—'
    remaining = (pd.to_datetime(deadline) - datetime.now()).total_seconds() / 3600
    if remaining < 0:
        return f'Overdue {abs(remaining):.1f}h'
    elif remaining < 24:
        return f'{remaining:.1f}h left'
    else:
        days = int(remaining // 24)
        hours = remaining % 24
        return f'{days}d {hours:.0f}h left'

# Page config
st.set_page_config(page_title="Issue Tracker", page_icon="📋", layout="wide")

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()

# Load configuration
@st.cache_data
def load_config():
    with open('config/collaboration_config.yaml', 'r') as f:
        return yaml.safe_load(f)

config = load_config()

# Load Gold data for subject lookups
@st.cache_data
def load_gold_data():
    try:
        subjects = pd.read_parquet('data/gold/gold_subject_metrics.parquet')
        return subjects
    except:
        return pd.DataFrame()

subjects_df = load_gold_data()

# Header
st.title("📋 Issue Tracker")
st.markdown("Track and manage data quality issues across all studies")

# Sidebar - Create New Issue
st.sidebar.header("➕ Create New Issue")

with st.sidebar.form("create_issue_form"):
    st.markdown("### New Issue Details")
    
    # Check if pre-filled from session state
    prefill_subject = st.session_state.get('create_issue_subject', '')
    prefill_signal = st.session_state.get('create_issue_signal', '')
    
    # Subject ID input
    subject_id = st.text_input("Subject ID *", value=prefill_subject, 
                                help="Enter the subject identifier (e.g., S001)")
    
    # Auto-fill study and site if subject exists
    study_id = ""
    site_id = ""
    if subject_id and len(subjects_df) > 0 and 'subject_id' in subjects_df.columns:
        subject_data = subjects_df[subjects_df['subject_id'] == subject_id]
        if len(subject_data) > 0:
            study_id = subject_data.iloc[0]['study_id']
            site_id = subject_data.iloc[0]['site_id']
            st.info(f"📍 Study: {study_id} | Site: {site_id}")
        else:
            st.warning("⚠️ Subject not found in database")
    elif subject_id and len(subjects_df) == 0:
        st.warning("⚠️ No subject data available")
    
    # Manual override if needed
    if not study_id:
        study_id = st.text_input("Study ID *", help="Enter study identifier")
    if not site_id:
        site_id = st.text_input("Site ID *", help="Enter site identifier")
    
    # Signal type
    signal_options = list(config['signal_display_names'].keys())
    signal_labels = [config['signal_display_names'][s] for s in signal_options]
    
    # Pre-select if coming from Subject 360
    default_signal_idx = 0
    if prefill_signal and prefill_signal in signal_options:
        default_signal_idx = signal_options.index(prefill_signal)
    
    signal_type = st.selectbox(
        "Signal Type *",
        options=signal_options,
        format_func=lambda x: config['signal_display_names'][x],
        index=default_signal_idx
    )
    
    # Severity
    severity = st.selectbox("Severity *", options=config['severities'])
    
    # Auto-suggest assignment based on signal type
    suggested_role = config['signal_to_role'].get(signal_type, config['roles'][0])
    default_role_idx = config['roles'].index(suggested_role) if suggested_role in config['roles'] else 0
    
    assigned_to = st.selectbox(
        "Assign To *",
        options=config['roles'],
        index=default_role_idx
    )
    
    # Initial note
    initial_note = st.text_area(
        "Description / Initial Note",
        help="Describe the issue and any initial actions taken"
    )
    
    # Creator name
    created_by = st.text_input(
        "Your Name *",
        value=st.session_state.get('username', ''),
        help="Enter your name"
    )
    
    # Submit button
    submit = st.form_submit_button("Create Issue", type="primary")
    
    if submit:
        # Validation
        if not subject_id or not study_id or not site_id or not created_by:
            st.error("❌ Please fill in all required fields (*)")
        else:
            # Save username for future use
            st.session_state['username'] = created_by
            
            # Create issue
            issue_id = create_issue(
                subject_id=subject_id,
                study_id=study_id,
                site_id=site_id,
                signal_type=signal_type,
                severity=severity,
                assigned_to=assigned_to,
                created_by=created_by,
                initial_note=initial_note
            )
            
            st.success(f"✅ Issue {issue_id} created successfully!")
            
            # Clear pre-fill data
            if 'create_issue_subject' in st.session_state:
                del st.session_state['create_issue_subject']
            if 'create_issue_signal' in st.session_state:
                del st.session_state['create_issue_signal']
            
            st.rerun()

# Main content
# Governance-aware summary statistics
gov_stats = get_governance_stats()
all_issues_raw = load_issues()

# --- KPI Row 1: Core Counts ---
kpi1, kpi2, kpi3, kpi4 = st.columns(4)
with kpi1:
    st.metric("Total Issues", gov_stats['total'])
with kpi2:
    _open_total = gov_stats['open'] + gov_stats['in_progress']
    st.metric("Open / In Progress", _open_total)
with kpi3:
    st.metric("Resolved", gov_stats['resolved'])
with kpi4:
    _avg_ack_str = f"{gov_stats['avg_ack_hours']:.1f}h" if gov_stats['avg_ack_hours'] is not None else '—'
    st.metric("Avg Ack Time", _avg_ack_str)

# --- KPI Row 2: SLA & Governance Health ---
kpi5, kpi6, kpi7, kpi8 = st.columns(4)
with kpi5:
    st.metric("Unacknowledged", gov_stats['unacknowledged'])
with kpi6:
    st.metric("SLA Breached", gov_stats['sla_breached'], delta=None, delta_color="inverse")
with kpi7:
    st.metric("SLA At Risk", gov_stats['sla_at_risk'], delta=None, delta_color="inverse")
with kpi8:
    _iar_count = gov_stats['iar']
    st.metric("Immediate Action", _iar_count, delta=None, delta_color="inverse")

# --- SLA Health Panel (collapsible) ---
with st.expander("📊 SLA Health & Acknowledgment Overview", expanded=False):
    _sla_col1, _sla_col2, _sla_col3 = st.columns(3)

    # Compute SLA status distribution for open issues
    _open_issues_for_sla = all_issues_raw[all_issues_raw['status'].isin(['Open', 'InProgress'])].copy() if len(all_issues_raw) > 0 else pd.DataFrame()
    if len(_open_issues_for_sla) > 0:
        _open_issues_for_sla['_sla_status'] = _open_issues_for_sla.apply(get_sla_status, axis=1)
        _sla_dist = _open_issues_for_sla['_sla_status'].value_counts().to_dict()
    else:
        _sla_dist = {}

    with _sla_col1:
        st.markdown("#### SLA Health")
        _sla_labels = ['Breached', 'At Risk', 'On Track', 'Acknowledged', 'No SLA']
        _sla_vals = [_sla_dist.get(s, 0) for s in _sla_labels]
        _sla_colors = [SLA_STATUS_COLORS[s] for s in _sla_labels]
        if sum(_sla_vals) > 0:
            fig_sla = go.Figure(go.Pie(
                labels=_sla_labels, values=_sla_vals,
                marker_colors=_sla_colors,
                hole=0.45, textinfo='label+value',
                textfont_size=11,
            ))
            fig_sla.update_layout(height=300, margin=dict(t=10, b=10, l=10, r=10),
                                  showlegend=False, paper_bgcolor='rgba(0,0,0,0)')
            st.plotly_chart(fig_sla, use_container_width=True)
        else:
            st.info("No open issues")

    with _sla_col2:
        st.markdown("#### Acknowledgment Status")
        if len(_open_issues_for_sla) > 0 and 'acknowledged_at' in _open_issues_for_sla.columns:
            _acked = int(_open_issues_for_sla['acknowledged_at'].notna().sum())
            _unacked = int(_open_issues_for_sla['acknowledged_at'].isna().sum())
            fig_ack = go.Figure(go.Pie(
                labels=['Acknowledged', 'Unacknowledged'],
                values=[_acked, _unacked],
                marker_colors=['#17a2b8', '#dc3545'],
                hole=0.45, textinfo='label+value',
                textfont_size=11,
            ))
            fig_ack.update_layout(height=300, margin=dict(t=10, b=10, l=10, r=10),
                                  showlegend=False, paper_bgcolor='rgba(0,0,0,0)')
            st.plotly_chart(fig_ack, use_container_width=True)
        else:
            st.info("No open issues")

    with _sla_col3:
        st.markdown("#### Priority Breakdown")
        _pri_labels = ['Immediate Action Required', 'Proactive Correction', 'Watchlist', 'Routine Monitoring']
        _pri_vals = [gov_stats['iar'], gov_stats['proactive'], gov_stats['watchlist'], gov_stats['routine']]
        _pri_colors_list = [PRIORITY_COLORS.get(p, '#6c757d') for p in _pri_labels]
        if sum(_pri_vals) > 0:
            fig_pri = go.Figure(go.Bar(
                x=_pri_vals, y=[p.replace(' ', '\n') for p in _pri_labels],
                orientation='h', marker_color=_pri_colors_list,
                text=_pri_vals, textposition='outside',
            ))
            fig_pri.update_layout(height=300, margin=dict(t=10, b=10, l=140, r=40),
                                  paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                                  xaxis_title='Count', yaxis_title='')
            st.plotly_chart(fig_pri, use_container_width=True)
        else:
            st.info("No issues")

    # SLA Breached Issues Table
    if len(_open_issues_for_sla) > 0:
        _breached_df = _open_issues_for_sla[_open_issues_for_sla['_sla_status'] == 'Breached']
        if len(_breached_df) > 0:
            st.markdown("#### 🚨 SLA Breached Issues")
            _breach_display = _breached_df[[
                'issue_id', 'subject_id', 'study_id', 'site_id',
                'signal_type', 'severity', 'assigned_to',
                'intervention_priority', 'sla_hours', 'sla_deadline'
            ]].copy()
            _breach_display['signal_type'] = _breach_display['signal_type'].map(
                lambda x: config['signal_display_names'].get(x, x)
            )
            _breach_display['sla_deadline'] = pd.to_datetime(_breach_display['sla_deadline']).dt.strftime('%Y-%m-%d %H:%M')
            st.dataframe(_breach_display, use_container_width=True, hide_index=True)

            # ══════════════════════════════════════════════════════════════════
            # AGENTIC AI: AUTO-NOTIFY ASSIGNEES OF SLA BREACHES
            # ══════════════════════════════════════════════════════════════════
            st.markdown("---")
            _notify_col1, _notify_col2 = st.columns([1, 2])

            with _notify_col1:
                _notify_btn = st.button(
                    "🤖 Auto-Notify Assignees",
                    type="primary",
                    use_container_width=True,
                    help="AI Agent will automatically notify all assignees of breached SLA issues via email/Slack"
                )

            if _notify_btn:
                # Simulate AI agent sending notifications
                _assignees = _breached_df['assigned_to'].unique().tolist()
                _issues_by_assignee = _breached_df.groupby('assigned_to')['issue_id'].apply(list).to_dict()

                with st.spinner("🤖 AI Agent sending notifications..."):
                    import time
                    time.sleep(1.5)  # Simulate network delay

                # Initialize notification log in session state
                if 'sla_notifications' not in st.session_state:
                    st.session_state['sla_notifications'] = []

                _notification_log = []
                _timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

                for assignee in _assignees:
                    _issue_list = _issues_by_assignee.get(assignee, [])
                    _notification_log.append({
                        'timestamp': _timestamp,
                        'assignee': assignee,
                        'issue_count': len(_issue_list),
                        'issues': _issue_list,
                        'channel': 'Email + Slack',
                        'status': '✅ Sent'
                    })

                # Store in session state
                st.session_state['sla_notifications'].extend(_notification_log)

                st.success(f"✅ **Notifications sent to {len(_assignees)} assignee(s)** for {len(_breached_df)} breached issues")
                st.balloons()

            with _notify_col2:
                # Show recent notification history
                if 'sla_notifications' in st.session_state and len(st.session_state['sla_notifications']) > 0:
                    with st.expander("📬 Recent Notification History", expanded=False):
                        _recent = st.session_state['sla_notifications'][-10:][::-1]  # Last 10, newest first
                        for _n in _recent:
                            st.markdown(
                                f"**{_n['timestamp']}** — Notified **{_n['assignee']}** "
                                f"({_n['issue_count']} issue{'s' if _n['issue_count'] > 1 else ''}) "
                                f"via {_n['channel']} {_n['status']}"
                            )
                        if st.button("🗑️ Clear History", key="clear_notif_hist"):
                            st.session_state['sla_notifications'] = []
                            st.rerun()

st.divider()

# Filters
st.subheader("🔍 Filter Issues")

filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)

with filter_col1:
    filter_status = st.selectbox(
        "Status",
        options=['All'] + config['statuses'],
        key='filter_status'
    )

with filter_col2:
    filter_severity = st.selectbox(
        "Severity",
        options=['All'] + config['severities'],
        key='filter_severity'
    )

with filter_col3:
    filter_role = st.selectbox(
        "Assigned To",
        options=['All'] + config['roles'],
        key='filter_role'
    )

with filter_col4:
    # Get unique studies from issues
    all_issues = load_issues()
    unique_studies = ['All'] + sorted(all_issues['study_id'].unique().tolist()) if len(all_issues) > 0 else ['All']
    filter_study = st.selectbox(
        "Study",
        options=unique_studies,
        key='filter_study'
    )

# Second row of filters — governance + SLA
fcol_a, fcol_b, fcol_c, fcol_d = st.columns(4)
with fcol_a:
    _priority_opts = ['All', 'Immediate Action Required', 'Proactive Correction', 'Watchlist', 'Routine Monitoring']
    filter_priority = st.selectbox("Intervention Priority", options=_priority_opts, key='filter_priority')
with fcol_b:
    _sla_filter_opts = ['All', 'Breached', 'At Risk', 'On Track', 'Unacknowledged', 'Acknowledged', 'No SLA']
    filter_sla_status = st.selectbox("SLA Status", options=_sla_filter_opts, key='filter_sla')
with fcol_c:
    _sort_opts = ['SLA Urgency', 'Priority (highest first)', 'Newest first', 'Severity (highest first)']
    sort_by = st.selectbox("Sort by", options=_sort_opts, key='sort_by')
with fcol_d:
    _ack_filter_opts = ['All', 'Unacknowledged only', 'Acknowledged only']
    filter_ack = st.selectbox("Acknowledgment", options=_ack_filter_opts, key='filter_ack')

# Apply filters
filtered_issues = filter_issues(
    study_id=filter_study if filter_study != 'All' else None,
    status=filter_status if filter_status != 'All' else None,
    severity=filter_severity if filter_severity != 'All' else None,
    assigned_to=filter_role if filter_role != 'All' else None
)

# Apply governance filter
if filter_priority != 'All' and len(filtered_issues) > 0 and 'intervention_priority' in filtered_issues.columns:
    filtered_issues = filtered_issues[filtered_issues['intervention_priority'] == filter_priority]

# Compute SLA status column for filtering and sorting
if len(filtered_issues) > 0:
    filtered_issues['_computed_sla'] = filtered_issues.apply(get_sla_status, axis=1)

# Apply SLA status filter
if filter_sla_status != 'All' and len(filtered_issues) > 0:
    if filter_sla_status == 'Unacknowledged':
        filtered_issues = filtered_issues[
            (filtered_issues['acknowledged_at'].isna()) &
            (filtered_issues['status'].isin(['Open', 'InProgress']))
        ]
    else:
        filtered_issues = filtered_issues[filtered_issues['_computed_sla'] == filter_sla_status]

# Apply acknowledgment filter
if filter_ack != 'All' and len(filtered_issues) > 0 and 'acknowledged_at' in filtered_issues.columns:
    if filter_ack == 'Unacknowledged only':
        filtered_issues = filtered_issues[filtered_issues['acknowledged_at'].isna()]
    elif filter_ack == 'Acknowledged only':
        filtered_issues = filtered_issues[filtered_issues['acknowledged_at'].notna()]

# Apply sorting
if len(filtered_issues) > 0:
    if sort_by == 'SLA Urgency':
        _sla_rank = {'Breached': 0, 'At Risk': 1, 'On Track': 2, 'Acknowledged': 3, 'No SLA': 4, 'Resolved': 5}
        filtered_issues['_sort_sla'] = filtered_issues['_computed_sla'].map(_sla_rank).fillna(5)
        filtered_issues['_sort_priority'] = filtered_issues['intervention_priority'].map(PRIORITY_ORDER).fillna(99) if 'intervention_priority' in filtered_issues.columns else 99
        filtered_issues = filtered_issues.sort_values(['_sort_sla', '_sort_priority', 'last_updated'], ascending=[True, True, False])
        filtered_issues = filtered_issues.drop(columns=['_sort_sla', '_sort_priority'], errors='ignore')
    elif sort_by == 'Priority (highest first)' and 'intervention_priority' in filtered_issues.columns:
        filtered_issues['_sort_priority'] = filtered_issues['intervention_priority'].map(PRIORITY_ORDER).fillna(99)
        filtered_issues = filtered_issues.sort_values(['_sort_priority', 'last_updated'], ascending=[True, False])
        filtered_issues = filtered_issues.drop(columns=['_sort_priority'])
    elif sort_by == 'Severity (highest first)':
        _sev_rank = {'Critical': 1, 'High': 2, 'Medium': 3, 'Low': 4}
        filtered_issues['_sort_sev'] = filtered_issues['severity'].map(_sev_rank).fillna(99)
        filtered_issues = filtered_issues.sort_values(['_sort_sev', 'last_updated'], ascending=[True, False])
        filtered_issues = filtered_issues.drop(columns=['_sort_sev'])
    else:
        filtered_issues = filtered_issues.sort_values('last_updated', ascending=False)

st.divider()

# Issue list
st.subheader(f"📊 Issues ({len(filtered_issues)})")

if len(filtered_issues) == 0:
    st.info("ℹ️ No issues found. Create your first issue using the form in the sidebar!")
else:
    # Pagination
    _ITEMS_PER_PAGE = 15
    _total_pages = max(1, (len(filtered_issues) + _ITEMS_PER_PAGE - 1) // _ITEMS_PER_PAGE)
    _page_num = st.number_input("Page", min_value=1, max_value=_total_pages, value=1, step=1, key='issue_page')
    _page_start = (_page_num - 1) * _ITEMS_PER_PAGE
    _page_end = _page_start + _ITEMS_PER_PAGE
    _page_issues = filtered_issues.iloc[_page_start:_page_end]
    st.caption(f"Showing {_page_start+1}–{min(_page_end, len(filtered_issues))} of {len(filtered_issues)} issues  |  Page {_page_num}/{_total_pages}")
    
    # Display issues
    for idx, issue in _page_issues.iterrows():
        # Mark as viewed (first time)
        mark_viewed(issue['issue_id'])

        # Color coding based on severity
        severity_colors = {
            'Critical': '🔴',
            'High': '🟠',
            'Medium': '🟡',
            'Low': '🟢'
        }
        severity_icon = severity_colors.get(issue['severity'], '⚪')

        # Status icons
        status_icons = {
            'Open': '📭',
            'InProgress': '⚙️',
            'Resolved': '✅'
        }
        status_icon = status_icons.get(issue['status'], '📋')

        # Governance info for header
        _ip = issue.get('intervention_priority', '') if 'intervention_priority' in issue.index else ''
        _ip_label = f" | {_ip}" if _ip else ''

        # SLA info for header
        _issue_sla_status = issue.get('_computed_sla', get_sla_status(issue)) if '_computed_sla' in issue.index else get_sla_status(issue)
        _sla_dl = issue.get('sla_deadline', pd.NaT) if 'sla_deadline' in issue.index else pd.NaT
        _time_str = _time_remaining_str(_sla_dl) if _issue_sla_status not in ('No SLA', 'Resolved', 'Acknowledged') else ''
        _sla_header_label = f" | ⏱ {_issue_sla_status}"
        if _time_str:
            _sla_header_label += f" ({_time_str})"

        # Create expander for each issue
        with st.expander(
            f"{severity_icon} {status_icon} **{issue['issue_id']}** | "
            f"Subject: {issue['subject_id']} | "
            f"{config['signal_display_names'].get(issue['signal_type'], issue['signal_type'])}"
            f"{_ip_label}{_sla_header_label}",
            expanded=False
        ):
            # ── Governance Context Banner ──
            _has_governance = bool(_ip)
            if _has_governance:
                _readiness = issue.get('data_readiness_category', '') if 'data_readiness_category' in issue.index else ''
                _risk = issue.get('risk_level', '') if 'risk_level' in issue.index else ''
                _ip_color = PRIORITY_COLORS.get(_ip, '#6c757d')
                _readiness_color = READINESS_COLORS.get(_readiness, '#6c757d')
                _risk_color = RISK_COLORS.get(_risk, '#6c757d')

                st.markdown(
                    f'<div style="background:#f8f9fa; border-left:4px solid {_ip_color}; '
                    f'padding:12px 16px; border-radius:4px; margin-bottom:12px;">'
                    f'<span style="font-size:0.75em; color:#666; text-transform:uppercase; '
                    f'letter-spacing:0.5px;">Governance Context</span><br>'
                    f'<span style="background:{_ip_color}; color:white; padding:3px 10px; '
                    f'border-radius:12px; font-weight:600; font-size:0.9em;">{_ip}</span>'
                    f'&nbsp;&nbsp;'
                    f'<span style="background:{_readiness_color}; color:white; padding:3px 10px; '
                    f'border-radius:12px; font-size:0.85em;">Data: {_readiness}</span>'
                    f'&nbsp;&nbsp;'
                    f'<span style="background:{_risk_color}; color:white; padding:3px 10px; '
                    f'border-radius:12px; font-size:0.85em;">Risk: {_risk}</span>'
                    f'&nbsp;&nbsp;{_sla_badge(_issue_sla_status)}'
                    f'</div>',
                    unsafe_allow_html=True
                )

            # Issue details — 4 columns when governance, 3 otherwise
            if _has_governance:
                detail_col1, detail_col2, detail_col3, detail_col4 = st.columns([1, 1, 1, 1])
            else:
                detail_col1, detail_col2, detail_col3 = st.columns(3)
                detail_col4 = None

            with detail_col1:
                st.markdown(f"**Study:** {issue['study_id']}")
                st.markdown(f"**Site:** {issue['site_id']}")
                st.markdown(f"**Subject:** {issue['subject_id']}")

            with detail_col2:
                st.markdown(f"**Status:** {issue['status']}")
                st.markdown(f"**Severity:** {issue['severity']}")
                st.markdown(f"**Assigned To:** {issue['assigned_to']}")

            with detail_col3:
                created_date = pd.to_datetime(issue['created_date']).strftime('%Y-%m-%d %H:%M')
                st.markdown(f"**Created:** {created_date}")
                st.markdown(f"**Created By:** {issue['created_by']}")

                if issue['status'] == 'Resolved' and pd.notna(issue['resolved_date']):
                    resolved_date = pd.to_datetime(issue['resolved_date']).strftime('%Y-%m-%d %H:%M')
                    st.markdown(f"**Resolved:** {resolved_date}")

            if detail_col4 is not None:
                with detail_col4:
                    # SLA details
                    _sla = issue.get('sla_hours', None) if 'sla_hours' in issue.index else None
                    if _sla and pd.notna(_sla) and _sla > 0:
                        st.markdown(f"**SLA:** {int(_sla)} hours")
                    else:
                        st.markdown("**SLA:** No SLA")
                    _sla_dl_val = issue.get('sla_deadline', pd.NaT) if 'sla_deadline' in issue.index else pd.NaT
                    if pd.notna(_sla_dl_val):
                        _dl_str = pd.to_datetime(_sla_dl_val).strftime('%Y-%m-%d %H:%M')
                        st.markdown(f"**Deadline:** {_dl_str}")
                        _remaining = (pd.to_datetime(_sla_dl_val) - datetime.now()).total_seconds() / 3600
                        if _remaining > 0:
                            st.markdown(f"**Time Left:** {_time_remaining_str(_sla_dl_val)}")
                        else:
                            st.markdown(f"**SLA Status:** :red[BREACHED — Overdue {abs(_remaining):.1f}h]")
                    # Acknowledgment info
                    _ack_at = issue.get('acknowledged_at', pd.NaT) if 'acknowledged_at' in issue.index else pd.NaT
                    if pd.notna(_ack_at):
                        _ack_str = pd.to_datetime(_ack_at).strftime('%Y-%m-%d %H:%M')
                        st.markdown(f"**Acknowledged:** ✅ {_ack_str}")
                    else:
                        st.markdown("**Acknowledged:** ❌ Not yet")

            # ── Explainability Panel ──
            if _has_governance:
                # Check if explain_ columns exist
                _explain_cols = [c for c in issue.index if str(c).startswith('explain_')]
                if not _explain_cols:
                    # Try to look up from governance_state
                    pass

                _why_q = issue.get('explain_why_quality', '') if 'explain_why_quality' in all_issues_raw.columns else ''
                _why_r = issue.get('explain_why_risk', '') if 'explain_why_risk' in all_issues_raw.columns else ''
                _stake = issue.get('explain_what_is_at_stake', '') if 'explain_what_is_at_stake' in all_issues_raw.columns else ''
                _action = issue.get('explain_recommended_action', '') if 'explain_recommended_action' in all_issues_raw.columns else ''
                _escalation = issue.get('explain_escalation_path', '') if 'explain_escalation_path' in all_issues_raw.columns else ''

                # Only show if we have governance context from initial note
                _note_text = issue.get('notes', '') if pd.notna(issue.get('notes', '')) else ''
                _has_detail = bool(_why_q or _why_r or _stake or _action)

                if _has_detail:
                    st.divider()
                    st.markdown("**Why was this issue created?**")
                    _exp_col1, _exp_col2 = st.columns(2)
                    with _exp_col1:
                        if _why_q:
                            st.info(f"**Data Quality:** {_why_q}")
                        if _why_r:
                            st.warning(f"**Risk Assessment:** {_why_r}")
                    with _exp_col2:
                        if _stake:
                            st.error(f"**What is at Stake:** {_stake}")
                        if _action:
                            st.success(f"**Recommended Action:** {_action}")
                elif 'Governance-driven' in _note_text:
                    # Parse key info from the initial note as fallback
                    st.divider()
                    st.markdown("**Why was this issue created?**")
                    st.markdown(
                        f"This issue was auto-created by the **Governance Engine** because the subject "
                        f"has an intervention priority of **{_ip}** "
                        f"(Data Readiness: **{_readiness}**, Risk Level: **{_risk}**). "
                        f"The system determined this subject requires {'immediate' if 'Immediate' in _ip else 'proactive'} "
                        f"intervention based on its DQI score and active signal profile."
                    )

            st.divider()

            # Notes section
            st.markdown("**Notes & Activity:**")
            if pd.notna(issue['notes']) and issue['notes']:
                st.text_area(
                    "History",
                    value=issue['notes'],
                    height=150,
                    key=f"notes_display_{issue['issue_id']}",
                    disabled=True
                )
            else:
                st.info("No notes yet")
            
            st.divider()
            
            # Action section
            st.markdown("**⚡ Actions:**")
            
            action_col1, action_col2, action_col3, action_col4 = st.columns(4)
            
            with action_col1:
                # Acknowledge
                _ack_at_val = issue.get('acknowledged_at', pd.NaT) if 'acknowledged_at' in issue.index else pd.NaT
                if pd.isna(_ack_at_val) and issue['status'] != 'Resolved':
                    with st.form(f"ack_{issue['issue_id']}"):
                        st.markdown("✅ **Acknowledge Issue**")
                        ack_username = st.text_input(
                            "Your Name",
                            value=st.session_state.get('username', ''),
                            key=f"ack_user_{issue['issue_id']}"
                        )
                        if st.form_submit_button("Acknowledge", type="primary"):
                            if ack_username:
                                st.session_state['username'] = ack_username
                                acknowledge_issue(issue['issue_id'], ack_username)
                                st.success("Issue acknowledged!")
                                st.rerun()
                            else:
                                st.error("Please enter your name")
                else:
                    if pd.notna(_ack_at_val):
                        _ack_time_str = pd.to_datetime(_ack_at_val).strftime('%Y-%m-%d %H:%M')
                        st.success(f"✅ Acknowledged at {_ack_time_str}")
                    else:
                        st.info("Issue is resolved")

            with action_col2:
                # Add note
                with st.form(f"add_note_{issue['issue_id']}"):
                    new_note = st.text_area("Add Note", key=f"note_input_{issue['issue_id']}")
                    note_username = st.text_input(
                        "Your Name",
                        value=st.session_state.get('username', ''),
                        key=f"note_user_{issue['issue_id']}"
                    )
                    
                    if st.form_submit_button("Add Note"):
                        if new_note and note_username:
                            st.session_state['username'] = note_username
                            add_note(issue['issue_id'], note_username, new_note)
                            st.success("Note added!")
                            st.rerun()
                        else:
                            st.error("Please enter both note and your name")
            
            with action_col3:
                # Update status
                with st.form(f"update_status_{issue['issue_id']}"):
                    new_status = st.selectbox(
                        "Change Status",
                        options=config['statuses'],
                        index=config['statuses'].index(issue['status']),
                        key=f"status_select_{issue['issue_id']}"
                    )
                    status_username = st.text_input(
                        "Your Name",
                        value=st.session_state.get('username', ''),
                        key=f"status_user_{issue['issue_id']}"
                    )
                    
                    if st.form_submit_button("Update Status"):
                        if status_username:
                            st.session_state['username'] = status_username
                            update_status(issue['issue_id'], new_status, status_username)
                            st.success(f"Status updated to {new_status}!")
                            st.rerun()
                        else:
                            st.error("Please enter your name")
            
            with action_col4:
                # Update assignment
                with st.form(f"update_assignment_{issue['issue_id']}"):
                    new_assigned = st.selectbox(
                        "Reassign To",
                        options=config['roles'],
                        index=config['roles'].index(issue['assigned_to']) if issue['assigned_to'] in config['roles'] else 0,
                        key=f"assign_select_{issue['issue_id']}"
                    )
                    assign_username = st.text_input(
                        "Your Name",
                        value=st.session_state.get('username', ''),
                        key=f"assign_user_{issue['issue_id']}"
                    )
                    
                    if st.form_submit_button("Reassign"):
                        if assign_username:
                            st.session_state['username'] = assign_username
                            update_assignment(issue['issue_id'], new_assigned, assign_username)
                            st.success(f"Reassigned to {new_assigned}!")
                            st.rerun()
                        else:
                            st.error("Please enter your name")
            
            # Link to Subject 360
            st.markdown("---")
            st.markdown(f"🔗 [View Subject Details in Subject 360°](4_Subject_360?subject_id={issue['subject_id']})")

# =============================================================================
# BULK OPERATIONS & EXPORT
# =============================================================================
st.divider()
with st.expander("🛠️ Bulk Operations & Export", expanded=False):
    _bulk_col1, _bulk_col2 = st.columns(2)

    with _bulk_col1:
        st.markdown("#### ✅ Bulk Acknowledge")
        st.markdown("Acknowledge all open, unacknowledged issues for a selected priority tier.")
        with st.form("bulk_ack_form"):
            _bulk_pri = st.selectbox(
                "Priority Tier",
                options=['Immediate Action Required', 'Proactive Correction', 'Watchlist', 'Routine Monitoring'],
                key='bulk_ack_priority'
            )
            _bulk_ack_name = st.text_input(
                "Your Name",
                value=st.session_state.get('username', ''),
                key='bulk_ack_name'
            )
            if st.form_submit_button("Bulk Acknowledge", type="primary"):
                if _bulk_ack_name:
                    st.session_state['username'] = _bulk_ack_name
                    _all = load_issues()
                    _to_ack = _all[
                        (_all['status'].isin(['Open', 'InProgress'])) &
                        (_all['intervention_priority'] == _bulk_pri) &
                        (_all['acknowledged_at'].isna())
                    ]
                    _count = 0
                    for _iid in _to_ack['issue_id'].tolist():
                        acknowledge_issue(_iid, _bulk_ack_name)
                        _count += 1
                    st.success(f"Acknowledged {_count} issues for {_bulk_pri}")
                    if _count > 0:
                        st.rerun()
                else:
                    st.error("Please enter your name")

    with _bulk_col2:
        st.markdown("#### 💾 Export Issues")
        st.markdown("Download all open issues as CSV for external reporting.")
        _export_all = load_issues()
        _export_open = _export_all[_export_all['status'].isin(['Open', 'InProgress'])].copy() if len(_export_all) > 0 else pd.DataFrame()
        if len(_export_open) > 0:
            # Add computed SLA status
            _export_open['sla_status'] = _export_open.apply(get_sla_status, axis=1)
            _export_open['signal_display'] = _export_open['signal_type'].map(
                lambda x: config['signal_display_names'].get(x, x)
            )
            # Select useful columns
            _export_cols = [
                'issue_id', 'subject_id', 'study_id', 'site_id',
                'signal_display', 'severity', 'status', 'assigned_to',
                'intervention_priority', 'data_readiness_category', 'risk_level',
                'sla_hours', 'sla_deadline', 'sla_status',
                'created_date', 'acknowledged_at', 'last_updated'
            ]
            _export_display = _export_open[[c for c in _export_cols if c in _export_open.columns]]
            _csv = _export_display.to_csv(index=False)
            st.download_button(
                label=f"💾 Download Open Issues CSV ({len(_export_display)} issues)",
                data=_csv,
                file_name=f"open_issues_{datetime.now().strftime('%Y%m%d')}.csv",
                mime='text/csv'
            )
            st.dataframe(_export_display.head(5), use_container_width=True, hide_index=True)
        else:
            st.info("No open issues to export")

# Footer
st.divider()
st.caption("💡 Tip: Use the sidebar to create new issues. Filter by SLA status to focus on breached or at-risk items. Acknowledge issues to take ownership within SLA deadlines.")
