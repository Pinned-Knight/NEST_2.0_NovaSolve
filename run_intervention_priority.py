"""
Intervention Priority Pipeline Runner
=======================================
Standalone script to run the Intervention Priority Engine.

Requires:
  - Gold layer (gold_subject_metrics.parquet) — run_gold_transformation.py
  - Signal Intelligence (enriched_signals.parquet) — run_signal_intelligence.py

Produces:
  - data/collaboration/governance_state.parquet

Usage:
    python run_intervention_priority.py [--resolved-fraction 0.5]

Author: NEST 2.0 Team
"""

import argparse
import pandas as pd
from pathlib import Path
from datetime import datetime
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('intervention_priority.log')
    ]
)
logger = logging.getLogger(__name__)

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from src.transformation.intervention_priority import run_intervention_priority_pipeline


def main():
    parser = argparse.ArgumentParser(description='Run Intervention Priority Engine')
    parser.add_argument(
        '--resolved-fraction',
        type=float,
        default=0.5,
        help='Fraction of issues resolved for simulation (0.0–1.0, default: 0.5)'
    )
    args = parser.parse_args()

    resolved = max(0.0, min(1.0, args.resolved_fraction))

    logger.info("=" * 70)
    logger.info("NEST 2.0 Intervention Priority Engine")
    logger.info(f"Run Time: {datetime.now().isoformat()}")
    logger.info(f"Resolved Fraction: {resolved * 100:.0f}%")
    logger.info("=" * 70)

    data_path = project_root / "data"
    gold_path = data_path / "gold"
    collaboration_path = data_path / "collaboration"
    collaboration_path.mkdir(parents=True, exist_ok=True)

    # --- Load Gold subject metrics ---
    gold_file = gold_path / "gold_subject_metrics.parquet"
    if not gold_file.exists():
        logger.error(f"Gold subject metrics not found: {gold_file}")
        logger.error("Run: python run_gold_transformation.py first")
        sys.exit(1)

    gold_df = pd.read_parquet(gold_file)
    logger.info(f"Loaded gold_subject_metrics: {len(gold_df):,} rows")

    # --- Load enriched signals (optional — pipeline handles absence) ---
    enriched_file = collaboration_path / "enriched_signals.parquet"
    enriched_df = None
    if enriched_file.exists():
        enriched_df = pd.read_parquet(enriched_file)
        logger.info(f"Loaded enriched_signals: {len(enriched_df):,} rows")
    else:
        logger.warning("enriched_signals.parquet not found — all subjects will have risk_level = 'Low'")
        logger.warning("Run: python run_signal_intelligence.py first for full risk classification")

    # --- Run pipeline ---
    try:
        governance = run_intervention_priority_pipeline(
            gold_df=gold_df,
            enriched_signals_df=enriched_df,
            resolved_fraction=resolved,
        )

        # Save output
        output_path = collaboration_path / "governance_state.parquet"
        governance.to_parquet(output_path, index=False)
        logger.info(f"\nSaved governance state: {output_path}")

        # --- Summary ---
        logger.info("\n" + "=" * 70)
        logger.info("PIPELINE SUMMARY")
        logger.info("=" * 70)

        logger.info(f"\nTotal Subjects: {len(governance):,}")
        logger.info(f"Subjects with Active Signals: {(governance['active_signal_count'] > 0).sum():,}")
        logger.info(f"Subjects with No Signals: {(governance['active_signal_count'] == 0).sum():,}")

        logger.info("\nData Readiness (Quality Axis):")
        for cat in ['Ready', 'Stable', 'At Risk', 'Blocked']:
            count = (governance['data_readiness_category'] == cat).sum()
            logger.info(f"  {cat}: {count:,}")

        logger.info("\nRisk Level (Risk Axis):")
        for level in ['Low', 'Medium', 'High', 'Critical']:
            count = (governance['risk_level'] == level).sum()
            logger.info(f"  {level}: {count:,}")

        logger.info("\nIntervention Priority:")
        for priority in ['Immediate Action Required', 'Proactive Correction', 'Watchlist', 'Routine Monitoring']:
            count = (governance['intervention_priority'] == priority).sum()
            pct = count / len(governance) * 100 if len(governance) > 0 else 0
            logger.info(f"  {priority}: {count:,} ({pct:.1f}%)")

        # Simulation summary
        improved = (governance['priority_change'] > 0).sum()
        avg_dqi_lift = governance['readiness_delta'].mean()
        logger.info(f"\nSimulation ({resolved*100:.0f}% resolution):")
        logger.info(f"  Subjects that would improve priority: {improved:,}")
        logger.info(f"  Average DQI improvement: +{avg_dqi_lift:.2f} points")

        # Cross-tab
        logger.info("\nPriority Matrix Cross-Tab:")
        cross = pd.crosstab(
            governance['data_readiness_category'],
            governance['risk_level'],
            margins=True,
        )
        logger.info(f"\n{cross.to_string()}")

    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)

    logger.info("\n" + "=" * 70)
    logger.info("Pipeline completed successfully!")
    logger.info("=" * 70)


if __name__ == "__main__":
    main()
