"""
Auto-Issue Detector Module — Governance-Driven
================================================

Primary mode (source: governance_state):
  Reads governance_state.parquet produced by the Intervention Priority Engine.
  Creates ONE consolidated issue per subject whose intervention_priority is in
  the configured actionable tiers (default: Immediate Action Required, Proactive
  Correction).  Auto-resolves when a subject's priority drops below the threshold.

Legacy fallback (source: gold_signals):
  Falls back to the original signal-based detection if governance_state.parquet
  does not exist.  Scans boolean signal columns in gold_subject_metrics.parquet.
"""

import pandas as pd
import yaml
import logging
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path

# Import from collaboration module
from .issue_manager import (
    check_issue_exists,
    check_subject_issue_exists,
    get_open_issues_for_subject,
    bulk_create_issues,
    update_status,
    add_note,
    load_issues,
    SLA_HOURS,
)

# Configure logging
def setup_logging(log_file: str = "data/collaboration/auto_detection.log"):
    """Set up logging for auto-detection."""
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(__name__)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

        fh = logging.FileHandler(log_file, encoding='utf-8')
        fh.setFormatter(fmt)
        logger.addHandler(fh)

        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)

    return logger


# Load configuration
def load_config() -> Dict:
    """Load collaboration configuration."""
    config_path = Path("config/collaboration_config.yaml")
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


# =============================================================================
# LEGACY: Signal columns kept for fallback mode
# =============================================================================
SIGNAL_COLUMNS = [
    'signal_safety_alert',
    'signal_high_open_queries',
    'signal_overdue_signatures',
    'signal_visit_compliance_risk',
    'signal_page_completion_risk',
    'signal_lab_data_gap',
    'signal_coding_backlog',
    'signal_edrr_block',
    'signal_dqi_critical',
    'signal_dqi_needs_attention'
]


# =============================================================================
# NEW: Governance-driven detection
# =============================================================================

def scan_governance_state(
    governance_df: pd.DataFrame,
    config: Dict,
    logger: logging.Logger,
) -> List[Dict]:
    """
    Scan governance_state.parquet for subjects in actionable priority tiers.

    Creates ONE consolidated issue per subject.  Severity, role, SLA, and
    explainability are taken directly from the Intervention Priority Engine
    output — no static YAML mapping needed.

    Args:
        governance_df: DataFrame from governance_state.parquet
        config: Configuration dictionary
        logger: Logger instance

    Returns:
        List of issue data dictionaries to create
    """
    auto_config = config.get('auto_detection', {})

    if not auto_config.get('enabled', False) or not auto_config.get('auto_create_issues', False):
        logger.info("Auto-issue creation is disabled in configuration")
        return []

    # Governance-specific settings
    create_for = auto_config.get('create_for_priorities', [
        'Immediate Action Required', 'Proactive Correction'
    ])
    severity_map = auto_config.get('priority_to_severity', {
        'Immediate Action Required': 'Critical',
        'Proactive Correction': 'High',
        'Watchlist': 'Medium',
        'Routine Monitoring': 'Low',
    })
    max_issues = auto_config.get('max_issues_per_run', 1000)
    issue_mode = auto_config.get('issue_mode', 'consolidated')

    logger.info(f"Governance mode: creating issues for tiers = {create_for}")
    logger.info(f"Issue mode: {issue_mode}")

    # Pre-filter to only actionable subjects (big speedup)
    actionable = governance_df[
        governance_df['intervention_priority'].isin(create_for)
    ].copy()
    logger.info(f"Subjects in actionable tiers: {len(actionable):,} / {len(governance_df):,}")

    if actionable.empty:
        logger.info("No subjects in actionable priority tiers — nothing to create")
        return []

    # Load all existing issues ONCE for dedup
    existing_issues = load_issues()
    open_subject_ids = set()
    if len(existing_issues) > 0:
        open_mask = existing_issues['status'].isin(['Open', 'InProgress'])
        open_subject_ids = set(existing_issues.loc[open_mask, 'subject_id'].unique())
    logger.info(f"Existing open issues cover {len(open_subject_ids):,} subjects")

    issues_to_create: List[Dict] = []

    for row in actionable.itertuples(index=False):
        subject_id = getattr(row, 'subject_key', None)
        study_id = getattr(row, 'study_id', None)
        site_id = getattr(row, 'site_id', None)
        priority = getattr(row, 'intervention_priority', '')

        if not subject_id or not study_id:
            continue

        # Dedup: skip if this subject already has an open issue
        if issue_mode == 'consolidated':
            if subject_id in open_subject_ids:
                continue
        else:
            # Legacy per-signal mode — fall through to signal-level dedup
            worst_signal = getattr(row, 'worst_signal_type', 'unknown')
            if subject_id in open_subject_ids:
                # More granular check
                if check_issue_exists(subject_id, worst_signal, study_id):
                    continue

        severity = severity_map.get(priority, 'Medium')
        assigned_role = getattr(row, 'assigned_role', 'Study Lead')
        timeline = getattr(row, 'timeline', 'N/A')
        escalation_path = getattr(row, 'escalation_path', 'N/A')
        readiness = getattr(row, 'data_readiness_category', '')
        risk = getattr(row, 'risk_level', '')
        dqi = getattr(row, 'data_readiness_score', 0)
        signal_count = int(getattr(row, 'active_signal_count', 0))
        signal_list = getattr(row, 'signal_types_list', '')
        worst_signal = getattr(row, 'worst_signal_type', 'none')

        # Build rich initial note with governance context
        initial_note = (
            f"Governance-driven issue: {priority}. "
            f"Data Readiness: {readiness}, Risk: {risk}. "
            f"Active signals ({signal_count}): {signal_list}. "
            f"DQI: {dqi:.1f}."
        )

        issue_data = {
            'subject_id': subject_id,
            'study_id': study_id,
            'site_id': site_id if site_id else '',
            'signal_type': worst_signal,               # worst signal for backwards compat
            'severity': severity,
            'assigned_to': assigned_role,
            'created_by': 'System (Governance Auto-detected)',
            'initial_note': initial_note,
            # Governance enrichment
            'data_readiness_category': readiness,
            'risk_level': risk,
            'intervention_priority': priority,
            'sla_hours': SLA_HOURS.get(priority),
        }

        issues_to_create.append(issue_data)
        open_subject_ids.add(subject_id)  # prevent duplicates within this run

        if len(issues_to_create) >= max_issues:
            logger.warning(f"Reached maximum issues per run ({max_issues}). Stopping scan.")
            break

    logger.info(f"Found {len(issues_to_create)} subjects requiring new governance issues")
    return issues_to_create


def auto_resolve_by_priority(
    governance_df: pd.DataFrame,
    config: Dict,
    logger: logging.Logger,
) -> int:
    """
    Auto-resolve issues whose subject's intervention_priority has improved
    below the actionable threshold.

    Args:
        governance_df: DataFrame from governance_state.parquet
        config: Configuration dictionary
        logger: Logger instance

    Returns:
        Number of issues auto-resolved
    """
    auto_config = config.get('auto_detection', {})

    if not auto_config.get('enabled', False) or not auto_config.get('auto_resolve_issues', False):
        logger.info("Auto-resolution is disabled in configuration")
        return 0

    strategy = auto_config.get('auto_resolve_strategy', 'below_threshold')
    if strategy == 'disabled':
        logger.info("Auto-resolve strategy is 'disabled' — skipping")
        return 0

    create_for = set(auto_config.get('create_for_priorities', [
        'Immediate Action Required', 'Proactive Correction'
    ]))

    all_issues = load_issues()
    if len(all_issues) == 0:
        logger.info("No issues to check for resolution")
        return 0

    open_issues = all_issues[all_issues['status'].isin(['Open', 'InProgress'])].copy()
    if len(open_issues) == 0:
        logger.info("No open issues to check for resolution")
        return 0

    logger.info(f"Checking {len(open_issues)} open issues for priority improvement...")

    # Build lookup: subject_key → current intervention_priority
    priority_lookup: Dict[str, str] = {}
    for row in governance_df.itertuples(index=False):
        sk = getattr(row, 'subject_key', None)
        if sk:
            priority_lookup[sk] = getattr(row, 'intervention_priority', 'Routine Monitoring')

    # Batch: collect issue IDs to resolve, then write parquet ONCE
    resolve_ids: List[str] = []
    resolve_notes: Dict[str, str] = {}

    for idx, issue in open_issues.iterrows():
        subject_id = issue['subject_id']
        issue_id = issue['issue_id']
        old_priority = issue.get('intervention_priority', '')

        current_priority = priority_lookup.get(subject_id, 'Routine Monitoring')

        should_resolve = False
        if strategy == 'below_threshold':
            should_resolve = current_priority not in create_for
        elif strategy == 'routine_only':
            should_resolve = current_priority == 'Routine Monitoring'

        if should_resolve:
            resolve_ids.append(issue_id)
            resolve_notes[issue_id] = (
                f"Subject priority improved from '{old_priority}' to '{current_priority}'. "
                f"No longer in actionable tier. Auto-resolved."
            )

    # Apply all resolutions in a single parquet write
    if resolve_ids:
        logger.info(f"Batch-resolving {len(resolve_ids)} issues...")
        all_issues_full = load_issues()
        now = datetime.now()
        timestamp_str = now.strftime('%Y-%m-%d %H:%M')

        for issue_id in resolve_ids:
            mask = all_issues_full['issue_id'] == issue_id
            if not mask.any():
                continue
            idx = all_issues_full[mask].index[0]
            old_status = all_issues_full.at[idx, 'status']
            all_issues_full.at[idx, 'status'] = 'Resolved'
            all_issues_full.at[idx, 'resolved_date'] = now
            all_issues_full.at[idx, 'last_updated'] = now

            # Append notes
            status_note = f"\n[{timestamp_str}] System: Status changed from {old_status} to Resolved by System (Governance Auto-resolved)"
            resolve_note = f"\n[{timestamp_str}] System: {resolve_notes[issue_id]}"
            current_notes = all_issues_full.at[idx, 'notes']
            if pd.isna(current_notes) or current_notes == '':
                all_issues_full.at[idx, 'notes'] = (status_note + resolve_note).strip()
            else:
                all_issues_full.at[idx, 'notes'] = current_notes + status_note + resolve_note

        # Single parquet write for all resolutions
        from .issue_manager import ISSUES_FILE, _ensure_collaboration_dir
        _ensure_collaboration_dir()
        all_issues_full.to_parquet(ISSUES_FILE, index=False)
        logger.info(f"Batch-resolved {len(resolve_ids)} issues in one write")

    resolved_count = len(resolve_ids)
    logger.info(f"Auto-resolved {resolved_count} issues via governance priority improvement")
    return resolved_count


# =============================================================================
# LEGACY: Signal-based detection (fallback)
# =============================================================================

def scan_for_new_signals(subjects_df: pd.DataFrame, config: Dict, logger: logging.Logger) -> List[Dict]:
    """
    LEGACY: Scan Gold layer for subjects with active signals that don't have open issues.
    Used only when governance_state.parquet is unavailable.
    """
    auto_config = config.get('auto_detection', {})

    if not auto_config.get('enabled', False) or not auto_config.get('auto_create_issues', False):
        logger.info("Auto-issue creation is disabled in configuration")
        return []

    severity_map = auto_config.get('default_severity_by_signal', {})
    role_map = config.get('signal_to_role', {})
    exclude_signals = auto_config.get('exclude_signals', [])
    only_severities = auto_config.get('only_create_for_severities', None)
    max_issues = auto_config.get('max_issues_per_run', 1000)

    issues_to_create = []

    for idx, subject in subjects_df.iterrows():
        subject_id = subject.get('subject_id')
        study_id = subject.get('study_id')
        site_id = subject.get('site_id')

        if not subject_id or not study_id or not site_id:
            continue

        for signal_col in SIGNAL_COLUMNS:
            if signal_col not in subject.index or not subject.get(signal_col, False):
                continue
            if signal_col in exclude_signals:
                continue
            if check_issue_exists(subject_id, signal_col, study_id):
                continue

            severity = severity_map.get(signal_col, 'Medium')
            if only_severities and severity not in only_severities:
                continue

            assigned_to = role_map.get(signal_col, 'Study Lead')
            signal_name = config.get('signal_display_names', {}).get(signal_col, signal_col)

            issue_data = {
                'subject_id': subject_id,
                'study_id': study_id,
                'site_id': site_id,
                'signal_type': signal_col,
                'severity': severity,
                'assigned_to': assigned_to,
                'created_by': 'System (Auto-detected)',
                'initial_note': f"Auto-detected signal: {signal_name}. DQI Score: {subject.get('dqi_score', 'N/A')}"
            }
            issues_to_create.append(issue_data)

            if len(issues_to_create) >= max_issues:
                logger.warning(f"Reached maximum issues per run ({max_issues}). Stopping scan.")
                return issues_to_create

    logger.info(f"[LEGACY] Found {len(issues_to_create)} new signals requiring issues")
    return issues_to_create


def auto_resolve_cleared_signals(subjects_df: pd.DataFrame, config: Dict, logger: logging.Logger) -> int:
    """
    LEGACY: Auto-resolve issues where the corresponding signal has cleared.
    Used only when governance_state.parquet is unavailable.
    """
    auto_config = config.get('auto_detection', {})

    if not auto_config.get('enabled', False) or not auto_config.get('auto_resolve_issues', False):
        logger.info("Auto-resolution is disabled in configuration")
        return 0

    resolved_count = 0
    all_issues = load_issues()

    if len(all_issues) == 0:
        return 0

    open_issues = all_issues[all_issues['status'].isin(['Open', 'InProgress'])].copy()
    if len(open_issues) == 0:
        return 0

    logger.info(f"[LEGACY] Checking {len(open_issues)} open issues for signal clearance...")

    subject_signals: Dict[tuple, set] = {}
    for idx, subject in subjects_df.iterrows():
        subject_id = subject.get('subject_id')
        study_id = subject.get('study_id')
        if not subject_id or not study_id:
            continue
        active_signals = set()
        for signal_col in SIGNAL_COLUMNS:
            if signal_col in subject.index and subject.get(signal_col, False):
                active_signals.add(signal_col)
        subject_signals[(study_id, subject_id)] = active_signals

    for idx, issue in open_issues.iterrows():
        subject_id = issue['subject_id']
        study_id = issue['study_id']
        signal_type = issue['signal_type']
        issue_id = issue['issue_id']

        key = (study_id, subject_id)
        active_signals = subject_signals.get(key, set())

        if signal_type not in active_signals:
            success = update_status(issue_id, 'Resolved', 'System (Auto-resolved)')
            if success:
                add_note(issue_id, 'System',
                         f"Signal {signal_type} no longer active in latest data refresh. Issue auto-resolved.")
                resolved_count += 1
                logger.info(f"Auto-resolved issue {issue_id} for {subject_id} (signal {signal_type} cleared)")

    logger.info(f"[LEGACY] Auto-resolved {resolved_count} issues")
    return resolved_count


# =============================================================================
# ORCHESTRATOR
# =============================================================================

def run_auto_detection(dry_run: bool = False) -> Dict[str, int]:
    """
    Main orchestration function for auto-detection.

    Selects governance-driven or legacy signal-based mode based on config
    and file availability.

    Args:
        dry_run: If True, only report what would be done without making changes

    Returns:
        Dictionary with statistics: created, resolved, errors
    """
    config = load_config()
    log_file = config.get('auto_detection', {}).get('log_file', 'data/collaboration/auto_detection.log')
    logger = setup_logging(log_file)

    logger.info("=" * 80)
    logger.info(f"Starting auto-detection run (dry_run={dry_run})")
    logger.info("=" * 80)

    stats = {'created': 0, 'resolved': 0, 'errors': 0}

    auto_config = config.get('auto_detection', {})
    source = auto_config.get('source', 'gold_signals')

    # --- Determine mode ---
    governance_path = Path("data/collaboration/governance_state.parquet")
    gold_path = Path("data/gold/gold_subject_metrics.parquet")
    use_governance = (source == 'governance_state' and governance_path.exists())

    if source == 'governance_state' and not governance_path.exists():
        logger.warning(
            "Config source='governance_state' but governance_state.parquet not found. "
            "Falling back to legacy signal-based detection."
        )

    try:
        if use_governance:
            # ==============================================================
            # GOVERNANCE MODE
            # ==============================================================
            logger.info("MODE: Governance-driven (Intervention Priority)")
            logger.info(f"Loading {governance_path}...")
            governance_df = pd.read_parquet(governance_path)
            logger.info(f"Loaded {len(governance_df):,} subjects from governance_state")

            # Log distribution
            if 'intervention_priority' in governance_df.columns:
                dist = governance_df['intervention_priority'].value_counts()
                for tier, count in dist.items():
                    logger.info(f"  {tier}: {count:,}")

            # --- Scan for new issues ---
            logger.info("Scanning governance state for actionable subjects...")
            issues_to_create = scan_governance_state(governance_df, config, logger)

            if dry_run:
                logger.info(f"[DRY RUN] Would create {len(issues_to_create)} governance issues")
                for issue_data in issues_to_create[:10]:
                    logger.info(
                        f"  - {issue_data['subject_id']} | "
                        f"{issue_data['intervention_priority']} | "
                        f"{issue_data['severity']} | "
                        f"{issue_data['assigned_to']}"
                    )
                if len(issues_to_create) > 10:
                    logger.info(f"  ... and {len(issues_to_create) - 10} more")
            else:
                if issues_to_create:
                    logger.info(f"Creating {len(issues_to_create)} governance-driven issues...")
                    created_ids = bulk_create_issues(issues_to_create)
                    stats['created'] = len(created_ids)
                    logger.info(f"Successfully created {stats['created']} issues")
                else:
                    logger.info("No new issues to create")

            # --- Auto-resolve ---
            logger.info("Checking for priority improvements (auto-resolution)...")
            if dry_run:
                logger.info("[DRY RUN] Skipping auto-resolution in dry-run mode")
            else:
                resolved_count = auto_resolve_by_priority(governance_df, config, logger)
                stats['resolved'] = resolved_count

        else:
            # ==============================================================
            # LEGACY SIGNAL-BASED MODE
            # ==============================================================
            logger.info("MODE: Legacy signal-based detection")
            logger.info(f"Loading {gold_path}...")

            if not gold_path.exists():
                logger.error(f"Gold layer file not found: {gold_path}")
                stats['errors'] += 1
                return stats

            subjects_df = pd.read_parquet(gold_path)
            logger.info(f"Loaded {len(subjects_df)} subjects from Gold layer")

            # Extract subject_id from subject_key if needed
            if 'subject_key' in subjects_df.columns and 'subject_id' not in subjects_df.columns:
                logger.info("Extracting subject_id from subject_key...")
                subjects_df['subject_id'] = subjects_df['subject_key'].str.extract(
                    r'_?(Subject\s*\d+)', expand=False
                )
                mask = subjects_df['subject_id'].isna()
                if mask.any():
                    last_part = subjects_df.loc[mask, 'subject_key'].str.split('_').str[-1]
                    subjects_df.loc[mask, 'subject_id'] = last_part.apply(
                        lambda x: f"Subject {x}" if str(x).isdigit() else x
                    )

            # Log signal statistics
            signal_cols = [c for c in subjects_df.columns if c.startswith('signal_')]
            if signal_cols:
                logger.info(f"Found {len(signal_cols)} signal columns")
                if 'any_signal' in subjects_df.columns:
                    active_count = int(subjects_df['any_signal'].sum())
                    logger.info(f"Subjects with active signals: {active_count} ({active_count/len(subjects_df)*100:.1f}%)")
            else:
                logger.warning("No signal columns found in Gold layer!")

            # Scan for new signals
            logger.info("Scanning for new signals (legacy mode)...")
            issues_to_create = scan_for_new_signals(subjects_df, config, logger)

            if dry_run:
                logger.info(f"[DRY RUN] Would create {len(issues_to_create)} issues")
                for issue_data in issues_to_create[:10]:
                    logger.info(f"  - {issue_data['subject_id']} | {issue_data['signal_type']} | {issue_data['severity']}")
                if len(issues_to_create) > 10:
                    logger.info(f"  ... and {len(issues_to_create) - 10} more")
            else:
                if issues_to_create:
                    logger.info(f"Creating {len(issues_to_create)} new issues...")
                    created_ids = bulk_create_issues(issues_to_create)
                    stats['created'] = len(created_ids)
                    logger.info(f"Successfully created {stats['created']} issues")
                else:
                    logger.info("No new issues to create")

            # Auto-resolve cleared signals
            logger.info("Checking for cleared signals (legacy)...")
            if dry_run:
                logger.info("[DRY RUN] Skipping auto-resolution in dry-run mode")
            else:
                resolved_count = auto_resolve_cleared_signals(subjects_df, config, logger)
                stats['resolved'] = resolved_count

    except Exception as e:
        logger.error(f"Error during auto-detection: {str(e)}", exc_info=True)
        stats['errors'] += 1

    logger.info("=" * 80)
    logger.info(f"Auto-detection complete: {stats['created']} created, {stats['resolved']} resolved, {stats['errors']} errors")
    logger.info("=" * 80)

    return stats


if __name__ == "__main__":
    import sys

    dry_run = '--dry-run' in sys.argv or '-d' in sys.argv

    print("\n🤖 NEST 2.0 Auto-Issue Detection\n")
    if dry_run:
        print("Running in DRY RUN mode (no changes will be made)\n")

    stats = run_auto_detection(dry_run=dry_run)

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Issues Created:    {stats['created']}")
    print(f"Issues Resolved:   {stats['resolved']}")
    print(f"Errors:            {stats['errors']}")
    print("=" * 60)

    if stats['errors'] > 0:
        sys.exit(1)
