"""
Issue Manager Module

Provides CRUD operations for issue tracking using a simple Parquet file backend.
No database required - all data stored in data/collaboration/issues.parquet
"""

import pandas as pd
import os
from datetime import datetime
import uuid
from typing import Optional, Dict, List

import json

# Path to issues data file
ISSUES_FILE = "data/collaboration/issues.parquet"

# SLA hours per intervention priority tier
SLA_HOURS = {
    'Immediate Action Required': 24,
    'Proactive Correction': 72,
    'Watchlist': 168,
    'Routine Monitoring': None,
}

# Governance-aware schema columns (new additions)
GOVERNANCE_COLUMNS = [
    'data_readiness_category', 'risk_level', 'intervention_priority',
    'assigned_to_auto', 'assignment_history',
    'viewed_at', 'acknowledged_at',
    'sla_hours', 'sla_deadline',
    'escalation_triggered', 'escalated_to',
]

def _ensure_collaboration_dir():
    """Ensure the collaboration data directory exists"""
    os.makedirs(os.path.dirname(ISSUES_FILE), exist_ok=True)

def load_issues() -> pd.DataFrame:
    """
    Load all issues from Parquet file.
    
    Returns:
        DataFrame with all issues, or empty DataFrame with schema if file doesn't exist
    """
    if os.path.exists(ISSUES_FILE):
        df = pd.read_parquet(ISSUES_FILE)
        # Ensure datetime columns are properly typed
        if 'created_date' in df.columns:
            df['created_date'] = pd.to_datetime(df['created_date'])
        if 'resolved_date' in df.columns:
            df['resolved_date'] = pd.to_datetime(df['resolved_date'])
        if 'last_updated' in df.columns:
            df['last_updated'] = pd.to_datetime(df['last_updated'])
        # Normalize governance columns — backwards compat with pre-governance parquet files
        for col in GOVERNANCE_COLUMNS:
            if col not in df.columns:
                if col in ('viewed_at', 'acknowledged_at', 'sla_deadline'):
                    df[col] = pd.NaT
                elif col == 'sla_hours':
                    df[col] = None
                elif col == 'escalation_triggered':
                    df[col] = False
                else:
                    df[col] = ""
        # Parse datetime governance columns
        for col in ('viewed_at', 'acknowledged_at', 'sla_deadline'):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        return df
    else:
        # Return empty DataFrame with schema
        return pd.DataFrame(columns=[
            'issue_id', 'subject_id', 'study_id', 'site_id',
            'signal_type', 'severity', 'status', 'assigned_to',
            'created_date', 'created_by', 'notes', 'resolved_date',
            'last_updated',
            # Governance columns
            'data_readiness_category', 'risk_level', 'intervention_priority',
            'assigned_to_auto', 'assignment_history',
            'viewed_at', 'acknowledged_at',
            'sla_hours', 'sla_deadline',
            'escalation_triggered', 'escalated_to',
        ])

def create_issue(
    subject_id: str,
    study_id: str,
    site_id: str,
    signal_type: str,
    severity: str,
    assigned_to: str,
    created_by: str,
    initial_note: str = "",
    # Governance fields (optional — populated when created from governance engine)
    data_readiness_category: str = "",
    risk_level: str = "",
    intervention_priority: str = "",
    sla_hours_override: Optional[int] = None,
) -> str:
    """
    Create a new issue.
    
    Args:
        subject_id: Subject identifier
        study_id: Study identifier
        site_id: Site identifier
        signal_type: Type of signal that triggered the issue
        severity: Critical/High/Medium/Low
        assigned_to: Role or person assigned to
        created_by: Username of creator
        initial_note: Optional initial note/description
    
    Returns:
        The generated issue_id
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    
    # Generate unique issue ID
    issue_id = f"ISS-{str(uuid.uuid4())[:8].upper()}"
    
    # Format initial note with timestamp
    notes = ""
    if initial_note:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        notes = f"[{timestamp}] {created_by}: {initial_note}"
    
    # Determine SLA
    _sla = sla_hours_override if sla_hours_override is not None else SLA_HOURS.get(intervention_priority)
    _sla_deadline = (datetime.now() + pd.Timedelta(hours=_sla)) if _sla else pd.NaT
    _tstamp = datetime.now().strftime('%Y-%m-%dT%H:%M')
    _history = json.dumps([{'assigned_to': assigned_to, 'assigned_by': created_by, 'timestamp': _tstamp}])

    new_issue = {
        'issue_id': issue_id,
        'subject_id': subject_id,
        'study_id': study_id,
        'site_id': site_id,
        'signal_type': signal_type,
        'severity': severity,
        'status': 'Open',
        'assigned_to': assigned_to,
        'created_date': datetime.now(),
        'created_by': created_by,
        'notes': notes,
        'resolved_date': pd.NaT,
        'last_updated': datetime.now(),
        # Governance
        'data_readiness_category': data_readiness_category,
        'risk_level': risk_level,
        'intervention_priority': intervention_priority,
        'assigned_to_auto': assigned_to,
        'assignment_history': _history,
        'viewed_at': pd.NaT,
        'acknowledged_at': pd.NaT,
        'sla_hours': _sla,
        'sla_deadline': _sla_deadline,
        'escalation_triggered': False,
        'escalated_to': '',
    }

    # Append new issue
    issues = pd.concat([issues, pd.DataFrame([new_issue])], ignore_index=True)
    issues.to_parquet(ISSUES_FILE, index=False)
    
    return issue_id

def add_note(issue_id: str, username: str, note_text: str) -> bool:
    """
    Add a note to an existing issue.
    
    Args:
        issue_id: Issue identifier
        username: Username adding the note
        note_text: Note content
    
    Returns:
        True if successful, False if issue not found
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    
    if issue_id not in issues['issue_id'].values:
        return False
    
    idx = issues[issues['issue_id'] == issue_id].index[0]
    
    # Format new note with timestamp
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    new_note = f"\n[{timestamp}] {username}: {note_text}"
    
    # Append to existing notes
    current_notes = issues.at[idx, 'notes']
    if pd.isna(current_notes) or current_notes == "":
        issues.at[idx, 'notes'] = new_note.strip()
    else:
        issues.at[idx, 'notes'] = current_notes + new_note
    
    issues.at[idx, 'last_updated'] = datetime.now()
    
    issues.to_parquet(ISSUES_FILE, index=False)
    return True

def update_status(issue_id: str, new_status: str, username: str) -> bool:
    """
    Update issue status.
    
    Args:
        issue_id: Issue identifier
        new_status: New status (Open/InProgress/Resolved)
        username: Username making the change
    
    Returns:
        True if successful, False if issue not found
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    
    if issue_id not in issues['issue_id'].values:
        return False
    
    idx = issues[issues['issue_id'] == issue_id].index[0]
    old_status = issues.at[idx, 'status']
    
    # Update status
    issues.at[idx, 'status'] = new_status
    issues.at[idx, 'last_updated'] = datetime.now()
    
    # Set resolved date if status is Resolved
    if new_status == 'Resolved':
        issues.at[idx, 'resolved_date'] = datetime.now()
    elif old_status == 'Resolved' and new_status != 'Resolved':
        # Clear resolved date if reopening
        issues.at[idx, 'resolved_date'] = pd.NaT
    
    # Add auto-note about status change
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    auto_note = f"\n[{timestamp}] System: Status changed from {old_status} to {new_status} by {username}"
    
    current_notes = issues.at[idx, 'notes']
    if pd.isna(current_notes) or current_notes == "":
        issues.at[idx, 'notes'] = auto_note.strip()
    else:
        issues.at[idx, 'notes'] = current_notes + auto_note
    
    issues.to_parquet(ISSUES_FILE, index=False)
    return True

def update_assignment(issue_id: str, new_assigned_to: str, username: str) -> bool:
    """
    Update issue assignment.
    
    Args:
        issue_id: Issue identifier
        new_assigned_to: New assignee (role or person)
        username: Username making the change
    
    Returns:
        True if successful, False if issue not found
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    
    if issue_id not in issues['issue_id'].values:
        return False
    
    idx = issues[issues['issue_id'] == issue_id].index[0]
    old_assigned = issues.at[idx, 'assigned_to']
    
    # Update assignment
    issues.at[idx, 'assigned_to'] = new_assigned_to
    issues.at[idx, 'last_updated'] = datetime.now()
    
    # Add auto-note about assignment change
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    auto_note = f"\n[{timestamp}] System: Reassigned from {old_assigned} to {new_assigned_to} by {username}"
    
    current_notes = issues.at[idx, 'notes']
    if pd.isna(current_notes) or current_notes == "":
        issues.at[idx, 'notes'] = auto_note.strip()
    else:
        issues.at[idx, 'notes'] = current_notes + auto_note
    
    issues.to_parquet(ISSUES_FILE, index=False)
    return True

def get_issue_stats() -> Dict[str, int]:
    """
    Get summary statistics about issues.
    
    Returns:
        Dictionary with counts: total, open, in_progress, resolved
    """
    issues = load_issues()
    
    if len(issues) == 0:
        return {
            'total': 0,
            'open': 0,
            'in_progress': 0,
            'resolved': 0,
            'critical': 0,
            'high': 0
        }
    
    return {
        'total': len(issues),
        'open': len(issues[issues['status'] == 'Open']),
        'in_progress': len(issues[issues['status'] == 'InProgress']),
        'resolved': len(issues[issues['status'] == 'Resolved']),
        'critical': len(issues[issues['severity'] == 'Critical']),
        'high': len(issues[issues['severity'] == 'High'])
    }

def get_issue_by_id(issue_id: str) -> Optional[Dict]:
    """
    Get a single issue by ID.
    
    Args:
        issue_id: Issue identifier
    
    Returns:
        Dictionary with issue data, or None if not found
    """
    issues = load_issues()
    
    if issue_id not in issues['issue_id'].values:
        return None
    
    issue_row = issues[issues['issue_id'] == issue_id].iloc[0]
    return issue_row.to_dict()

def filter_issues(
    study_id: Optional[str] = None,
    site_id: Optional[str] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    assigned_to: Optional[str] = None,
    signal_type: Optional[str] = None
) -> pd.DataFrame:
    """
    Filter issues by various criteria.
    
    Args:
        study_id: Filter by study
        site_id: Filter by site
        status: Filter by status
        severity: Filter by severity
        assigned_to: Filter by assignee
        signal_type: Filter by signal type
    
    Returns:
        Filtered DataFrame
    """
    issues = load_issues()
    
    if len(issues) == 0:
        return issues
    
    # Apply filters
    if study_id:
        issues = issues[issues['study_id'] == study_id]
    if site_id:
        issues = issues[issues['site_id'] == site_id]
    if status:
        issues = issues[issues['status'] == status]
    if severity:
        issues = issues[issues['severity'] == severity]
    if assigned_to:
        issues = issues[issues['assigned_to'] == assigned_to]
    if signal_type:
        issues = issues[issues['signal_type'] == signal_type]
    
    return issues


# =============================================================================
# HELPER FUNCTIONS FOR AUTO-DETECTION
# =============================================================================

def check_issue_exists(subject_id: str, signal_type: str, study_id: Optional[str] = None) -> bool:
    """
    Check if an open issue already exists for a subject+signal combination.
    
    This prevents duplicate issues from being created for the same signal.
    
    Args:
        subject_id: Subject identifier
        signal_type: Signal type to check
        study_id: Optional study filter for performance
    
    Returns:
        True if an open issue exists, False otherwise
    """
    issues = load_issues()
    
    if len(issues) == 0:
        return False
    
    # Filter for this subject and signal
    mask = (
        (issues['subject_id'] == subject_id) &
        (issues['signal_type'] == signal_type) &
        (issues['status'].isin(['Open', 'InProgress']))
    )
    
    if study_id:
        mask = mask & (issues['study_id'] == study_id)
    
    return mask.any()


def check_subject_issue_exists(subject_id: str, study_id: Optional[str] = None) -> bool:
    """
    Check if ANY open governance-created issue exists for a subject (consolidated mode).

    Unlike check_issue_exists() which checks subject+signal, this checks by
    subject alone — used by governance-driven auto-detection where one
    consolidated issue is created per subject regardless of signal count.

    Args:
        subject_id: Subject identifier (subject_key from governance_state)
        study_id: Optional study filter for performance

    Returns:
        True if an open issue exists for this subject, False otherwise
    """
    issues = load_issues()

    if len(issues) == 0:
        return False

    mask = (
        (issues['subject_id'] == subject_id) &
        (issues['status'].isin(['Open', 'InProgress']))
    )

    if study_id:
        mask = mask & (issues['study_id'] == study_id)

    return mask.any()


def get_open_issues_for_subject(subject_id: str, study_id: Optional[str] = None) -> pd.DataFrame:
    """
    Get all open issues for a specific subject.
    
    Args:
        subject_id: Subject identifier
        study_id: Optional study filter
    
    Returns:
        DataFrame of open issues for the subject
    """
    issues = load_issues()
    
    if len(issues) == 0:
        return pd.DataFrame()
    
    mask = (
        (issues['subject_id'] == subject_id) &
        (issues['status'].isin(['Open', 'InProgress']))
    )
    
    if study_id:
        mask = mask & (issues['study_id'] == study_id)
    
    return issues[mask]


def bulk_create_issues(issues_data: List[Dict]) -> List[str]:
    """
    Create multiple issues efficiently in a single operation.
    
    Args:
        issues_data: List of dictionaries, each containing issue data:
            - subject_id, study_id, site_id, signal_type, severity,
              assigned_to, created_by, initial_note
    
    Returns:
        List of created issue IDs
    """
    _ensure_collaboration_dir()
    existing_issues = load_issues()
    
    new_issues = []
    created_ids = []
    
    for issue_data in issues_data:
        # Generate unique issue ID
        issue_id = f"ISS-{str(uuid.uuid4())[:8].upper()}"
        
        # Format initial note with timestamp
        notes = ""
        if issue_data.get('initial_note'):
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
            notes = f"[{timestamp}] {issue_data['created_by']}: {issue_data['initial_note']}"
        
        _ip = issue_data.get('intervention_priority', '')
        _sla = issue_data.get('sla_hours') if issue_data.get('sla_hours') is not None else SLA_HOURS.get(_ip)
        _sla_deadline = (datetime.now() + pd.Timedelta(hours=_sla)) if _sla else pd.NaT
        _tstamp = datetime.now().strftime('%Y-%m-%dT%H:%M')
        _history = json.dumps([{'assigned_to': issue_data['assigned_to'],
                                 'assigned_by': issue_data['created_by'],
                                 'timestamp': _tstamp}])
        new_issue = {
            'issue_id': issue_id,
            'subject_id': issue_data['subject_id'],
            'study_id': issue_data['study_id'],
            'site_id': issue_data['site_id'],
            'signal_type': issue_data['signal_type'],
            'severity': issue_data['severity'],
            'status': 'Open',
            'assigned_to': issue_data['assigned_to'],
            'created_date': datetime.now(),
            'created_by': issue_data['created_by'],
            'notes': notes,
            'resolved_date': pd.NaT,
            'last_updated': datetime.now(),
            # Governance
            'data_readiness_category': issue_data.get('data_readiness_category', ''),
            'risk_level': issue_data.get('risk_level', ''),
            'intervention_priority': _ip,
            'assigned_to_auto': issue_data['assigned_to'],
            'assignment_history': _history,
            'viewed_at': pd.NaT,
            'acknowledged_at': pd.NaT,
            'sla_hours': _sla,
            'sla_deadline': _sla_deadline,
            'escalation_triggered': False,
            'escalated_to': '',
        }
        
        new_issues.append(new_issue)
        created_ids.append(issue_id)
    
    # Append all new issues at once
    if new_issues:
        all_issues = pd.concat([existing_issues, pd.DataFrame(new_issues)], ignore_index=True)
        all_issues.to_parquet(ISSUES_FILE, index=False)

    return created_ids


# =============================================================================
# GOVERNANCE WORKFLOW FUNCTIONS
# =============================================================================

def acknowledge_issue(issue_id: str, username: str) -> bool:
    """
    Mark an issue as acknowledged.  Sets acknowledged_at timestamp.
    Until acknowledged, the issue counts as 'Unacknowledged' in governance stats.
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    if issue_id not in issues['issue_id'].values:
        return False
    idx = issues[issues['issue_id'] == issue_id].index[0]
    if pd.isna(issues.at[idx, 'acknowledged_at']):
        issues.at[idx, 'acknowledged_at'] = datetime.now()
        issues.at[idx, 'last_updated'] = datetime.now()
        ts = datetime.now().strftime('%Y-%m-%d %H:%M')
        note = f"\n[{ts}] System: Acknowledged by {username}"
        existing = issues.at[idx, 'notes']
        issues.at[idx, 'notes'] = (existing or '') + note
        issues.to_parquet(ISSUES_FILE, index=False)
    return True


def mark_viewed(issue_id: str) -> bool:
    """
    Record that an issue has been viewed (first time only).
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    if issue_id not in issues['issue_id'].values:
        return False
    idx = issues[issues['issue_id'] == issue_id].index[0]
    if pd.isna(issues.at[idx, 'viewed_at']):
        issues.at[idx, 'viewed_at'] = datetime.now()
        issues.at[idx, 'last_updated'] = datetime.now()
        issues.to_parquet(ISSUES_FILE, index=False)
    return True


def get_sla_status(issue_row) -> str:
    """
    Return SLA status string for a single issue row (Series or dict-like).
    Returns: 'No SLA' | 'Acknowledged' | 'On Track' | 'At Risk' | 'Breached'
    """
    sla_h = issue_row.get('sla_hours') if isinstance(issue_row, dict) else issue_row['sla_hours']
    ack = issue_row.get('acknowledged_at') if isinstance(issue_row, dict) else issue_row['acknowledged_at']
    deadline = issue_row.get('sla_deadline') if isinstance(issue_row, dict) else issue_row['sla_deadline']
    status = issue_row.get('status') if isinstance(issue_row, dict) else issue_row['status']

    if sla_h is None or pd.isna(sla_h):
        return 'No SLA'
    if status == 'Resolved':
        return 'Resolved'
    if pd.notna(ack):
        return 'Acknowledged'
    if pd.isna(deadline):
        return 'No SLA'
    now = datetime.now()
    deadline_dt = pd.to_datetime(deadline)
    if now > deadline_dt:
        return 'Breached'
    remaining_fraction = (deadline_dt - now).total_seconds() / (float(sla_h) * 3600)
    if remaining_fraction < 0.25:
        return 'At Risk'
    return 'On Track'


def auto_generate_from_governance(
    governance_df: pd.DataFrame,
    created_by: str = 'System'
) -> int:
    """
    Create issues for subjects with active governance priority that don't already
    have an open issue for their worst signal.

    Skips Routine Monitoring subjects entirely.
    Returns the count of new issues created.
    """
    _ensure_collaboration_dir()

    # Only act on non-Routine subjects
    active = governance_df[
        governance_df['intervention_priority'] != 'Routine Monitoring'
    ].copy()

    if len(active) == 0:
        return 0

    issues_to_create = []
    for _, row in active.iterrows():
        subj_key = str(row.get('subject_key', row.get('subject_id', '')))
        signal = str(row.get('worst_signal_type', 'signal_dqi_critical'))
        study = str(row.get('study_id', ''))
        if not subj_key or not study:
            continue
        # Skip if open issue already exists
        if check_issue_exists(subj_key, signal, study_id=study):
            continue
        ip = str(row.get('intervention_priority', ''))
        sla = SLA_HOURS.get(ip)
        note = (
            f"Auto-generated by Governance Workflow Engine. "
            f"Priority: {ip} | Data Readiness: {row.get('data_readiness_category','')} | "
            f"Risk: {row.get('risk_level','')}. "
            f"{row.get('explain_recommended_action', '')}"
        )
        issues_to_create.append({
            'subject_id': subj_key,
            'study_id': study,
            'site_id': str(row.get('site_id', '')),
            'signal_type': signal,
            'severity': str(row.get('worst_severity', 'High')),
            'assigned_to': str(row.get('assigned_role', row.get('explain_assigned_to', 'Study Lead'))),
            'created_by': created_by,
            'initial_note': note,
            'data_readiness_category': str(row.get('data_readiness_category', '')),
            'risk_level': str(row.get('risk_level', '')),
            'intervention_priority': ip,
            'sla_hours': sla,
        })

    if issues_to_create:
        bulk_create_issues(issues_to_create)

    return len(issues_to_create)


def auto_resolve_from_governance(
    governance_df: pd.DataFrame,
    username: str = 'System'
) -> int:
    """
    Auto-resolve open issues for subjects whose governance priority has dropped
    to Routine Monitoring.  Adds an audit note and sets resolved_date.
    Returns the count of issues resolved.
    """
    _ensure_collaboration_dir()
    issues = load_issues()
    if len(issues) == 0:
        return 0

    # Subjects now at Routine Monitoring
    routine_subjects = set(
        governance_df[
            governance_df['intervention_priority'] == 'Routine Monitoring'
        ]['subject_key'].astype(str).tolist()
    )

    open_mask = issues['status'].isin(['Open', 'InProgress'])
    subject_mask = issues['subject_id'].astype(str).isin(routine_subjects)
    to_resolve = issues[open_mask & subject_mask].copy()

    if len(to_resolve) == 0:
        return 0

    ts = datetime.now().strftime('%Y-%m-%d %H:%M')
    for idx in to_resolve.index:
        issues.at[idx, 'status'] = 'Resolved'
        issues.at[idx, 'resolved_date'] = datetime.now()
        issues.at[idx, 'last_updated'] = datetime.now()
        auto_note = (
            f"\n[{ts}] System: Auto-resolved by Governance Engine — "
            f"subject priority has dropped to Routine Monitoring."
        )
        existing = issues.at[idx, 'notes']
        issues.at[idx, 'notes'] = (existing or '') + auto_note

    issues.to_parquet(ISSUES_FILE, index=False)
    return len(to_resolve)


def get_governance_stats() -> dict:
    """
    Extended stats including SLA health and governance fields.
    Backward-compatible superset of get_issue_stats().
    """
    issues = load_issues()
    if len(issues) == 0:
        return {
            'total': 0, 'open': 0, 'in_progress': 0, 'resolved': 0,
            'critical': 0, 'high': 0,
            'unacknowledged': 0, 'sla_breached': 0, 'sla_at_risk': 0,
            'escalated': 0, 'avg_ack_hours': None,
            'iar': 0, 'proactive': 0, 'watchlist': 0, 'routine': 0,
        }

    open_issues = issues[issues['status'].isin(['Open', 'InProgress'])]

    unacknowledged = int(open_issues['acknowledged_at'].isna().sum()) if 'acknowledged_at' in open_issues.columns else 0
    escalated = int(open_issues['escalation_triggered'].sum()) if 'escalation_triggered' in open_issues.columns else 0

    # SLA health
    sla_statuses = open_issues.apply(get_sla_status, axis=1) if len(open_issues) > 0 else pd.Series([], dtype=str)
    sla_breached = int((sla_statuses == 'Breached').sum())
    sla_at_risk  = int((sla_statuses == 'At Risk').sum())

    # Avg acknowledgment time (hours) for acknowledged issues
    avg_ack_hours = None
    if 'acknowledged_at' in issues.columns and 'created_date' in issues.columns:
        acked = issues[issues['acknowledged_at'].notna()].copy()
        if len(acked) > 0:
            acked['ack_hours'] = (
                pd.to_datetime(acked['acknowledged_at']) - pd.to_datetime(acked['created_date'])
            ).dt.total_seconds() / 3600
            avg_ack_hours = round(float(acked['ack_hours'].mean()), 1)

    # Priority distribution
    ip_col = issues.get('intervention_priority', pd.Series([], dtype=str)) if isinstance(issues, pd.DataFrame) else pd.Series([], dtype=str)
    if 'intervention_priority' in issues.columns:
        ip_col = issues['intervention_priority']
    else:
        ip_col = pd.Series([''] * len(issues))

    return {
        'total': len(issues),
        'open': int((issues['status'] == 'Open').sum()),
        'in_progress': int((issues['status'] == 'InProgress').sum()),
        'resolved': int((issues['status'] == 'Resolved').sum()),
        'critical': int((issues['severity'] == 'Critical').sum()),
        'high': int((issues['severity'] == 'High').sum()),
        'unacknowledged': unacknowledged,
        'sla_breached': sla_breached,
        'sla_at_risk': sla_at_risk,
        'escalated': escalated,
        'avg_ack_hours': avg_ack_hours,
        'iar': int((ip_col == 'Immediate Action Required').sum()),
        'proactive': int((ip_col == 'Proactive Correction').sum()),
        'watchlist': int((ip_col == 'Watchlist').sum()),
        'routine': int((ip_col == 'Routine Monitoring').sum()),
    }
