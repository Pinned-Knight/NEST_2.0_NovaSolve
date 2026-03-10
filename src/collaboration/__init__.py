"""
Collaboration and Issue Tracking Module

This module provides simple issue tracking functionality for NEST 2.0,
allowing users to create, manage, and track issues related to data quality signals.
"""

from .issue_manager import (
    load_issues,
    create_issue,
    add_note,
    update_status,
    update_assignment,
    get_issue_stats,
    get_issue_by_id,
    filter_issues,
    check_issue_exists,
    check_subject_issue_exists,
    get_open_issues_for_subject,
    bulk_create_issues,
    # Governance workflow additions
    acknowledge_issue,
    mark_viewed,
    get_sla_status,
    auto_generate_from_governance,
    auto_resolve_from_governance,
    get_governance_stats,
    SLA_HOURS,
)

__all__ = [
    'load_issues',
    'create_issue',
    'add_note',
    'update_status',
    'update_assignment',
    'get_issue_stats',
    'get_issue_by_id',
    'filter_issues',
    'check_issue_exists',
    'check_subject_issue_exists',
    'get_open_issues_for_subject',
    'bulk_create_issues',
    'acknowledge_issue',
    'mark_viewed',
    'get_sla_status',
    'auto_generate_from_governance',
    'auto_resolve_from_governance',
    'get_governance_stats',
    'SLA_HOURS',
]
