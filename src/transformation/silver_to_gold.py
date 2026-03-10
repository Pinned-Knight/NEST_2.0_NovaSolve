"""
Gold Layer Transformation Module
================================
Transforms Silver layer dimension and fact tables into analytics-ready Gold layer tables.

Gold Tables Created:
- gold_subject_metrics: Subject-level KPIs and Data Quality Index (DQI)
- gold_site_metrics: Site-level aggregated metrics
- gold_study_metrics: Study-level aggregated metrics

DQI Formula: DQI = 100 - Σ(Weight × Penalty)
where Penalty = min(actual_count / threshold, 1) × 100
"""

import pandas as pd
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# =============================================================================
# ENHANCED DQI CONFIGURATION (8 Components - Data-Driven from analysis)
# =============================================================================

DQI_WEIGHTS = {
    # Original 6 components (adjusted weights)
    'missing_visits': 0.10,   # Protocol compliance
    'missing_pages': 0.10,    # Data completeness
    'sae_issues': 0.15,       # Patient safety - critical
    'lab_issues': 0.10,       # Lab data quality
    'edrr_issues': 0.05,      # Regulatory readiness
    'uncoded_terms': 0.10,    # Data standardization
    # NEW: Query and Signature components from EDC Quality
    'open_queries': 0.20,     # Open queries (DM + Clinical + Site + Safety)
    'signature_issues': 0.20  # Overdue + Broken + Never signed CRFs
}

DQI_THRESHOLDS = {
    'missing_visits': 2,      # 90th percentile = 0, but meaningful at 2+
    'missing_pages': 6,       # 90th percentile analysis
    'sae_issues': 10,         # 90th percentile analysis
    'lab_issues': 70,         # Long-tail distribution
    'edrr_issues': 1,         # Rare but critical
    'uncoded_terms': 5,       # 90th percentile analysis
    'open_queries': 6,        # 90th percentile of total_queries
    'signature_issues': 25    # Combined overdue + broken + never signed
}

# Signal thresholds for flagging subjects (Enhanced with Query & Signature signals)
SIGNAL_THRESHOLDS = {
    # Original signals
    'safety_alert': {'column': 'sae_issues_count', 'threshold': 1},
    'visit_compliance_risk': {'column': 'missing_visits_count', 'threshold': 2},
    'page_completion_risk': {'column': 'missing_pages_count', 'threshold': 3},
    'lab_data_gap': {'column': 'lab_issues_count', 'threshold': 5},
    'coding_backlog': {'column': 'uncoded_terms_count', 'threshold': 2},
    'edrr_block': {'column': 'edrr_issues_count', 'threshold': 1},
    # NEW: Query and Signature signals
    'high_open_queries': {'column': 'open_queries', 'threshold': 5},
    'overdue_signatures': {'column': 'overdue_signatures', 'threshold': 3},
    'never_signed_crfs': {'column': 'crfs_never_signed', 'threshold': 5},
    'pending_sdv': {'column': 'crfs_require_sdv', 'threshold': 10}
}

DQI_SCORE_THRESHOLDS = {
    'critical': 50,
    'needs_attention': 75
}


def load_silver_tables(silver_path: Path) -> dict:
    """Load all Silver layer tables from parquet files."""
    tables = {}
    
    # Dimension tables
    for dim in ['dim_study', 'dim_site', 'dim_subject']:
        file_path = silver_path / f"{dim}.parquet"
        if file_path.exists():
            tables[dim] = pd.read_parquet(file_path)
            logger.info(f"Loaded {dim}: {len(tables[dim]):,} rows")
        else:
            logger.warning(f"Missing dimension table: {dim}")
    
    # Fact tables (including new fact_edc_quality for queries and signatures)
    fact_tables = ['fact_visits', 'fact_sae', 'fact_coding', 'fact_lab_issues',
                   'fact_missing_pages', 'fact_edrr', 'fact_inactivated', 'fact_edc_quality']
    
    for fact in fact_tables:
        file_path = silver_path / f"{fact}.parquet"
        if file_path.exists():
            tables[fact] = pd.read_parquet(file_path)
            logger.info(f"Loaded {fact}: {len(tables[fact]):,} rows")
    
    return tables


def calculate_issue_counts(tables: dict, dim_subject: pd.DataFrame) -> pd.DataFrame:
    """Calculate issue counts per subject from fact tables."""
    
    # Start with subject dimension
    df = dim_subject[['subject_key', 'study_id', 'site_id']].copy()
    
    # Missing visits count
    if 'fact_visits' in tables:
        visits_count = tables['fact_visits'].groupby('subject_key').size().reset_index(name='missing_visits_count')
        df = df.merge(visits_count, on='subject_key', how='left')
    else:
        df['missing_visits_count'] = 0
    
    # SAE issues count
    if 'fact_sae' in tables:
        sae_count = tables['fact_sae'].groupby('subject_key').size().reset_index(name='sae_issues_count')
        df = df.merge(sae_count, on='subject_key', how='left')
    else:
        df['sae_issues_count'] = 0
    
    # Lab issues count
    if 'fact_lab_issues' in tables:
        lab_count = tables['fact_lab_issues'].groupby('subject_key').size().reset_index(name='lab_issues_count')
        df = df.merge(lab_count, on='subject_key', how='left')
    else:
        df['lab_issues_count'] = 0
    
    # Missing pages count
    if 'fact_missing_pages' in tables:
        pages_count = tables['fact_missing_pages'].groupby('subject_key').size().reset_index(name='missing_pages_count')
        df = df.merge(pages_count, on='subject_key', how='left')
    else:
        df['missing_pages_count'] = 0
    
    # EDRR issues count
    if 'fact_edrr' in tables:
        edrr_count = tables['fact_edrr'].groupby('subject_key').size().reset_index(name='edrr_issues_count')
        df = df.merge(edrr_count, on='subject_key', how='left')
    else:
        df['edrr_issues_count'] = 0
    
    # Uncoded terms count
    if 'fact_coding' in tables:
        coding_df = tables['fact_coding']
        if 'coding_status' in coding_df.columns:
            uncoded = coding_df[coding_df['coding_status'] == 'UnCoded Term']
            uncoded_count = uncoded.groupby('subject_key').size().reset_index(name='uncoded_terms_count')
            df = df.merge(uncoded_count, on='subject_key', how='left')
        else:
            df['uncoded_terms_count'] = 0
    else:
        df['uncoded_terms_count'] = 0
    
    # NEW: EDC Quality metrics (queries and signatures)
    if 'fact_edc_quality' in tables:
        edc_quality = tables['fact_edc_quality']
        # Select columns needed for DQI
        edc_cols = ['subject_key', 'total_queries', 'crfs_overdue_45_days', 
                    'crfs_overdue_90_plus_days', 'broken_signatures', 
                    'crfs_never_signed', 'crfs_require_sdv']
        
        # Keep only columns that exist
        available_cols = ['subject_key'] + [c for c in edc_cols[1:] if c in edc_quality.columns]
        edc_subset = edc_quality[available_cols].copy()
        
        df = df.merge(edc_subset, on='subject_key', how='left')
        
        # Create composite metrics for DQI
        df['open_queries'] = df['total_queries'].fillna(0)
        df['overdue_signatures'] = (
            df['crfs_overdue_45_days'].fillna(0) + 
            df['crfs_overdue_90_plus_days'].fillna(0)
        )
        df['signature_issues'] = (
            df['overdue_signatures'] + 
            df['broken_signatures'].fillna(0) + 
            df['crfs_never_signed'].fillna(0)
        )
    else:
        # Default values if fact_edc_quality not available
        df['open_queries'] = 0
        df['total_queries'] = 0
        df['overdue_signatures'] = 0
        df['signature_issues'] = 0
        df['crfs_overdue_45_days'] = 0
        df['crfs_overdue_90_plus_days'] = 0
        df['broken_signatures'] = 0
        df['crfs_never_signed'] = 0
        df['crfs_require_sdv'] = 0
    
    # Fill NaN with 0 for all count columns (including new ones)
    count_cols = ['missing_visits_count', 'sae_issues_count', 'lab_issues_count',
                  'missing_pages_count', 'edrr_issues_count', 'uncoded_terms_count',
                  'open_queries', 'signature_issues', 'overdue_signatures',
                  'crfs_never_signed', 'crfs_require_sdv']
    for col in count_cols:
        if col in df.columns:
            df[col] = df[col].fillna(0).astype(int)
    
    return df


def calculate_dqi_score(row: pd.Series) -> float:
    """
    Calculate Enhanced Data Quality Index (DQI) for a single subject.
    
    Enhanced DQI uses 8 components (originally 6):
    - Original: missing_visits, missing_pages, sae_issues, lab_issues, edrr_issues, uncoded_terms
    - NEW: open_queries (20%), signature_issues (20%)
    
    DQI = 100 - Σ(Weight × Penalty)
    where Penalty = min(actual_count / threshold, 1) × 100
    """
    total_penalty = 0
    
    # Mapping from DQI component to column name
    mapping = {
        'missing_visits': 'missing_visits_count',
        'missing_pages': 'missing_pages_count',
        'sae_issues': 'sae_issues_count',
        'lab_issues': 'lab_issues_count',
        'edrr_issues': 'edrr_issues_count',
        'uncoded_terms': 'uncoded_terms_count',
        # NEW components from EDC Quality
        'open_queries': 'open_queries',
        'signature_issues': 'signature_issues'
    }
    
    for component, weight in DQI_WEIGHTS.items():
        col = mapping[component]
        threshold = DQI_THRESHOLDS[component]
        actual = row[col]
        
        # Penalty is capped at 100% for each component
        penalty = min(actual / threshold, 1) * 100
        total_penalty += weight * penalty
    
    return round(100 - total_penalty, 1)


def add_signals(df: pd.DataFrame) -> pd.DataFrame:
    """Add boolean signal columns based on thresholds."""
    
    # Issue-based signals
    for signal_name, config in SIGNAL_THRESHOLDS.items():
        col_name = f"signal_{signal_name}"
        df[col_name] = df[config['column']] >= config['threshold']
    
    # DQI-based signals
    df['signal_dqi_critical'] = df['dqi_score'] < DQI_SCORE_THRESHOLDS['critical']
    df['signal_dqi_needs_attention'] = df['dqi_score'] < DQI_SCORE_THRESHOLDS['needs_attention']
    
    # Composite signal
    signal_cols = [col for col in df.columns if col.startswith('signal_')]
    df['any_signal'] = df[signal_cols].any(axis=1)
    
    return df


def create_subject_metrics(tables: dict) -> pd.DataFrame:
    """Create gold_subject_metrics table with DQI and signals."""
    
    dim_subject = tables['dim_subject']
    
    # Calculate issue counts
    df = calculate_issue_counts(tables, dim_subject)
    
    # Calculate DQI score
    logger.info("Calculating DQI scores...")
    df['dqi_score'] = df.apply(calculate_dqi_score, axis=1)
    
    # Add signals
    df = add_signals(df)
    
    # Add DQI category
    def categorize_dqi(score):
        if score >= 90:
            return 'Excellent'
        elif score >= 75:
            return 'Good'
        elif score >= 50:
            return 'Needs Attention'
        else:
            return 'Critical'
    
    df['dqi_category'] = df['dqi_score'].apply(categorize_dqi)
    
    logger.info(f"Created gold_subject_metrics: {len(df):,} subjects")
    
    # Log DQI distribution
    dist = df['dqi_category'].value_counts()
    logger.info(f"DQI Distribution: {dist.to_dict()}")
    
    return df


def create_site_metrics(subject_metrics: pd.DataFrame) -> pd.DataFrame:
    """Create gold_site_metrics table aggregated from subject metrics."""
    
    agg_dict = {
        'subject_key': 'count',
        'missing_visits_count': 'sum',
        'missing_pages_count': 'sum',
        'sae_issues_count': 'sum',
        'lab_issues_count': 'sum',
        'edrr_issues_count': 'sum',
        'uncoded_terms_count': 'sum',
        # NEW: Query and Signature metrics
        'open_queries': 'sum',
        'signature_issues': 'sum',
        'dqi_score': 'mean',
        'signal_safety_alert': 'sum',
        'any_signal': 'sum'
    }
    
    site_df = subject_metrics.groupby(['study_id', 'site_id']).agg(agg_dict).reset_index()
    
    # Rename columns
    site_df.columns = ['study_id', 'site_id', 'subject_count',
                       'total_missing_visits', 'total_missing_pages',
                       'total_sae_issues', 'total_lab_issues', 'total_edrr_issues',
                       'total_uncoded_terms', 'total_open_queries', 'total_signature_issues',
                       'avg_dqi_score', 'subjects_safety_alert', 'subjects_with_signals']
    
    # Round DQI
    site_df['avg_dqi_score'] = site_df['avg_dqi_score'].round(1)
    
    # Calculate percentages
    site_df['pct_with_signals'] = (site_df['subjects_with_signals'] / site_df['subject_count'] * 100).round(1)
    site_df['pct_safety_alert'] = (site_df['subjects_safety_alert'] / site_df['subject_count'] * 100).round(1)
    
    logger.info(f"Created gold_site_metrics: {len(site_df):,} sites")
    
    return site_df


def create_study_metrics(subject_metrics: pd.DataFrame) -> pd.DataFrame:
    """Create gold_study_metrics table aggregated from subject metrics."""
    
    agg_dict = {
        'subject_key': 'count',
        'site_id': 'nunique',
        'missing_visits_count': 'sum',
        'missing_pages_count': 'sum',
        'sae_issues_count': 'sum',
        'lab_issues_count': 'sum',
        'edrr_issues_count': 'sum',
        'uncoded_terms_count': 'sum',
        # NEW: Query and Signature metrics
        'open_queries': 'sum',
        'signature_issues': 'sum',
        'dqi_score': 'mean',
        'signal_safety_alert': 'sum',
        'any_signal': 'sum'
    }
    
    study_df = subject_metrics.groupby('study_id').agg(agg_dict).reset_index()
    
    # Rename columns
    study_df.columns = ['study_id', 'subject_count', 'site_count',
                        'total_missing_visits', 'total_missing_pages',
                        'total_sae_issues', 'total_lab_issues', 'total_edrr_issues',
                        'total_uncoded_terms', 'total_open_queries', 'total_signature_issues',
                        'avg_dqi_score', 'subjects_safety_alert', 'subjects_with_signals']
    
    # Round DQI
    study_df['avg_dqi_score'] = study_df['avg_dqi_score'].round(1)
    
    # Calculate percentages
    study_df['pct_with_signals'] = (study_df['subjects_with_signals'] / study_df['subject_count'] * 100).round(1)
    study_df['pct_safety_alert'] = (study_df['subjects_safety_alert'] / study_df['subject_count'] * 100).round(1)
    
    logger.info(f"Created gold_study_metrics: {len(study_df):,} studies")
    
    return study_df


def transform_silver_to_gold(silver_path: str, gold_path: str) -> dict:
    """
    Main transformation function: Silver -> Gold layer.
    
    Args:
        silver_path: Path to Silver layer parquet files
        gold_path: Path to save Gold layer parquet files
        
    Returns:
        Dictionary with transformation statistics
    """
    silver_path = Path(silver_path)
    gold_path = Path(gold_path)
    gold_path.mkdir(parents=True, exist_ok=True)
    
    logger.info("=" * 60)
    logger.info("GOLD LAYER TRANSFORMATION")
    logger.info("=" * 60)
    
    # Load Silver tables
    logger.info("\n📥 Loading Silver layer tables...")
    tables = load_silver_tables(silver_path)
    
    # Create Gold tables
    logger.info("\n🔄 Creating Gold layer tables...")
    
    # Subject metrics (base table)
    subject_metrics = create_subject_metrics(tables)
    subject_metrics.to_parquet(gold_path / "gold_subject_metrics.parquet", index=False)
    
    # Site metrics (aggregated)
    site_metrics = create_site_metrics(subject_metrics)
    site_metrics.to_parquet(gold_path / "gold_site_metrics.parquet", index=False)
    
    # Study metrics (aggregated)
    study_metrics = create_study_metrics(subject_metrics)
    study_metrics.to_parquet(gold_path / "gold_study_metrics.parquet", index=False)
    
    # Compile statistics
    stats = {
        'gold_tables': {
            'gold_subject_metrics': len(subject_metrics),
            'gold_site_metrics': len(site_metrics),
            'gold_study_metrics': len(study_metrics)
        },
        'dqi_summary': {
            'avg_dqi': round(subject_metrics['dqi_score'].mean(), 1),
            'min_dqi': round(subject_metrics['dqi_score'].min(), 1),
            'max_dqi': round(subject_metrics['dqi_score'].max(), 1),
            'subjects_with_signals': int(subject_metrics['any_signal'].sum()),
            'pct_with_signals': round(subject_metrics['any_signal'].mean() * 100, 1)
        },
        'dqi_distribution': subject_metrics['dqi_category'].value_counts().to_dict()
    }
    
    logger.info("\n" + "=" * 60)
    logger.info("✅ GOLD LAYER TRANSFORMATION COMPLETE")
    logger.info("=" * 60)
    logger.info(f"\n📊 Summary:")
    logger.info(f"  - Subjects: {stats['gold_tables']['gold_subject_metrics']:,}")
    logger.info(f"  - Sites: {stats['gold_tables']['gold_site_metrics']:,}")
    logger.info(f"  - Studies: {stats['gold_tables']['gold_study_metrics']:,}")
    logger.info(f"  - Avg DQI: {stats['dqi_summary']['avg_dqi']}")
    logger.info(f"  - Subjects with signals: {stats['dqi_summary']['subjects_with_signals']:,} ({stats['dqi_summary']['pct_with_signals']}%)")
    
    return stats


if __name__ == "__main__":
    # For testing - run directly
    from pathlib import Path
    
    base_path = Path(__file__).parent.parent.parent
    silver_path = base_path / "data" / "silver"
    gold_path = base_path / "data" / "gold"
    
    stats = transform_silver_to_gold(str(silver_path), str(gold_path))
    print("\n📈 Transformation Statistics:")
    print(stats)
