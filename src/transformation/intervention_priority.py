"""
Intervention Priority Engine
==============================
2-axis governance model combining:
  Axis 1 → Data Readiness (DQI)
  Axis 2 → Risk Level (derived from Signal Intelligence)

Result → Deterministic Intervention Priority + Explainability + Simulation

The two axes are NEVER merged into a single numeric score.
They are combined via a deterministic matrix to produce action states.

Pipeline:
  Step 1: Map DQI to Data Readiness category
  Step 2: Classify signal-level risk from stability × severity
  Step 3: Aggregate to subject-level worst-case risk
  Step 4: Apply Intervention Priority Matrix
  Step 5: Build deterministic explainability
  Step 6: Run projection simulation

Author: NEST 2.0 Team
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# =============================================================================
# CONSTANTS
# =============================================================================

PIPELINE_VERSION = '1.0.0'

# --- Axis 1: Data Readiness (maps existing DQI categories) ---
# Uses the SAME thresholds as silver_to_gold.py categorize_dqi()
DATA_READINESS_MAP = {
    'Excellent': 'Ready',
    'Good':      'Stable',
    'Needs Attention': 'At Risk',
    'Critical':  'Blocked',
}

# Reverse map for threshold-based assignment when dqi_category is missing
DATA_READINESS_THRESHOLDS = [
    (90, 'Ready'),
    (75, 'Stable'),
    (50, 'At Risk'),
    (0,  'Blocked'),
]

# --- Axis 2: Risk Level (from signal stability × severity) ---
RISK_SEVERITY_ORDER = ['Low', 'Medium', 'High', 'Critical']
RISK_SEVERITY_RANK = {v: i for i, v in enumerate(RISK_SEVERITY_ORDER)}

# --- Intervention Priority Matrix ---
# Row = data_readiness_category, Column = risk_level
# Kept as nested dict for O(1) lookup
PRIORITY_MATRIX = {
    'Ready': {
        'Low':      'Routine Monitoring',
        'Medium':   'Watchlist',
        'High':     'Proactive Correction',
        'Critical': 'Immediate Action Required',
    },
    'Stable': {
        'Low':      'Watchlist',
        'Medium':   'Proactive Correction',
        'High':     'Immediate Action Required',
        'Critical': 'Immediate Action Required',
    },
    'At Risk': {
        'Low':      'Proactive Correction',
        'Medium':   'Immediate Action Required',
        'High':     'Immediate Action Required',
        'Critical': 'Immediate Action Required',
    },
    'Blocked': {
        'Low':      'Immediate Action Required',
        'Medium':   'Immediate Action Required',
        'High':     'Immediate Action Required',
        'Critical': 'Immediate Action Required',
    },
}

PRIORITY_ORDER = {
    'Immediate Action Required': 1,
    'Proactive Correction': 2,
    'Watchlist': 3,
    'Routine Monitoring': 4,
}

PRIORITY_COLORS = {
    'Immediate Action Required': '#dc3545',
    'Proactive Correction': '#fd7e14',
    'Watchlist': '#ffc107',
    'Routine Monitoring': '#28a745',
}

READINESS_COLORS = {
    'Ready':   '#28a745',
    'Stable':  '#17a2b8',
    'At Risk': '#ffc107',
    'Blocked': '#dc3545',
}

RISK_COLORS = {
    'Low':      '#28a745',
    'Medium':   '#ffc107',
    'High':     '#fd7e14',
    'Critical': '#dc3545',
}

# --- Downside Exposure / Stake descriptions per signal type ---
DOWNSIDE_STAKES = {
    'signal_safety_alert': {
        'stake': 'Patient safety & regulatory compliance at risk. Unresolved SAE discrepancies can trigger FDA Form 483 findings and clinical hold.',
        'regulatory': True,
    },
    'signal_high_open_queries': {
        'stake': 'Data integrity degradation. Open queries delay database lock and increase error propagation across downstream analyses.',
        'regulatory': False,
    },
    'signal_overdue_signatures': {
        'stake': 'GCP non-compliance risk. Overdue CRF signatures violate 21 CFR Part 11 and may invalidate source data verification.',
        'regulatory': True,
    },
    'signal_never_signed_crfs': {
        'stake': 'Systematic documentation gap. Never-signed CRFs indicate process breakdown requiring root cause investigation.',
        'regulatory': True,
    },
    'signal_pending_sdv': {
        'stake': 'Monitoring quality risk. Pending SDV means data has not been independently verified against source.',
        'regulatory': False,
    },
    'signal_visit_compliance_risk': {
        'stake': 'Protocol deviation exposure. Missed visits create data gaps that may affect endpoint evaluation.',
        'regulatory': False,
    },
    'signal_page_completion_risk': {
        'stake': 'CRF completeness risk. Missing pages degrade data availability for interim and final analyses.',
        'regulatory': False,
    },
    'signal_lab_data_gap': {
        'stake': 'Safety monitoring gap. Missing lab data means adverse trends may go undetected.',
        'regulatory': True,
    },
    'signal_coding_backlog': {
        'stake': 'Coding delay affects MedDRA/WHODrug reconciliation. Unmapped terms delay safety signal detection.',
        'regulatory': False,
    },
    'signal_edrr_block': {
        'stake': 'eSource-EDC reconciliation failure. EDRR blocks prevent data from flowing through validation pipeline.',
        'regulatory': False,
    },
    'signal_dqi_critical': {
        'stake': 'Composite quality failure. Subject data quality is below minimum threshold across multiple dimensions.',
        'regulatory': False,
    },
    'signal_dqi_needs_attention': {
        'stake': 'Quality trending downward. Pre-emptive intervention can prevent escalation to Critical DQI.',
        'regulatory': False,
    },
}

# Readiness explanation templates
READINESS_EXPLANATIONS = {
    'Ready': 'Data quality is excellent (DQI ≥ 90). Subject data meets all completeness and compliance thresholds.',
    'Stable': 'Data quality is good (DQI 75–89). Minor gaps exist but data is usable for interim analyses.',
    'At Risk': 'Data quality needs attention (DQI 50–74). Multiple quality dimensions are degraded. Intervention needed to prevent further decay.',
    'Blocked': 'Data quality is critical (DQI < 50). Subject data is unreliable for decision-making. Immediate remediation required.',
}

RISK_EXPLANATIONS = {
    'Low': 'Risk is contained. Signals are emerging or low-rate with limited operational impact.',
    'Medium': 'Moderate risk. Persistent signals require monitoring and may need proactive steps.',
    'High': 'Elevated risk. Chronic or high-severity signals require corrective action within defined timelines.',
    'Critical': 'Maximum risk. Safety signals or critical severity — regulatory exposure demands immediate action.',
}


# =============================================================================
# STEP 1: DATA READINESS
# =============================================================================

def compute_data_readiness(gold_df: pd.DataFrame) -> pd.DataFrame:
    """
    Map existing DQI scores to data readiness categories.
    Uses existing dqi_category if available, otherwise falls back to score thresholds.
    Does NOT modify the original DQI score.
    """
    result = gold_df[['subject_key', 'study_id', 'site_id', 'dqi_score']].copy()

    if 'dqi_category' in gold_df.columns:
        result['data_readiness_category'] = gold_df['dqi_category'].map(DATA_READINESS_MAP)
    else:
        result['data_readiness_category'] = pd.cut(
            gold_df['dqi_score'],
            bins=[-np.inf, 50, 75, 90, np.inf],
            labels=['Blocked', 'At Risk', 'Stable', 'Ready'],
            right=False,
        )

    # Fill any unmapped values
    result['data_readiness_category'] = result['data_readiness_category'].fillna('Blocked')
    result['data_readiness_score'] = gold_df['dqi_score']

    logger.info(f"Data Readiness distribution:")
    for cat, count in result['data_readiness_category'].value_counts().items():
        logger.info(f"  {cat}: {count:,}")

    return result


# =============================================================================
# STEP 2: SIGNAL-LEVEL RISK CLASSIFICATION
# =============================================================================

def classify_signal_risk_level(stability: str, severity: str) -> str:
    """
    Deterministic risk level from stability × severity.

    Rules (evaluated in order):
      1. severity == Critical → Critical (regulatory blockers always Critical)
      2. stability == Chronic AND severity in (High, Medium) → High
      3. stability == Persistent → Medium
      4. else → Low

    A signal appearing is not the same as a signal being stable enough to act on.
    This function evaluates confidence stability and downside exposure
    before promoting risk level.
    """
    if severity == 'Critical':
        return 'Critical'
    if stability == 'Chronic' and severity in ('High', 'Medium'):
        return 'High'
    if stability == 'Persistent':
        return 'Medium'
    return 'Low'


def compute_signal_risk_levels(enriched_df: pd.DataFrame) -> pd.DataFrame:
    """
    Vectorized risk level classification for all signals.
    """
    result = enriched_df.copy()
    result['risk_level'] = result.apply(
        lambda row: classify_signal_risk_level(
            row.get('stability', 'Emerging'),
            row.get('severity', 'Low')
        ),
        axis=1
    )
    result['risk_rank'] = result['risk_level'].map(RISK_SEVERITY_RANK)

    logger.info(f"Signal-level risk distribution:")
    for level, count in result['risk_level'].value_counts().items():
        logger.info(f"  {level}: {count:,}")

    return result


# =============================================================================
# STEP 3: SUBJECT-LEVEL RISK AGGREGATION (WORST-CASE)
# =============================================================================

def aggregate_subject_risk(enriched_with_risk: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate signal-level risks to one row per subject.
    Strategy: worst-case (highest risk_rank wins).

    Also carries forward the fields from the highest-priority signal:
      - assigned_role, timeline, escalation_path, decision, signal_type, stability, severity
    """
    if enriched_with_risk.empty:
        return pd.DataFrame(columns=[
            'subject_key', 'risk_level', 'risk_rank',
            'worst_signal_type', 'worst_stability', 'worst_severity',
            'assigned_role', 'timeline', 'escalation_path', 'decision',
            'active_signal_count', 'signal_types_list',
        ])

    # Sort by risk_rank descending so worst is first
    sorted_df = enriched_with_risk.sort_values('risk_rank', ascending=False)

    # Take the worst signal row per subject
    worst = sorted_df.groupby('subject_key').first().reset_index()

    # Count total active signals per subject
    signal_counts = enriched_with_risk.groupby('subject_key').agg(
        active_signal_count=('signal_type', 'count'),
        signal_types_list=('signal_type', lambda x: ', '.join(sorted(x.unique()))),
    ).reset_index()

    result = worst[['subject_key', 'risk_level', 'risk_rank',
                     'signal_type', 'stability', 'severity',
                     'assigned_role', 'timeline', 'escalation_path', 'decision']].copy()
    result = result.rename(columns={
        'signal_type': 'worst_signal_type',
        'stability': 'worst_stability',
        'severity': 'worst_severity',
    })

    result = result.merge(signal_counts, on='subject_key', how='left')

    logger.info(f"Subject-level risk aggregation: {len(result):,} subjects")
    return result


# =============================================================================
# STEP 4: INTERVENTION PRIORITY MATRIX
# =============================================================================

def classify_intervention_priority(data_readiness_category: str, risk_level: str) -> str:
    """
    Pure deterministic matrix lookup.
    Two axes → one action state. Never a merged score.
    """
    row = PRIORITY_MATRIX.get(data_readiness_category, PRIORITY_MATRIX['Blocked'])
    return row.get(risk_level, 'Immediate Action Required')


def apply_intervention_priority(merged_df: pd.DataFrame) -> pd.DataFrame:
    """
    Vectorized matrix application across all subjects.
    """
    result = merged_df.copy()
    result['intervention_priority'] = result.apply(
        lambda row: classify_intervention_priority(
            row['data_readiness_category'],
            row['risk_level']
        ),
        axis=1
    )
    result['priority_order'] = result['intervention_priority'].map(PRIORITY_ORDER)

    logger.info(f"Intervention Priority distribution:")
    for priority, count in result['intervention_priority'].value_counts().items():
        logger.info(f"  {priority}: {count:,} (order={PRIORITY_ORDER.get(priority, '?')})")

    return result


# =============================================================================
# STEP 5: EXPLAINABILITY (DETERMINISTIC — NO LLM)
# =============================================================================

def build_intervention_explanation(row) -> Dict[str, str]:
    """
    Build structured explainability dict for a single subject row.
    Fully deterministic. LLM is optional and triggered separately.
    """
    readiness_cat = row.get('data_readiness_category', 'Blocked')
    risk_lvl = row.get('risk_level', 'Low')
    worst_signal = row.get('worst_signal_type', '')
    priority = row.get('intervention_priority', 'Immediate Action Required')

    stake_info = DOWNSIDE_STAKES.get(worst_signal, {
        'stake': 'Operational quality risk requiring attention.',
        'regulatory': False,
    })

    return {
        'why_quality': READINESS_EXPLANATIONS.get(readiness_cat, ''),
        'why_risk': RISK_EXPLANATIONS.get(risk_lvl, ''),
        'what_is_at_stake': stake_info['stake'],
        'regulatory_exposure': stake_info['regulatory'],
        'recommended_action': row.get('recommended_action', 'Review and take corrective action per protocol.'),
        'assigned_to': row.get('assigned_role', 'Study Team'),
        'timeline': row.get('timeline', 'As soon as possible'),
        'escalation_path': row.get('escalation_path', 'Site → CRA → Study Lead'),
        'impact_if_resolved': (
            f"Resolving the worst signal ({worst_signal.replace('signal_', '').replace('_', ' ').title()}) "
            f"would move this subject from '{priority}' status. "
            f"DQI could improve by up to +{row.get('max_recoverable_dqi', 0):.1f} points."
        ),
    }


def add_explainability(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add explainability columns to the governance dataframe.
    Stores explanation as individual columns (not a nested dict) for Parquet compatibility.
    """
    result = df.copy()

    explanations = result.apply(build_intervention_explanation, axis=1)
    explanation_df = pd.DataFrame(explanations.tolist(), index=result.index)

    for col in explanation_df.columns:
        result[f'explain_{col}'] = explanation_df[col]

    logger.info("Added explainability columns")
    return result


# =============================================================================
# STEP 6: SIMULATION ENGINE
# =============================================================================

def simulate_intervention_projection(
    df: pd.DataFrame,
    resolved_fraction: float = 0.5,
) -> pd.DataFrame:
    """
    Project what happens if resolved_fraction of the worst signal is resolved.

    Updates:
      - projected_dqi (from existing max_recoverable_dqi in enriched_signals)
      - projected_data_readiness_category
      - projected_risk_level (drops one tier when resolved_fraction >= 0.5)
      - projected_intervention_priority
      - readiness_delta, risk_delta, priority_change
    """
    result = df.copy()

    # --- Projected DQI ---
    max_recover = result.get('max_recoverable_dqi', pd.Series(0, index=result.index)).fillna(0)
    result['projected_dqi'] = (result['data_readiness_score'] + max_recover * resolved_fraction).clip(upper=100)

    # --- Projected Data Readiness ---
    result['projected_data_readiness_category'] = result['projected_dqi'].apply(
        lambda score: next(
            (cat for threshold, cat in DATA_READINESS_THRESHOLDS if score >= threshold),
            'Blocked'
        )
    )

    # --- Projected Risk Level ---
    # If resolved_fraction >= 0.5, risk drops one tier; if >= 1.0, drops two tiers
    def project_risk(current_risk, frac):
        rank = RISK_SEVERITY_RANK.get(current_risk, 0)
        if frac >= 1.0:
            rank = max(0, rank - 2)
        elif frac >= 0.5:
            rank = max(0, rank - 1)
        return RISK_SEVERITY_ORDER[rank]

    result['projected_risk_level'] = result['risk_level'].apply(
        lambda r: project_risk(r, resolved_fraction)
    )

    # --- Projected Intervention Priority ---
    result['projected_intervention_priority'] = result.apply(
        lambda row: classify_intervention_priority(
            row['projected_data_readiness_category'],
            row['projected_risk_level']
        ),
        axis=1
    )
    result['projected_priority_order'] = result['projected_intervention_priority'].map(PRIORITY_ORDER)

    # --- Deltas ---
    result['readiness_delta'] = result['projected_dqi'] - result['data_readiness_score']
    result['risk_delta'] = (
        result['risk_level'].map(RISK_SEVERITY_RANK).fillna(0)
        - result['projected_risk_level'].map(RISK_SEVERITY_RANK).fillna(0)
    ).astype(int)
    result['priority_change'] = (
        result['priority_order'].fillna(4)
        - result['projected_priority_order'].fillna(4)
    ).astype(int)

    improved = (result['priority_change'] > 0).sum()
    logger.info(f"Simulation ({resolved_fraction*100:.0f}% resolution): {improved:,} subjects would improve priority")

    return result


# =============================================================================
# PIPELINE ORCHESTRATOR
# =============================================================================

def run_intervention_priority_pipeline(
    gold_df: pd.DataFrame,
    enriched_signals_df: pd.DataFrame,
    resolved_fraction: float = 0.5,
) -> pd.DataFrame:
    """
    Full Intervention Priority Pipeline.

    Inputs:
      - gold_df: gold_subject_metrics.parquet (all subjects, with DQI)
      - enriched_signals_df: enriched_signals.parquet (signal-level, from Signal Intelligence)
      - resolved_fraction: for simulation (default 0.5)

    Output:
      - DataFrame with one row per subject (all 57,997), including those with no signals

    Columns produced:
      subject_key, study_id, site_id,
      data_readiness_score, data_readiness_category,
      risk_level, risk_rank,
      intervention_priority, priority_order,
      worst_signal_type, worst_stability, worst_severity,
      assigned_role, timeline, escalation_path, decision,
      active_signal_count, signal_types_list,
      projected_dqi, projected_data_readiness_category,
      projected_risk_level, projected_intervention_priority,
      readiness_delta, risk_delta, priority_change,
      explain_why_quality, explain_why_risk, explain_what_is_at_stake,
      explain_regulatory_exposure, explain_recommended_action,
      explain_assigned_to, explain_timeline, explain_escalation_path,
      explain_impact_if_resolved,
      pipeline_version, pipeline_run_timestamp
    """
    logger.info("=" * 70)
    logger.info("INTERVENTION PRIORITY ENGINE")
    logger.info("=" * 70)

    # --- Step 1: Data Readiness ---
    logger.info("\n--- Step 1: Data Readiness (Quality Axis) ---")
    readiness_df = compute_data_readiness(gold_df)

    # --- Step 2: Signal Risk Classification ---
    logger.info("\n--- Step 2: Signal-Level Risk Classification (Risk Axis) ---")
    if enriched_signals_df is not None and not enriched_signals_df.empty:
        enriched_with_risk = compute_signal_risk_levels(enriched_signals_df)
    else:
        enriched_with_risk = pd.DataFrame()
        logger.info("  No enriched signals — all subjects will receive risk_level = 'Low'")

    # --- Step 3: Subject-Level Risk Aggregation ---
    logger.info("\n--- Step 3: Subject-Level Risk Aggregation ---")
    subject_risk = aggregate_subject_risk(enriched_with_risk)

    # Also collect max_recoverable_dqi and recommended_action from enriched signals (per subject, worst signal)
    if not enriched_with_risk.empty:
        extra_cols = []
        if 'max_recoverable_dqi' in enriched_with_risk.columns:
            extra_cols.append('max_recoverable_dqi')
        if 'recommended_action' in enriched_with_risk.columns:
            extra_cols.append('recommended_action')

        if extra_cols:
            # Take max_recoverable_dqi and recommended_action from the worst signal (already sorted)
            worst_extras = enriched_with_risk.sort_values('risk_rank', ascending=False).groupby('subject_key').first()[extra_cols].reset_index()
            subject_risk = subject_risk.merge(worst_extras, on='subject_key', how='left')

    # --- Step 4: Merge Readiness + Risk → Priority Matrix ---
    logger.info("\n--- Step 4: Intervention Priority Matrix ---")
    merged = readiness_df.merge(subject_risk, on='subject_key', how='left')

    # Subjects with no signals → Low risk
    merged['risk_level'] = merged['risk_level'].fillna('Low')
    merged['risk_rank'] = merged['risk_level'].map(RISK_SEVERITY_RANK)
    merged['active_signal_count'] = merged['active_signal_count'].fillna(0).astype(int)
    merged['signal_types_list'] = merged['signal_types_list'].fillna('')
    merged['worst_signal_type'] = merged['worst_signal_type'].fillna('none')
    merged['worst_stability'] = merged['worst_stability'].fillna('none')
    merged['worst_severity'] = merged['worst_severity'].fillna('none')
    merged['assigned_role'] = merged['assigned_role'].fillna('N/A')
    merged['timeline'] = merged['timeline'].fillna('N/A')
    merged['escalation_path'] = merged['escalation_path'].fillna('N/A')
    merged['decision'] = merged['decision'].fillna('N/A')
    merged['max_recoverable_dqi'] = merged.get('max_recoverable_dqi', pd.Series(0, index=merged.index)).fillna(0)
    if 'recommended_action' not in merged.columns:
        merged['recommended_action'] = 'No active signals — continue routine monitoring.'

    governance = apply_intervention_priority(merged)

    # --- Step 5: Explainability ---
    logger.info("\n--- Step 5: Explainability Layer ---")
    governance = add_explainability(governance)

    # --- Step 6: Simulation ---
    logger.info(f"\n--- Step 6: Simulation Engine ({resolved_fraction*100:.0f}% resolution) ---")
    governance = simulate_intervention_projection(governance, resolved_fraction)

    # --- Metadata ---
    governance['pipeline_version'] = PIPELINE_VERSION
    governance['pipeline_run_timestamp'] = datetime.now()

    logger.info("\n" + "=" * 70)
    logger.info("INTERVENTION PRIORITY ENGINE COMPLETE")
    logger.info(f"Total subjects: {len(governance):,}")
    logger.info("=" * 70)

    return governance


# =============================================================================
# HELPER FUNCTIONS (for dashboard use)
# =============================================================================

def get_priority_color(priority: str) -> str:
    """Get color code for intervention priority badge."""
    return PRIORITY_COLORS.get(priority, '#6c757d')


def get_readiness_color(readiness: str) -> str:
    """Get color code for data readiness badge."""
    return READINESS_COLORS.get(readiness, '#6c757d')


def get_risk_color(risk: str) -> str:
    """Get color code for risk level badge."""
    return RISK_COLORS.get(risk, '#6c757d')


def load_governance_state(collaboration_path: Path = None) -> Optional[pd.DataFrame]:
    """
    Load governance_state.parquet if it exists.
    Returns None if file does not exist (graceful fallback).
    """
    if collaboration_path is None:
        collaboration_path = Path(__file__).parent.parent.parent / "data" / "collaboration"
    path = collaboration_path / "governance_state.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return None
