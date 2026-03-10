"""
Signal Intelligence Pipeline Runner
====================================
Standalone script to run the Signal Intelligence Pipeline.

This script:
1. Loads Gold layer subject metrics
2. Loads Silver layer aging data (visits, pages, SAE)
3. Loads study metadata (dim_study)
4. Runs the full Signal Intelligence Pipeline
5. Saves enriched signals to collaboration/enriched_signals.parquet
6. Updates signal history in collaboration/signal_history.parquet

Usage:
    python run_signal_intelligence.py [--resolved-fraction 0.5]
    
Options:
    --resolved-fraction: Fraction of issues assumed resolved for DQI simulation (0.25, 0.5, 0.75, 1.0)
                        Default: 0.5 (50%)

Author: NEST 2.0 Team
"""

import argparse
import pandas as pd
from pathlib import Path
from datetime import datetime
import logging
import sys

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('signal_intelligence.log')
    ]
)
logger = logging.getLogger(__name__)

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from src.transformation.signal_intelligence import run_signal_intelligence_pipeline


def load_gold_subject_metrics(gold_path: Path) -> pd.DataFrame:
    """Load Gold layer subject metrics."""
    path = gold_path / "gold_subject_metrics.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Gold subject metrics not found: {path}")
    
    df = pd.read_parquet(path)
    logger.info(f"Loaded gold_subject_metrics: {len(df):,} rows")
    return df


def load_silver_aging_data(silver_path: Path) -> dict:
    """Load Silver layer fact tables with aging information."""
    aging_data = {}
    
    fact_tables = ['fact_visits', 'fact_missing_pages', 'fact_sae']
    
    for fact in fact_tables:
        path = silver_path / f"{fact}.parquet"
        if path.exists():
            aging_data[fact] = pd.read_parquet(path)
            logger.info(f"Loaded {fact}: {len(aging_data[fact]):,} rows")
        else:
            logger.warning(f"Aging data not found: {fact}")
    
    return aging_data


def load_study_metadata(silver_path: Path) -> pd.DataFrame:
    """Load study dimension table for Phase I override logic."""
    path = silver_path / "dim_study.parquet"
    if not path.exists():
        logger.warning(f"dim_study not found: {path}")
        return None
    
    df = pd.read_parquet(path)
    logger.info(f"Loaded dim_study: {len(df):,} rows")
    return df


def main():
    parser = argparse.ArgumentParser(description='Run Signal Intelligence Pipeline')
    parser.add_argument(
        '--resolved-fraction',
        type=float,
        default=0.5,
        choices=[0.25, 0.5, 0.75, 1.0],
        help='Fraction of issues resolved for DQI simulation (default: 0.5)'
    )
    args = parser.parse_args()
    
    logger.info("=" * 70)
    logger.info("NEST 2.0 Signal Intelligence Pipeline")
    logger.info(f"Run Time: {datetime.now().isoformat()}")
    logger.info(f"Resolved Fraction: {args.resolved_fraction * 100:.0f}%")
    logger.info("=" * 70)
    
    # Define paths
    data_path = project_root / "data"
    gold_path = data_path / "gold"
    silver_path = data_path / "silver"
    collaboration_path = data_path / "collaboration"
    
    # Ensure collaboration directory exists
    collaboration_path.mkdir(parents=True, exist_ok=True)
    
    try:
        # Load data
        logger.info("\n--- Loading Data ---")
        subject_metrics = load_gold_subject_metrics(gold_path)
        aging_data = load_silver_aging_data(silver_path)
        study_metadata = load_study_metadata(silver_path)
        
        # Check for active signals
        signal_cols = [col for col in subject_metrics.columns 
                       if col.startswith('signal_') and col != 'any_signal']
        
        active_signal_count = subject_metrics['any_signal'].sum() if 'any_signal' in subject_metrics.columns else 0
        logger.info(f"\nSubjects with active signals: {active_signal_count:,}")
        
        if active_signal_count == 0:
            logger.info("No active signals found. Pipeline complete with empty output.")
            # Create empty output file
            empty_df = pd.DataFrame()
            output_path = collaboration_path / "enriched_signals.parquet"
            empty_df.to_parquet(output_path, index=False)
            return
        
        # Run pipeline
        history_path = collaboration_path / "signal_history.parquet"
        
        enriched_signals, signal_history = run_signal_intelligence_pipeline(
            subject_metrics=subject_metrics,
            signal_history_path=history_path,
            aging_data=aging_data if aging_data else None,
            study_metadata=study_metadata,
            resolved_fraction=args.resolved_fraction
        )
        
        # Save enriched signals
        if not enriched_signals.empty:
            output_path = collaboration_path / "enriched_signals.parquet"
            enriched_signals.to_parquet(output_path, index=False)
            logger.info(f"\n✅ Saved enriched signals: {output_path}")
            
            # Print summary statistics
            logger.info("\n" + "=" * 70)
            logger.info("PIPELINE SUMMARY")
            logger.info("=" * 70)
            
            logger.info(f"\nTotal Enriched Signals: {len(enriched_signals):,}")
            logger.info(f"Unique Subjects: {enriched_signals['subject_key'].nunique():,}")
            logger.info(f"Studies Affected: {enriched_signals['study_id'].nunique()}")
            logger.info(f"Sites Affected: {enriched_signals['site_id'].nunique()}")
            
            logger.info("\nStability Distribution:")
            for stability, count in enriched_signals['stability'].value_counts().items():
                logger.info(f"  {stability}: {count:,}")
            
            logger.info("\nSeverity Distribution:")
            for severity, count in enriched_signals['severity'].value_counts().items():
                logger.info(f"  {severity}: {count:,}")
            
            logger.info("\nDecision Distribution:")
            for decision, count in enriched_signals['decision'].value_counts().items():
                logger.info(f"  {decision}: {count:,}")
            
            if 'dqi_improvement' in enriched_signals.columns:
                avg_improvement = enriched_signals['dqi_improvement'].mean()
                max_improvement = enriched_signals['dqi_improvement'].max()
                total_improvement = enriched_signals.groupby('subject_key')['dqi_improvement'].sum().sum()
                logger.info(f"\nDQI Impact Simulation ({args.resolved_fraction*100:.0f}% resolution):")
                logger.info(f"  Average improvement per signal: +{avg_improvement:.2f}")
                logger.info(f"  Maximum single improvement: +{max_improvement:.2f}")
                logger.info(f"  Total portfolio improvement potential: +{total_improvement:.2f}")
            
            # Role distribution
            logger.info("\nAction Assignment by Role:")
            for role, count in enriched_signals['assigned_role'].value_counts().items():
                logger.info(f"  {role}: {count:,}")
        else:
            logger.info("\nNo signals to enrich. Output is empty.")
        
        logger.info("\n" + "=" * 70)
        logger.info("Pipeline completed successfully!")
        logger.info("=" * 70)
        
    except FileNotFoundError as e:
        logger.error(f"Required data file not found: {e}")
        logger.error("Please ensure Gold layer transformation has been run first.")
        sys.exit(1)
    
    except Exception as e:
        logger.error(f"Pipeline failed with error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
