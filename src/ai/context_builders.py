"""
Context Builders for NEST 2.0 AI Features
Converts DataFrames and data structures into AI-ready context dictionaries
"""

import pandas as pd
from typing import Dict, Any, Optional


def build_site_context(site_row: pd.Series) -> Dict[str, Any]:
    """
    Build a context dictionary for site health summary from a site metrics row.
    
    Args:
        site_row: A row from gold_site_metrics DataFrame
        
    Returns:
        Dictionary with site data formatted for AI prompt
    """
    context = {
        "site_id": str(site_row.get('site_id', 'Unknown')),
        "study_id": str(site_row.get('study_id', 'Unknown')),
        "subject_count": int(site_row.get('subject_count', 0)),
        "avg_dqi_score": round(float(site_row.get('avg_dqi_score', 0)), 1),
        "subjects_with_signals": int(site_row.get('subjects_with_signals', 0)),
        "pct_with_signals": round(float(site_row.get('pct_with_signals', 0)), 1),
        "total_sae_issues": int(site_row.get('total_sae_issues', 0)),
        "total_open_queries": int(site_row.get('total_open_queries', 0)),
        "total_signature_issues": int(site_row.get('total_signature_issues', 0)),
        "total_missing_pages": int(site_row.get('total_missing_pages', 0)),
        "total_missing_visits": int(site_row.get('total_missing_visits', 0)),
        "total_lab_issues": int(site_row.get('total_lab_issues', 0)),
        "total_uncoded_terms": int(site_row.get('total_uncoded_terms', 0)),
        "total_edrr_issues": int(site_row.get('total_edrr_issues', 0)),
        "pct_safety_alert": round(float(site_row.get('pct_safety_alert', 0)), 1),
    }
    
    return context


def build_site_context_from_dict(site_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build a context dictionary from an existing dictionary (ensuring proper types).
    
    Args:
        site_data: Dictionary with site metrics
        
    Returns:
        Cleaned dictionary with proper types for AI prompt
    """
    context = {
        "site_id": str(site_data.get('site_id', 'Unknown')),
        "study_id": str(site_data.get('study_id', 'Unknown')),
        "subject_count": int(site_data.get('subject_count', 0)),
        "avg_dqi_score": round(float(site_data.get('avg_dqi_score', 0)), 1),
        "subjects_with_signals": int(site_data.get('subjects_with_signals', 0)),
        "pct_with_signals": round(float(site_data.get('pct_with_signals', 0)), 1),
        "total_sae_issues": int(site_data.get('total_sae_issues', 0)),
        "total_open_queries": int(site_data.get('total_open_queries', 0)),
        "total_signature_issues": int(site_data.get('total_signature_issues', 0)),
        "total_missing_pages": int(site_data.get('total_missing_pages', 0)),
        "total_missing_visits": int(site_data.get('total_missing_visits', 0)),
        "total_lab_issues": int(site_data.get('total_lab_issues', 0)),
        "total_uncoded_terms": int(site_data.get('total_uncoded_terms', 0)),
        "total_edrr_issues": int(site_data.get('total_edrr_issues', 0)),
        "pct_safety_alert": round(float(site_data.get('pct_safety_alert', 0)), 1),
    }
    
    return context


def build_study_context(study_row: pd.Series) -> Dict[str, Any]:
    """
    Build a context dictionary for study summary from a study metrics row.
    
    Args:
        study_row: A row from gold_study_metrics DataFrame
        
    Returns:
        Dictionary with study data formatted for AI prompt
    """
    context = {
        "study_id": str(study_row.get('study_id', 'Unknown')),
        "site_count": int(study_row.get('site_count', 0)),
        "subject_count": int(study_row.get('subject_count', 0)),
        "avg_dqi_score": round(float(study_row.get('avg_dqi_score', 0)), 1),
        "subjects_with_signals": int(study_row.get('subjects_with_signals', 0)),
        "pct_with_signals": round(float(study_row.get('pct_with_signals', 0)), 1),
        "total_sae_issues": int(study_row.get('total_sae_issues', 0)),
        "total_open_queries": int(study_row.get('total_open_queries', 0)),
        "total_signature_issues": int(study_row.get('total_signature_issues', 0)),
        "total_missing_pages": int(study_row.get('total_missing_pages', 0)),
        "total_missing_visits": int(study_row.get('total_missing_visits', 0)),
        "total_lab_issues": int(study_row.get('total_lab_issues', 0)),
        "total_uncoded_terms": int(study_row.get('total_uncoded_terms', 0)),
        "pct_safety_alert": round(float(study_row.get('pct_safety_alert', 0)), 1),
    }
    
    return context


def build_subject_context(subject_row: pd.Series) -> Dict[str, Any]:
    """
    Build a context dictionary for subject dossier from a subject metrics row.
    
    Args:
        subject_row: A row from gold_subject_metrics DataFrame
        
    Returns:
        Dictionary with subject data formatted for AI prompt
    """
    # Determine DQI category
    dqi_score = float(subject_row.get('dqi_score', 0))
    if dqi_score >= 90:
        dqi_category = "Excellent"
    elif dqi_score >= 75:
        dqi_category = "Good"
    elif dqi_score >= 50:
        dqi_category = "Needs Attention"
    else:
        dqi_category = "Critical"
    
    # Get active signals
    signal_columns = [col for col in subject_row.index if col.startswith('signal_')]
    active_signals = [col for col in signal_columns if subject_row.get(col, False)]
    
    context = {
        "subject_id": str(subject_row.get('subject_id', 'Unknown')),
        "study_id": str(subject_row.get('study_id', 'Unknown')),
        "site_id": str(subject_row.get('site_id', 'Unknown')),
        "dqi_score": round(dqi_score, 1),
        "dqi_category": dqi_category,
        "active_signals": active_signals,
        "sae_issues": int(subject_row.get('sae_issues_count', 0)),
        "open_queries": int(subject_row.get('open_queries', 0)),
        "signature_issues": int(subject_row.get('signature_issues', 0)),
        "missing_pages": int(subject_row.get('missing_pages_count', 0)),
        "missing_visits": int(subject_row.get('missing_visits_count', 0)),
        "lab_issues": int(subject_row.get('lab_issues_count', 0)),
        "uncoded_terms": int(subject_row.get('uncoded_terms_count', 0)),
        "edrr_issues": int(subject_row.get('edrr_issues_count', 0)),
    }
    
    return context


# =============================================================================
# SIGNAL INTELLIGENCE CONTEXT BUILDERS
# =============================================================================

STABILITY_EXPLANATIONS = {
    'Emerging': 'This is a new signal detected within the last 7 days. Early intervention can prevent escalation.',
    'Persistent': 'This signal has been active for 7-30 days. Without action, it may become a chronic issue.',
    'Chronic': 'This signal has persisted for over 30 days. This indicates a systemic issue requiring root cause analysis.'
}


def build_signal_rationale_context(signal_row: pd.Series) -> Dict[str, Any]:
    """
    Build a context dictionary for signal rationale generation.
    
    Args:
        signal_row: A row from enriched_signals DataFrame
        
    Returns:
        Dictionary with signal data formatted for AI rationale prompt
    """
    stability = str(signal_row.get('stability', 'Emerging'))
    severity = str(signal_row.get('severity', 'Medium'))
    decision = str(signal_row.get('decision', 'Monitor'))
    
    context = {
        "subject_key": str(signal_row.get('subject_key', 'Unknown')),
        "study_id": str(signal_row.get('study_id', 'Unknown')),
        "site_id": str(signal_row.get('site_id', 'Unknown')),
        "signal_type": str(signal_row.get('signal_type', 'Unknown')),
        "days_active": int(signal_row.get('days_active', 0)),
        "stability": stability,
        "stability_explanation": STABILITY_EXPLANATIONS.get(stability, ''),
        "severity": severity,
        "issue_rate_pct": round(float(signal_row.get('issue_rate_pct', 0)), 1),
        "decision": decision,
        "assigned_role": str(signal_row.get('assigned_role', 'Study Lead')),
        "recommended_action": str(signal_row.get('recommended_action', '')),
        "timeline": str(signal_row.get('timeline', '')),
        "escalation_path": str(signal_row.get('escalation_path', '')),
        "current_dqi": round(float(signal_row.get('current_dqi', 0)), 1),
        "projected_dqi": round(float(signal_row.get('projected_dqi', 0)), 1),
        "dqi_improvement": round(float(signal_row.get('dqi_improvement', 0)), 1),
    }
    
    return context


def build_portfolio_signals_context(signals_df: pd.DataFrame) -> Dict[str, Any]:
    """
    Build a context dictionary for portfolio-level signal summary.
    
    Args:
        signals_df: DataFrame with enriched signals across portfolio
        
    Returns:
        Dictionary with aggregated signal data for AI summary prompt
    """
    if signals_df.empty:
        return {
            "total_signals": 0,
            "studies_affected": 0,
            "sites_affected": 0,
            "decision_breakdown": {},
            "severity_breakdown": {},
            "signal_type_breakdown": {},
            "top_act_now_items": [],
            "avg_projected_improvement": 0
        }
    
    # Decision breakdown
    decision_counts = signals_df['decision'].value_counts().to_dict()
    
    # Severity breakdown
    severity_counts = signals_df['severity'].value_counts().to_dict()
    
    # Signal type breakdown
    signal_type_counts = signals_df['signal_type'].value_counts().to_dict()
    
    # Top "Act Now" items
    act_now = signals_df[signals_df['decision'] == 'Act Now'].head(10)
    top_items = []
    for _, row in act_now.iterrows():
        top_items.append({
            "study_id": str(row.get('study_id', '')),
            "site_id": str(row.get('site_id', '')),
            "subject_key": str(row.get('subject_key', '')),
            "signal_type": str(row.get('signal_type', '')),
            "severity": str(row.get('severity', '')),
            "days_active": int(row.get('days_active', 0))
        })
    
    context = {
        "total_signals": len(signals_df),
        "studies_affected": signals_df['study_id'].nunique(),
        "sites_affected": signals_df['site_id'].nunique(),
        "subjects_affected": signals_df['subject_key'].nunique(),
        "decision_breakdown": decision_counts,
        "severity_breakdown": severity_counts,
        "signal_type_breakdown": signal_type_counts,
        "top_act_now_items": top_items,
        "avg_projected_improvement": round(signals_df['dqi_improvement'].mean(), 1) if 'dqi_improvement' in signals_df.columns else 0
    }
    
    return context


def build_site_signals_context(signals_df: pd.DataFrame, site_id: str, study_id: str) -> Dict[str, Any]:
    """
    Build a context dictionary for site-level signal remediation.
    
    Args:
        signals_df: DataFrame with enriched signals
        site_id: Site identifier
        study_id: Study identifier
        
    Returns:
        Dictionary with site-specific signal data for AI remediation prompt
    """
    site_signals = signals_df[
        (signals_df['site_id'] == site_id) & 
        (signals_df['study_id'] == study_id)
    ]
    
    if site_signals.empty:
        return {
            "site_id": site_id,
            "study_id": study_id,
            "total_signals": 0,
            "signals_by_type": [],
            "decision_breakdown": {}
        }
    
    # Group by signal type
    signal_summary = []
    for signal_type in site_signals['signal_type'].unique():
        type_df = site_signals[site_signals['signal_type'] == signal_type]
        signal_summary.append({
            "signal_type": signal_type,
            "count": len(type_df),
            "stability": type_df['stability'].mode().iloc[0] if len(type_df) > 0 else 'Unknown',
            "avg_days_active": round(type_df['days_active'].mean(), 0),
            "recommended_action": type_df['recommended_action'].iloc[0] if len(type_df) > 0 else ''
        })
    
    context = {
        "site_id": site_id,
        "study_id": study_id,
        "total_signals": len(site_signals),
        "subjects_affected": site_signals['subject_key'].nunique(),
        "signals_by_type": signal_summary,
        "decision_breakdown": site_signals['decision'].value_counts().to_dict(),
        "severity_breakdown": site_signals['severity'].value_counts().to_dict(),
        "avg_current_dqi": round(site_signals['current_dqi'].mean(), 1) if 'current_dqi' in site_signals.columns else 0,
        "avg_projected_dqi": round(site_signals['projected_dqi'].mean(), 1) if 'projected_dqi' in site_signals.columns else 0
    }
    
    return context

