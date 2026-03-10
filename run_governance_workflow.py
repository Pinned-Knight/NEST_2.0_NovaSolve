"""
Governance Workflow Runner

Synchronises governance_state.parquet with the Issue Tracker:
  1. Auto-generates issues for subjects with an active Intervention Priority
     (Immediate Action / Proactive Correction / Watchlist) that have no open issue.
  2. Auto-resolves open issues for subjects whose priority has dropped to
     Routine Monitoring.

Usage:
    python run_governance_workflow.py
    python run_governance_workflow.py --dry-run
    python run_governance_workflow.py --created-by "Governance Engine v1"
"""

import argparse
import os
import sys
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
GOVERNANCE_FILE = "data/collaboration/governance_state.parquet"
ISSUES_FILE     = "data/collaboration/issues.parquet"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Governance Workflow Runner — sync governance state with Issue Tracker"
    )
    parser.add_argument(
        "--created-by",
        default="Governance Engine",
        help="Label recorded as the creator of auto-generated issues (default: 'Governance Engine')",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate the run without writing any changes",
    )
    return parser.parse_args()


def load_governance() -> pd.DataFrame:
    if not os.path.exists(GOVERNANCE_FILE):
        log.error("governance_state.parquet not found at %s", GOVERNANCE_FILE)
        log.error("Run `python run_intervention_priority.py` first.")
        sys.exit(1)
    df = pd.read_parquet(GOVERNANCE_FILE)
    log.info("Loaded governance_state.parquet  — %d subjects", len(df))
    return df


def print_issue_summary(governance_df: pd.DataFrame):
    """Print current priority distribution from governance state."""
    dist = governance_df["intervention_priority"].value_counts()
    log.info("--- Governance Priority Distribution ---")
    priority_order = [
        "Immediate Action Required",
        "Proactive Correction",
        "Watchlist",
        "Routine Monitoring",
    ]
    for p in priority_order:
        count = dist.get(p, 0)
        pct   = 100 * count / max(len(governance_df), 1)
        log.info("  %-35s %6d  (%5.1f%%)", p, count, pct)
    log.info("  %-35s %6d", "Total subjects", len(governance_df))


def main():
    args = parse_args()

    log.info("=" * 60)
    log.info("NEST 2.0  Governance Workflow Runner")
    log.info("Run timestamp : %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log.info("Dry run       : %s", args.dry_run)
    log.info("Created by    : %s", args.created_by)
    log.info("=" * 60)

    # ------------------------------------------------------------------
    # 1. Load governance state
    # ------------------------------------------------------------------
    governance_df = load_governance()
    print_issue_summary(governance_df)

    if args.dry_run:
        # Simulate counts without writing
        _simulate_dry_run(governance_df)
        return

    # ------------------------------------------------------------------
    # 2. Import collaboration functions (only after imports are confirmed)
    # ------------------------------------------------------------------
    sys.path.insert(0, os.path.abspath("."))
    from src.collaboration.issue_manager import (
        auto_generate_from_governance,
        auto_resolve_from_governance,
        get_governance_stats,
        load_issues,
    )

    # ------------------------------------------------------------------
    # 3. Pre-run stats
    # ------------------------------------------------------------------
    pre_stats = get_governance_stats()
    log.info("")
    log.info("--- Issue Tracker (before run) ---")
    log.info("  Total issues    : %d", pre_stats["total"])
    log.info("  Open            : %d", pre_stats["open"])
    log.info("  In Progress     : %d", pre_stats["in_progress"])
    log.info("  Resolved        : %d", pre_stats["resolved"])
    log.info("  Unacknowledged  : %d", pre_stats["unacknowledged"])
    log.info("  SLA Breached    : %d", pre_stats["sla_breached"])
    log.info("  Escalated       : %d", pre_stats["escalated"])

    # ------------------------------------------------------------------
    # 4. Auto-generate issues for active priorities
    # ------------------------------------------------------------------
    log.info("")
    log.info("--- Step 1 of 2: Auto-generating issues ---")
    created_count = auto_generate_from_governance(
        governance_df=governance_df,
        created_by=args.created_by,
    )
    log.info("  New issues created : %d", created_count)

    # ------------------------------------------------------------------
    # 5. Auto-resolve issues for Routine Monitoring subjects
    # ------------------------------------------------------------------
    log.info("")
    log.info("--- Step 2 of 2: Auto-resolving cleared issues ---")
    resolved_count = auto_resolve_from_governance(
        governance_df=governance_df,
        username=args.created_by,
    )
    log.info("  Issues auto-resolved : %d", resolved_count)

    # ------------------------------------------------------------------
    # 6. Post-run stats
    # ------------------------------------------------------------------
    post_stats = get_governance_stats()
    log.info("")
    log.info("--- Issue Tracker (after run) ---")
    log.info("  Total issues    : %d  (+%d)", post_stats["total"], post_stats["total"] - pre_stats["total"])
    log.info("  Open            : %d", post_stats["open"])
    log.info("  In Progress     : %d", post_stats["in_progress"])
    log.info("  Resolved        : %d  (+%d)", post_stats["resolved"], post_stats["resolved"] - pre_stats["resolved"])
    log.info("  Unacknowledged  : %d", post_stats["unacknowledged"])
    log.info("  SLA Breached    : %d", post_stats["sla_breached"])
    log.info("  SLA At Risk     : %d", post_stats["sla_at_risk"])
    log.info("  Escalated       : %d", post_stats["escalated"])
    log.info("")
    log.info("  Priority breakdown of open issues:")
    log.info("    Immediate Action Required : %d", post_stats["iar"])
    log.info("    Proactive Correction      : %d", post_stats["proactive"])
    log.info("    Watchlist                 : %d", post_stats["watchlist"])
    log.info("    Routine Monitoring        : %d", post_stats["routine"])

    if post_stats.get("avg_ack_hours") is not None:
        log.info("  Avg acknowledgment time : %.1f hours", post_stats["avg_ack_hours"])

    log.info("")
    log.info("Governance Workflow Runner complete.")
    log.info("=" * 60)


def _simulate_dry_run(governance_df: pd.DataFrame):
    """Print what WOULD happen without writing anything."""
    sys.path.insert(0, os.path.abspath("."))
    from src.collaboration.issue_manager import load_issues, check_issue_exists

    issues = load_issues()
    log.info("")
    log.info("[DRY RUN] Simulating issue generation / resolution ...")

    # Count what would be created
    active = governance_df[governance_df["intervention_priority"] != "Routine Monitoring"]
    would_create = 0
    for _, row in active.iterrows():
        subj_key = str(row.get("subject_key", ""))
        signal   = str(row.get("worst_signal_type", "signal_dqi_critical"))
        study    = str(row.get("study_id", ""))
        if subj_key and study and not check_issue_exists(subj_key, signal, study_id=study):
            would_create += 1

    # Count what would be resolved
    routine_subjs = set(
        governance_df[governance_df["intervention_priority"] == "Routine Monitoring"]["subject_key"]
        .astype(str)
        .tolist()
    )
    if len(issues) > 0:
        open_mask = issues["status"].isin(["Open", "InProgress"])
        subj_mask = issues["subject_id"].astype(str).isin(routine_subjs)
        would_resolve = int((open_mask & subj_mask).sum())
    else:
        would_resolve = 0

    log.info("[DRY RUN]  Issues that WOULD be created  : %d", would_create)
    log.info("[DRY RUN]  Issues that WOULD be resolved : %d", would_resolve)
    log.info("[DRY RUN]  No changes written.")


if __name__ == "__main__":
    main()
