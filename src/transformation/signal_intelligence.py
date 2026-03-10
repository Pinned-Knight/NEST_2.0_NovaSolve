"""
Signal Intelligence Pipeline Module
====================================
Transforms threshold-based signals into actionable, prioritized recommendations.

Pipeline Stages:
1. Signal Stability Classification (Emerging/Persistent/Chronic)
2. Risk Context Layer (Proportional issue rate + severity)
3. Decision Classification (Act Now/Prepare/Monitor)
4. Action Plan Mapping (Role + Action + Timeline)
5. Impact Simulation (Projected DQI improvement)

Author: NEST 2.0 Team
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, List, Tuple, Optional
import logging
import json

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURATION
# =============================================================================

# Stability classification thresholds (in days)
STABILITY_THRESHOLDS = {
    'emerging': 7,      # < 7 days = Emerging
    'persistent': 30,   # 7-30 days = Persistent
    # > 30 days = Chronic
}

# Risk context thresholds (issue rate percentage)
RISK_RATE_THRESHOLDS = {
    'low': 10,          # < 10% = Low
    'medium': 25,       # 10-25% = Medium
    # > 25% = High
}

# Signal types that get critical override in Phase I trials
CRITICAL_OVERRIDE_SIGNALS = [
    'signal_safety_alert',
    'signal_dqi_critical'
]

# DQI component weights (from silver_to_gold.py)
DQI_WEIGHTS = {
    'missing_visits': 0.10,
    'missing_pages': 0.10,
    'sae_issues': 0.15,
    'lab_issues': 0.10,
    'edrr_issues': 0.05,
    'uncoded_terms': 0.10,
    'open_queries': 0.20,
    'signature_issues': 0.20
}

# Signal to DQI component mapping
SIGNAL_TO_DQI_COMPONENT = {
    'signal_safety_alert': 'sae_issues',
    'signal_high_open_queries': 'open_queries',
    'signal_overdue_signatures': 'signature_issues',
    'signal_never_signed_crfs': 'signature_issues',
    'signal_pending_sdv': 'signature_issues',
    'signal_visit_compliance_risk': 'missing_visits',
    'signal_page_completion_risk': 'missing_pages',
    'signal_lab_data_gap': 'lab_issues',
    'signal_coding_backlog': 'uncoded_terms',
    'signal_edrr_block': 'edrr_issues',
    'signal_dqi_critical': None,  # Composite - no direct component
    'signal_dqi_needs_attention': None
}

# DQI component thresholds — must stay in sync with silver_to_gold.py
# These are the denominators used when calculating the original penalty.
# penalty = min(actual_count / threshold, 1.0) × weight × 100
DQI_THRESHOLDS = {
    'missing_visits': 2,
    'missing_pages': 6,
    'sae_issues': 10,
    'lab_issues': 70,
    'edrr_issues': 1,
    'uncoded_terms': 5,
    'open_queries': 6,
    'signature_issues': 25,
}

# Signal → (DQI component key, actual count column in gold_subject_metrics)
# The count column is what was used to compute the penalty in the first place.
# For composite/DQI signals, both are None — those use a conservative flat estimate.
SIGNAL_TO_COUNT_COLUMN = {
    'signal_safety_alert':          ('sae_issues',       'sae_issues_count'),
    'signal_high_open_queries':     ('open_queries',     'open_queries'),
    'signal_overdue_signatures':    ('signature_issues', 'signature_issues'),
    'signal_never_signed_crfs':     ('signature_issues', 'signature_issues'),
    'signal_pending_sdv':           ('signature_issues', 'signature_issues'),
    'signal_visit_compliance_risk': ('missing_visits',   'missing_visits_count'),
    'signal_page_completion_risk':  ('missing_pages',    'missing_pages_count'),
    'signal_lab_data_gap':          ('lab_issues',       'lab_issues_count'),
    'signal_coding_backlog':        ('uncoded_terms',    'uncoded_terms_count'),
    'signal_edrr_block':            ('edrr_issues',      'edrr_issues_count'),
    'signal_dqi_critical':          (None,               None),
    'signal_dqi_needs_attention':   (None,               None),
}

# Action plan templates per signal type
ACTION_PLANS = {
    'signal_safety_alert': {
        'role': 'Safety Team',
        'action': 'Review SAE discrepancies and reconcile with safety database within 24 hours. Escalate unresolved discrepancies to Medical Monitor.',
        'timeline': '24 hours',
        'escalation_path': 'Safety Team → Medical Monitor → Sponsor Safety'
    },
    'signal_high_open_queries': {
        'role': 'Data Management',
        'action': 'Prioritize resolution of oldest queries. Contact site for clarification on queries >14 days old. Batch similar queries for efficient resolution.',
        'timeline': '48-72 hours',
        'escalation_path': 'DM → CRA → Site Coordinator'
    },
    'signal_overdue_signatures': {
        'role': 'CRA',
        'action': 'Contact PI/Sub-I for signature completion. Verify delegation log is current. Schedule monitoring visit if patterns persist.',
        'timeline': '5 business days',
        'escalation_path': 'CRA → Site Monitor Lead → Study Lead'
    },
    'signal_never_signed_crfs': {
        'role': 'CRA',
        'action': 'Identify root cause (training gap, system access, workload). Provide targeted support. Consider delegation log updates.',
        'timeline': '7 business days',
        'escalation_path': 'CRA → Clinical Lead → Study Lead'
    },
    'signal_pending_sdv': {
        'role': 'CRA',
        'action': 'Prioritize SDV completion during next monitoring visit. Focus on critical safety and efficacy data first.',
        'timeline': 'Next monitoring visit',
        'escalation_path': 'CRA → Site Monitor Lead'
    },
    'signal_visit_compliance_risk': {
        'role': 'CRA',
        'action': 'Review visit schedule adherence. Contact site coordinator to reschedule missed visits. Document protocol deviations if applicable.',
        'timeline': '3 business days',
        'escalation_path': 'CRA → Site Coordinator → Protocol Team'
    },
    'signal_page_completion_risk': {
        'role': 'Data Management',
        'action': 'Identify incomplete eCRF pages. Send targeted data entry reminders to site. Verify against source documents during monitoring.',
        'timeline': '5 business days',
        'escalation_path': 'DM → CRA → Site Coordinator'
    },
    'signal_lab_data_gap': {
        'role': 'CRA',
        'action': 'Review lab transfer process. Check central lab connectivity. Manually reconcile missing lab values with source.',
        'timeline': '5 business days',
        'escalation_path': 'CRA → Central Lab Liaison → DM'
    },
    'signal_coding_backlog': {
        'role': 'Medical Coder',
        'action': 'Prioritize uncoded MedDRA/WHODrug terms. Escalate ambiguous terms to medical review. Update coding dictionary if needed.',
        'timeline': '7 business days',
        'escalation_path': 'Medical Coder → Coding Lead → Medical Monitor'
    },
    'signal_edrr_block': {
        'role': 'Data Management',
        'action': 'Investigate EDC-EDRR reconciliation discrepancy. Verify transfer specifications. Coordinate with vendor if systemic.',
        'timeline': '48 hours',
        'escalation_path': 'DM → EDC Admin → Vendor'
    },
    'signal_dqi_critical': {
        'role': 'Study Lead',
        'action': 'Conduct root cause analysis for critical DQI. Schedule site remediation call. Consider increased monitoring frequency.',
        'timeline': '24-48 hours',
        'escalation_path': 'Study Lead → Clinical Operations Director → Sponsor'
    },
    'signal_dqi_needs_attention': {
        'role': 'Study Lead',
        'action': 'Review contributing factors to DQI decline. Prioritize top 3 issue categories for site improvement plan.',
        'timeline': '1 week',
        'escalation_path': 'Study Lead → CRA → Site'
    }
}


# =============================================================================
# SIGNAL HISTORY MANAGEMENT
# =============================================================================

def load_signal_history(history_path: Path) -> pd.DataFrame:
    """Load signal history from parquet file or create empty DataFrame."""
    if history_path.exists():
        return pd.read_parquet(history_path)
    return pd.DataFrame(columns=[
        'subject_key', 'signal_type', 'first_detected', 'last_detected', 
        'days_active', 'detection_count'
    ])


def update_signal_history(
    current_signals: pd.DataFrame, 
    history_path: Path,
    signal_columns: List[str]
) -> pd.DataFrame:
    """
    Update signal history with current signal state.
    
    Args:
        current_signals: DataFrame with subject_key and signal boolean columns
        history_path: Path to signal_history.parquet
        signal_columns: List of signal column names to track
        
    Returns:
        Updated history DataFrame
    """
    history = load_signal_history(history_path)
    now = datetime.now()
    
    # Melt current signals to long format
    signal_records = []
    for _, row in current_signals.iterrows():
        for signal_col in signal_columns:
            if signal_col in row and row[signal_col]:
                signal_records.append({
                    'subject_key': row['subject_key'],
                    'signal_type': signal_col,
                    'detected_now': True
                })
    
    if not signal_records:
        logger.info("No active signals to track")
        return history
    
    current_df = pd.DataFrame(signal_records)
    
    if history.empty:
        # First run - all signals are new
        history = current_df.copy()
        history['first_detected'] = now
        history['last_detected'] = now
        history['days_active'] = 0
        history['detection_count'] = 1
        history = history.drop(columns=['detected_now'])
    else:
        # Merge with existing history
        merged = history.merge(
            current_df, 
            on=['subject_key', 'signal_type'], 
            how='outer',
            indicator=True
        )
        
        # Update existing signals (still active)
        mask_both = merged['_merge'] == 'both'
        merged.loc[mask_both, 'last_detected'] = now
        merged.loc[mask_both, 'days_active'] = (
            now - pd.to_datetime(merged.loc[mask_both, 'first_detected'])
        ).dt.days
        merged.loc[mask_both, 'detection_count'] = merged.loc[mask_both, 'detection_count'] + 1
        
        # New signals
        mask_new = merged['_merge'] == 'right_only'
        merged.loc[mask_new, 'first_detected'] = now
        merged.loc[mask_new, 'last_detected'] = now
        merged.loc[mask_new, 'days_active'] = 0
        merged.loc[mask_new, 'detection_count'] = 1
        
        # Keep resolved signals in history but they won't be in output
        # (signals in history but not in current - left_only)
        
        history = merged.drop(columns=['_merge', 'detected_now'], errors='ignore')
    
    # Save updated history
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history.to_parquet(history_path, index=False)
    logger.info(f"Updated signal history: {len(history)} total records")
    
    return history


# =============================================================================
# STAGE 1: SIGNAL STABILITY CLASSIFICATION (OPTIMIZED)
# =============================================================================

def classify_signal_stability(
    signals_df: pd.DataFrame,
    signal_history: pd.DataFrame,
    aging_data: Optional[Dict[str, pd.DataFrame]] = None
) -> pd.DataFrame:
    """
    Classify signal stability as Emerging, Persistent, or Chronic.
    
    Uses hybrid approach:
    - Native aging fields where available (days_outstanding, days_missing, created_date)
    - Signal history tracking for signals without native timestamps
    
    OPTIMIZED: Uses vectorized operations instead of row-by-row iteration.
    
    Args:
        signals_df: DataFrame with subject_key and active signals
        signal_history: DataFrame with historical signal tracking
        aging_data: Dict of fact tables with aging information
        
    Returns:
        DataFrame with stability classification per signal
    """
    # Get signal columns
    signal_cols = [col for col in signals_df.columns if col.startswith('signal_') and col != 'any_signal']
    
    # Melt signals DataFrame to long format (much faster than row iteration)
    id_vars = ['subject_key']
    melted = signals_df[id_vars + signal_cols].melt(
        id_vars=id_vars,
        value_vars=signal_cols,
        var_name='signal_type',
        value_name='is_active'
    )
    
    # Filter to only active signals
    active = melted[melted['is_active'] == True].drop(columns=['is_active']).copy()
    
    if active.empty:
        return pd.DataFrame(columns=[
            'subject_key', 'signal_type', 'days_active', 'stability', 'aging_source'
        ])
    
    logger.info(f"Processing {len(active)} active signal instances")
    
    # Initialize days_active and aging_source
    active['days_active'] = 0
    active['aging_source'] = 'default'
    
    # Merge with signal history to get historical days_active
    if not signal_history.empty:
        history_subset = signal_history[['subject_key', 'signal_type', 'days_active']].copy()
        history_subset = history_subset.rename(columns={'days_active': 'history_days'})
        
        active = active.merge(history_subset, on=['subject_key', 'signal_type'], how='left')
        
        # Use history days where available
        mask = active['history_days'].notna()
        active.loc[mask, 'days_active'] = active.loc[mask, 'history_days'].astype(int)
        active.loc[mask, 'aging_source'] = 'history'
        active = active.drop(columns=['history_days'])
    
    # Override with native aging data where available (vectorized)
    if aging_data:
        # Visit compliance risk - use days_outstanding
        if 'fact_visits' in aging_data:
            visits_df = aging_data['fact_visits']
            if 'days_outstanding' in visits_df.columns:
                visit_aging = visits_df.groupby('subject_key')['days_outstanding'].max().reset_index()
                visit_aging.columns = ['subject_key', 'visit_days']
                
                active = active.merge(visit_aging, on='subject_key', how='left')
                mask = (active['signal_type'] == 'signal_visit_compliance_risk') & (active['visit_days'].notna())
                active.loc[mask, 'days_active'] = active.loc[mask, ['days_active', 'visit_days']].max(axis=1).astype(int)
                active.loc[mask, 'aging_source'] = 'days_outstanding'
                active = active.drop(columns=['visit_days'])
        
        # Page completion risk - use days_missing
        if 'fact_missing_pages' in aging_data:
            pages_df = aging_data['fact_missing_pages']
            days_col = None
            for col in ['days_missing', 'No. #Days Page Missing']:
                if col in pages_df.columns:
                    days_col = col
                    break
            
            if days_col:
                pages_df[days_col] = pd.to_numeric(pages_df[days_col], errors='coerce')
                page_aging = pages_df.groupby('subject_key')[days_col].max().reset_index()
                page_aging.columns = ['subject_key', 'page_days']
                
                active = active.merge(page_aging, on='subject_key', how='left')
                mask = (active['signal_type'] == 'signal_page_completion_risk') & (active['page_days'].notna())
                active.loc[mask, 'days_active'] = active.loc[mask, ['days_active', 'page_days']].max(axis=1).astype(int)
                active.loc[mask, 'aging_source'] = 'days_missing'
                active = active.drop(columns=['page_days'])
        
        # Safety alert - use SAE created_date
        if 'fact_sae' in aging_data:
            sae_df = aging_data['fact_sae']
            if 'created_date' in sae_df.columns:
                sae_df['created_date'] = pd.to_datetime(sae_df['created_date'], errors='coerce')
                now = datetime.now()
                sae_df['sae_days'] = (now - sae_df['created_date']).dt.days
                sae_aging = sae_df.groupby('subject_key')['sae_days'].max().reset_index()
                
                active = active.merge(sae_aging, on='subject_key', how='left')
                mask = (active['signal_type'] == 'signal_safety_alert') & (active['sae_days'].notna())
                active.loc[mask, 'days_active'] = active.loc[mask, ['days_active', 'sae_days']].max(axis=1).astype(int)
                active.loc[mask, 'aging_source'] = 'created_date'
                active = active.drop(columns=['sae_days'])
    
    # Classify stability based on days_active (vectorized)
    active['stability'] = pd.cut(
        active['days_active'],
        bins=[-1, STABILITY_THRESHOLDS['emerging'], STABILITY_THRESHOLDS['persistent'], float('inf')],
        labels=['Emerging', 'Persistent', 'Chronic']
    ).astype(str)
    
    logger.info(f"Classified stability for {len(active)} signal instances")
    logger.info(f"Stability distribution: {active['stability'].value_counts().to_dict()}")
    
    return active


# =============================================================================
# STAGE 2: RISK CONTEXT LAYER
# =============================================================================

def compute_risk_context(
    stability_df: pd.DataFrame,
    subject_metrics: pd.DataFrame,
    study_metadata: Optional[pd.DataFrame] = None
) -> pd.DataFrame:
    """
    Compute risk context with proportional issue rate and severity classification.
    
    Args:
        stability_df: DataFrame with signal stability classification
        subject_metrics: Gold layer subject metrics
        study_metadata: Optional dim_study with trial_phase info
        
    Returns:
        DataFrame with risk context added
    """
    result = stability_df.copy()
    
    if result.empty:
        result['severity'] = None
        result['issue_rate_pct'] = None
        result['risk_context'] = None
        return result
    
    # Add study_id and site_id from subject_metrics
    subj_info = subject_metrics[['subject_key', 'study_id', 'site_id']].drop_duplicates()
    result = result.merge(subj_info, on='subject_key', how='left')
    
    # Calculate issue rate per site per signal type
    site_signal_counts = result.groupby(['study_id', 'site_id', 'signal_type']).size().reset_index(name='signal_count')
    site_totals = subject_metrics.groupby(['study_id', 'site_id']).size().reset_index(name='total_subjects')
    
    site_rates = site_signal_counts.merge(site_totals, on=['study_id', 'site_id'], how='left')
    site_rates['issue_rate_pct'] = (site_rates['signal_count'] / site_rates['total_subjects'] * 100).round(1)
    
    # Merge back to result
    result = result.merge(
        site_rates[['study_id', 'site_id', 'signal_type', 'issue_rate_pct', 'signal_count', 'total_subjects']],
        on=['study_id', 'site_id', 'signal_type'],
        how='left'
    )
    
    # Classify severity based on issue rate
    def classify_severity(rate):
        if pd.isna(rate):
            return 'Medium'
        if rate < RISK_RATE_THRESHOLDS['low']:
            return 'Low'
        elif rate <= RISK_RATE_THRESHOLDS['medium']:
            return 'Medium'
        else:
            return 'High'
    
    result['severity'] = result['issue_rate_pct'].apply(classify_severity)
    
    # Apply critical override for Phase I SAE signals
    if study_metadata is not None and 'trial_phase' in study_metadata.columns:
        phase_map = study_metadata.set_index('study_id')['trial_phase'].to_dict()
        
        def apply_override(row):
            study_phase = phase_map.get(row['study_id'], '')
            if row['signal_type'] in CRITICAL_OVERRIDE_SIGNALS:
                if 'phase i' in str(study_phase).lower() or 'phase 1' in str(study_phase).lower():
                    return 'Critical'
            return row['severity']
        
        result['severity'] = result.apply(apply_override, axis=1)
    
    # Also mark signal_safety_alert as Critical regardless of rate
    result.loc[result['signal_type'] == 'signal_safety_alert', 'severity'] = result.loc[
        result['signal_type'] == 'signal_safety_alert', 'severity'
    ].apply(lambda x: 'Critical' if x in ['High', 'Medium'] else x)
    
    # Build risk context narrative
    def build_context(row):
        return f"{row['severity']} severity ({row['issue_rate_pct']:.1f}% site rate, {int(row.get('signal_count', 0))}/{int(row.get('total_subjects', 0))} subjects)"
    
    result['risk_context'] = result.apply(build_context, axis=1)
    
    logger.info(f"Computed risk context. Severity distribution: {result['severity'].value_counts().to_dict()}")
    
    return result


# =============================================================================
# STAGE 3: DECISION CLASSIFICATION
# =============================================================================

def classify_decision(risk_df: pd.DataFrame) -> pd.DataFrame:
    """
    Classify decision recommendation based on stability and severity.
    
    Decision Matrix:
    - Critical → Act Now
    - Chronic + (Medium or High) → Act Now
    - Persistent → Prepare
    - Emerging → Monitor
    
    Args:
        risk_df: DataFrame with stability and severity columns
        
    Returns:
        DataFrame with decision classification
    """
    result = risk_df.copy()
    
    if result.empty:
        result['decision'] = None
        result['decision_priority'] = None
        return result
    
    def get_decision(row):
        stability = row.get('stability', 'Emerging')
        severity = row.get('severity', 'Medium')
        
        # Critical severity always Act Now
        if severity == 'Critical':
            return 'Act Now'
        
        # Chronic + Medium/High → Act Now
        if stability == 'Chronic' and severity in ['Medium', 'High']:
            return 'Act Now'
        
        # Persistent → Prepare
        if stability == 'Persistent':
            return 'Prepare'
        
        # Emerging → Monitor
        return 'Monitor'
    
    result['decision'] = result.apply(get_decision, axis=1)
    
    # Add priority score for sorting (lower = higher priority)
    priority_map = {'Act Now': 1, 'Prepare': 2, 'Monitor': 3}
    result['decision_priority'] = result['decision'].map(priority_map)
    
    logger.info(f"Decision distribution: {result['decision'].value_counts().to_dict()}")
    
    return result


# =============================================================================
# STAGE 4: ACTION PLAN MAPPING
# =============================================================================

def generate_action_plans(decision_df: pd.DataFrame) -> pd.DataFrame:
    """
    Map signals to role-based action plans with timelines.
    
    Args:
        decision_df: DataFrame with decision classification
        
    Returns:
        DataFrame with action plan details
    """
    result = decision_df.copy()
    
    if result.empty:
        result['assigned_role'] = None
        result['recommended_action'] = None
        result['timeline'] = None
        result['escalation_path'] = None
        return result
    
    def get_action_plan(signal_type):
        return ACTION_PLANS.get(signal_type, {
            'role': 'Study Lead',
            'action': 'Review signal and determine appropriate action based on context.',
            'timeline': '1 week',
            'escalation_path': 'Study Lead → Sponsor'
        })
    
    result['assigned_role'] = result['signal_type'].apply(lambda x: get_action_plan(x)['role'])
    result['recommended_action'] = result['signal_type'].apply(lambda x: get_action_plan(x)['action'])
    result['timeline'] = result['signal_type'].apply(lambda x: get_action_plan(x)['timeline'])
    result['escalation_path'] = result['signal_type'].apply(lambda x: get_action_plan(x)['escalation_path'])
    
    # Adjust timeline based on decision urgency
    def adjust_timeline(row):
        if row['decision'] == 'Act Now':
            timeline = row['timeline']
            # Compress timelines for urgent items
            if 'week' in timeline.lower():
                return '48-72 hours'
            elif 'business days' in timeline.lower() and '7' in timeline:
                return '3 business days'
        return row['timeline']
    
    result['adjusted_timeline'] = result.apply(adjust_timeline, axis=1)
    
    logger.info(f"Generated action plans. Role distribution: {result['assigned_role'].value_counts().to_dict()}")
    
    return result


# =============================================================================
# STAGE 5: IMPACT SIMULATION
# =============================================================================

def simulate_dqi_impact(
    action_df: pd.DataFrame,
    subject_metrics: pd.DataFrame,
    resolved_fraction: float = 0.5
) -> pd.DataFrame:
    """
    Calculate projected DQI improvement if signals are resolved.

    CORRECTED FORMULA:
        actual_penalty  = min(actual_count / threshold, 1.0) × weight × 100
        improvement     = actual_penalty × resolved_fraction
        projected_dqi   = min(100, current_dqi + improvement)

    This is the inverse of how the DQI penalty was originally calculated in
    silver_to_gold.py. We only recover the penalty that was actually applied
    to the subject — never more. This prevents projected_dqi from hitting 100
    for subjects who only had a partial penalty.

    Args:
        action_df: DataFrame with action plans
        subject_metrics: Gold layer with current DQI scores and raw count columns
        resolved_fraction: Fraction of issues resolved (0.25, 0.5, 0.75, 1.0)

    Returns:
        DataFrame with projected DQI and improvement metrics
    """
    result = action_df.copy()

    if result.empty:
        result['current_dqi'] = None
        result['projected_dqi'] = None
        result['dqi_improvement'] = None
        result['max_recoverable_dqi'] = None
        result['resolved_fraction'] = resolved_fraction
        result['readiness_delta'] = None
        return result

    # Pull current DQI and all raw count columns from gold layer
    needed_cols = ['subject_key', 'dqi_score'] + [
        v[1] for v in SIGNAL_TO_COUNT_COLUMN.values()
        if v[1] is not None
    ]
    needed_cols = list(dict.fromkeys(needed_cols))  # deduplicate, preserve order
    available_cols = [c for c in needed_cols if c in subject_metrics.columns]

    result = result.merge(
        subject_metrics[available_cols],
        on='subject_key',
        how='left',
        suffixes=('', '_gold')
    )
    result['current_dqi'] = result['dqi_score']

    def compute_improvement(row):
        current = row.get('dqi_score', 0)
        if pd.isna(current):
            return pd.Series({
                'projected_dqi': None,
                'dqi_improvement': None,
                'max_recoverable_dqi': None,
            })

        signal_type = row.get('signal_type', '')
        mapping = SIGNAL_TO_COUNT_COLUMN.get(signal_type)

        # --- Composite signals (dqi_critical, dqi_needs_attention) ---
        # No single count column drives them; use a conservative flat estimate
        # equal to 25% of the smallest component weight (edrr = 5 pts)
        if mapping is None or mapping[0] is None:
            max_recoverable = round(DQI_WEIGHTS.get('edrr_issues', 0.05) * 100, 2)  # 5 pts max
            improvement = round(max_recoverable * resolved_fraction, 2)
            return pd.Series({
                'projected_dqi': round(min(100.0, current + improvement), 2),
                'dqi_improvement': improvement,
                'max_recoverable_dqi': max_recoverable,
            })

        component_key, count_col = mapping
        weight    = DQI_WEIGHTS.get(component_key, 0.05)
        threshold = DQI_THRESHOLDS.get(component_key, 1)

        actual_count = row.get(count_col, 0)
        if pd.isna(actual_count):
            actual_count = 0

        # Replicate exactly how silver_to_gold.py calculated the penalty
        # penalty_fraction is capped at 1.0 (same as the original formula)
        penalty_fraction = min(float(actual_count) / float(threshold), 1.0)
        max_recoverable  = round(penalty_fraction * weight * 100, 2)
        improvement      = round(max_recoverable * resolved_fraction, 2)
        projected        = round(min(100.0, current + improvement), 2)

        return pd.Series({
            'projected_dqi':        projected,
            'dqi_improvement':      improvement,
            'max_recoverable_dqi':  max_recoverable,
        })

    impact = result.apply(compute_improvement, axis=1)
    result = pd.concat(
        [result.drop(columns=['projected_dqi', 'dqi_improvement',
                               'max_recoverable_dqi', 'resolved_fraction',
                               'readiness_delta'], errors='ignore'),
         impact],
        axis=1
    )

    result['resolved_fraction'] = resolved_fraction
    result['readiness_delta']   = (result['dqi_improvement'] / 10).round(2)

    avg_improvement = result['dqi_improvement'].mean()
    logger.info(
        f"Impact simulation (CORRECTED): avg DQI improvement = {avg_improvement:.2f} "
        f"at {resolved_fraction * 100:.0f}% resolution "
        f"(uses actual penalty, not theoretical max)"
    )

    return result


# =============================================================================
# PIPELINE ORCHESTRATION
# =============================================================================

def run_signal_intelligence_pipeline(
    subject_metrics: pd.DataFrame,
    signal_history_path: Path,
    aging_data: Optional[Dict[str, pd.DataFrame]] = None,
    study_metadata: Optional[pd.DataFrame] = None,
    resolved_fraction: float = 0.5
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Run the complete Signal Intelligence Pipeline.
    
    Args:
        subject_metrics: Gold layer subject metrics with signals
        signal_history_path: Path to signal_history.parquet
        aging_data: Dict of fact tables with aging fields
        study_metadata: dim_study with trial_phase info
        resolved_fraction: Fraction for DQI impact simulation
        
    Returns:
        Tuple of (enriched_signals DataFrame, updated signal_history DataFrame)
    """
    logger.info("=" * 60)
    logger.info("Starting Signal Intelligence Pipeline")
    logger.info("=" * 60)
    
    # Get signal columns
    signal_cols = [col for col in subject_metrics.columns 
                   if col.startswith('signal_') and col != 'any_signal']
    
    # Filter to subjects with any signal
    active_signals = subject_metrics[subject_metrics['any_signal'] == True].copy()
    logger.info(f"Processing {len(active_signals)} subjects with active signals")
    
    if active_signals.empty:
        logger.info("No active signals found. Pipeline complete.")
        empty_df = pd.DataFrame()
        return empty_df, pd.DataFrame()
    
    # Stage 0: Update signal history
    logger.info("\n--- Stage 0: Updating Signal History ---")
    signal_history = update_signal_history(active_signals, signal_history_path, signal_cols)
    
    # Stage 1: Signal Stability Classification
    logger.info("\n--- Stage 1: Signal Stability Classification ---")
    stability_df = classify_signal_stability(active_signals, signal_history, aging_data)
    
    # Stage 2: Risk Context Layer
    logger.info("\n--- Stage 2: Risk Context Layer ---")
    risk_df = compute_risk_context(stability_df, subject_metrics, study_metadata)
    
    # Stage 3: Decision Classification
    logger.info("\n--- Stage 3: Decision Classification ---")
    decision_df = classify_decision(risk_df)
    
    # Stage 4: Action Plan Mapping
    logger.info("\n--- Stage 4: Action Plan Mapping ---")
    action_df = generate_action_plans(decision_df)
    
    # Stage 5: Impact Simulation
    logger.info("\n--- Stage 5: Impact Simulation ---")
    final_df = simulate_dqi_impact(action_df, subject_metrics, resolved_fraction)
    
    # Add metadata
    final_df['pipeline_run_timestamp'] = datetime.now()
    final_df['pipeline_version'] = '1.0.0'
    
    logger.info("\n" + "=" * 60)
    logger.info("Signal Intelligence Pipeline Complete")
    logger.info(f"Total enriched signals: {len(final_df)}")
    logger.info("=" * 60)
    
    return final_df, signal_history


def get_signal_display_name(signal_type: str) -> str:
    """Convert signal column name to human-readable display name."""
    display_names = {
        'signal_safety_alert': 'Safety Alert (SAE)',
        'signal_high_open_queries': 'High Open Queries',
        'signal_overdue_signatures': 'Overdue Signatures',
        'signal_never_signed_crfs': 'Never Signed CRFs',
        'signal_pending_sdv': 'Pending SDV',
        'signal_visit_compliance_risk': 'Visit Compliance Risk',
        'signal_page_completion_risk': 'Page Completion Risk',
        'signal_lab_data_gap': 'Lab Data Gap',
        'signal_coding_backlog': 'Coding Backlog',
        'signal_edrr_block': 'EDRR Block',
        'signal_dqi_critical': 'Critical DQI Score',
        'signal_dqi_needs_attention': 'DQI Needs Attention'
    }
    return display_names.get(signal_type, signal_type.replace('signal_', '').replace('_', ' ').title())


def get_stability_color(stability: str) -> str:
    """Get color code for stability badge."""
    colors = {
        'Emerging': '#17a2b8',  # Info blue
        'Persistent': '#ffc107',  # Warning yellow
        'Chronic': '#dc3545'  # Danger red
    }
    return colors.get(stability, '#6c757d')


def get_severity_color(severity: str) -> str:
    """Get color code for severity badge."""
    colors = {
        'Low': '#28a745',  # Success green
        'Medium': '#ffc107',  # Warning yellow
        'High': '#fd7e14',  # Orange
        'Critical': '#dc3545'  # Danger red
    }
    return colors.get(severity, '#6c757d')


def get_decision_color(decision: str) -> str:
    """Get color code for decision badge."""
    colors = {
        'Act Now': '#dc3545',  # Danger red
        'Prepare': '#ffc107',  # Warning yellow
        'Monitor': '#17a2b8'  # Info blue
    }
    return colors.get(decision, '#6c757d')
