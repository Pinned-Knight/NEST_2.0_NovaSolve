"""
Bronze to Silver Layer Transformation Module
=============================================

This module transforms raw Bronze layer Parquet files into normalized Silver layer tables
with standardized column names, clean identifiers, and proper data types.

Silver Layer Tables Created:
- Dimensions: dim_study, dim_site, dim_subject
- Facts: fact_visits, fact_sae, fact_coding, fact_lab_issues, fact_missing_pages, fact_edrr, fact_inactivated

Author: NEST 2.0 Implementation
Date: 2026-01-26
"""

import pandas as pd
from pathlib import Path
from datetime import datetime
import json

# ============================================================================
# CONFIGURATION
# ============================================================================

# Column mappings from source columns to standardized names
COLUMN_MAPPINGS = {
    'edc_metrics': {
        'Project Name': 'project_name',
        'Region': 'region',
        'Country': 'country',
        'Site ID': 'site_id',
        'Subject ID': 'subject_id',
        'Subject Status (Source: PRIMARY Form)': 'subject_status',
    },
}

# EDC Metrics column mapping for Query, Signature, and Page Action metrics
# NOTE: First 2 rows in source data are header labels, actual data starts at row 2
EDC_QUALITY_METRICS_MAPPING = {
    # Query metrics (8 columns)
    'CPMD_Queries status (Source:(Rave EDC : BO4))': 'dm_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).1': 'clinical_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).2': 'medical_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).3': 'site_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).4': 'field_monitor_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).5': 'coding_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).6': 'safety_queries',
    'CPMD_Queries status (Source:(Rave EDC : BO4)).7': 'total_queries',
    
    # PI Signature metrics (6 columns)
    'SSM_PI Signatures (Source: (Rave EDC : BO4))': 'crfs_signed',
    'SSM_PI Signatures (Source: (Rave EDC : BO4)).1': 'crfs_overdue_45_days',
    'SSM_PI Signatures (Source: (Rave EDC : BO4)).2': 'crfs_overdue_45_90_days',
    'SSM_PI Signatures (Source: (Rave EDC : BO4)).3': 'crfs_overdue_90_plus_days',
    'SSM_PI Signatures (Source: (Rave EDC : BO4)).4': 'broken_signatures',
    'SSM_PI Signatures (Source: (Rave EDC : BO4)).5': 'crfs_never_signed',
    
    # Page Action Status - SDV, Freeze, Lock (6 columns)
    'CPMD_Page Action Status (Source: (Rave EDC : BO4))': 'crfs_require_sdv',
    'CPMD_Page Action Status (Source: (Rave EDC : BO4)).1': 'forms_verified',
    'CPMD_Page Action Status (Source: (Rave EDC : BO4)).2': 'crfs_frozen',
    'CPMD_Page Action Status (Source: (Rave EDC : BO4)).3': 'crfs_not_frozen',
    'CPMD_Page Action Status (Source: (Rave EDC : BO4)).4': 'crfs_locked',
    'CPMD_Page Action Status (Source: (Rave EDC : BO4)).5': 'crfs_unlocked',
}

# Continuation of COLUMN_MAPPINGS for other file types
COLUMN_MAPPINGS['visit_tracker'] = {
    'Country': 'country',
    'Site': 'site_id',
    'Subject': 'subject_id',
    'Study': 'study_name',
    'Visit': 'visit_name',
    'Projected Date': 'projected_date',
    '# Days Outstanding': 'days_outstanding',
    'Actual Date': 'actual_date',
}

COLUMN_MAPPINGS['sae_dashboard'] = {
    'Study ID': 'study_name',
    'Country': 'country',
    'Site': 'site_id',
    'Patient ID': 'subject_id',
    'Discrepancy ID': 'discrepancy_id',
    'Form Name': 'form_name',
    'Discrepancy Created Timestamp in Dashboard': 'created_date',
    'Review Status': 'review_status',
    'Action Status': 'action_status',
    'source_sheet': 'sae_type',
}

COLUMN_MAPPINGS['meddra'] = {
    'Study': 'study_name',
    'Subject': 'subject_id',
    'Coding Status': 'coding_status',
    'Term': 'term',
    'Form': 'form_name',
}

COLUMN_MAPPINGS['whodrug'] = {
    'Study': 'study_name',
    'Subject': 'subject_id',
    'Coding Status': 'coding_status',
    'Term': 'term',
    'Form': 'form_name',
}

COLUMN_MAPPINGS['missing_lab'] = {
    'Country': 'country',
    'Site number': 'site_id',
    'Subject': 'subject_id',
}

COLUMN_MAPPINGS['missing_pages'] = {
    'Study Name': 'study_name',
    'SiteGroupName(CountryName)': 'country',
    'SiteNumber': 'site_id',
    'SubjectName': 'subject_id',
    'Overall Subject Status': 'subject_status',
}

COLUMN_MAPPINGS['edrr'] = {
    'Study': 'study_name',
    'Subject': 'subject_id',
    'Total Open issue Count per subject': 'open_issues',
}

COLUMN_MAPPINGS['inactivated'] = {
    'Country': 'country',
    'Study Site Number': 'site_id',
    'Subject': 'subject_id',
}


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def load_all_bronze(bronze_path: Path, file_type: str) -> pd.DataFrame:
    """
    Load all parquet files for a file type from Bronze layer.
    
    Args:
        bronze_path: Path to Bronze layer directory
        file_type: Type of file to load (e.g., 'edc_metrics')
    
    Returns:
        Combined DataFrame from all parquet files
    """
    all_data = []
    for pf in (bronze_path / file_type).glob("*.parquet"):
        df = pd.read_parquet(pf)
        all_data.append(df)
    return pd.concat(all_data, ignore_index=True) if all_data else pd.DataFrame()


def clean_subject_id(subject_id) -> str:
    """Standardize subject ID format."""
    if pd.isna(subject_id) or subject_id == '':
        return None
    return str(subject_id).strip()


def clean_site_id(site_id) -> str:
    """Standardize site ID format."""
    if pd.isna(site_id) or site_id == '':
        return None
    return str(site_id).strip()


def convert_mixed_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Convert mixed-type columns to strings for Parquet compatibility."""
    for col in df.columns:
        if df[col].dtype == 'object':
            df[col] = df[col].apply(lambda x: str(x) if pd.notna(x) and not isinstance(x, str) else x)
    return df


def save_to_silver(df: pd.DataFrame, silver_path: Path, table_name: str) -> Path:
    """
    Save DataFrame to Silver layer as parquet.
    
    Args:
        df: DataFrame to save
        silver_path: Path to Silver layer directory
        table_name: Name of the table
    
    Returns:
        Path to saved parquet file
    """
    silver_path.mkdir(parents=True, exist_ok=True)
    output_path = silver_path / f"{table_name}.parquet"
    
    # Convert mixed columns before saving
    df = convert_mixed_columns(df)
    
    df.to_parquet(output_path, index=False)
    print(f"  ✅ Saved {table_name}: {len(df):,} rows → {output_path.name}")
    return output_path


# ============================================================================
# DIMENSION TABLE BUILDERS
# ============================================================================

def build_dim_study(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build study dimension table with aggregate stats."""
    print("Building dim_study...")
    
    df_edc = load_all_bronze(bronze_path, 'edc_metrics')
    
    # Calculate stats per study
    study_stats = df_edc.groupby('_study_id').agg(
        total_subjects=('Subject ID', lambda x: x[x != ''].nunique()),
        total_sites=('Site ID', lambda x: x[x != ''].nunique()),
        total_countries=('Country', lambda x: x[x != ''].nunique()),
        total_regions=('Region', lambda x: x[x != ''].nunique()),
    ).reset_index()
    
    study_stats.columns = ['study_id', 'total_subjects', 'total_sites', 'total_countries', 'total_regions']
    study_stats['study_name'] = study_stats['study_id'].str.replace('_', ' ')
    
    dim_study = study_stats[['study_id', 'study_name', 'total_subjects', 'total_sites', 
                             'total_countries', 'total_regions']]
    
    save_to_silver(dim_study, silver_path, 'dim_study')
    return dim_study


def build_dim_site(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build site dimension table with hierarchy."""
    print("Building dim_site...")
    
    df_edc = load_all_bronze(bronze_path, 'edc_metrics')
    
    # Extract unique sites
    df_sites = df_edc[
        (df_edc['Site ID'].notna()) & (df_edc['Site ID'] != '')
    ][['_study_id', 'Region', 'Country', 'Site ID']].drop_duplicates()
    
    df_sites = df_sites.rename(columns={
        '_study_id': 'study_id',
        'Region': 'region',
        'Country': 'country',
        'Site ID': 'site_id'
    })
    
    df_sites['site_id'] = df_sites['site_id'].apply(clean_site_id)
    df_sites = df_sites.dropna(subset=['site_id'])
    
    # Count subjects per site
    subject_counts = df_edc[df_edc['Subject ID'] != ''].groupby(
        ['_study_id', 'Site ID']
    )['Subject ID'].nunique().reset_index()
    subject_counts.columns = ['study_id', 'site_id', 'subject_count']
    
    dim_site = df_sites.merge(subject_counts, on=['study_id', 'site_id'], how='left')
    dim_site['subject_count'] = dim_site['subject_count'].fillna(0).astype(int)
    dim_site['site_key'] = dim_site['study_id'] + '_' + dim_site['site_id']
    
    save_to_silver(dim_site, silver_path, 'dim_site')
    return dim_site


def build_dim_subject(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build subject dimension table."""
    print("Building dim_subject...")
    
    df_edc = load_all_bronze(bronze_path, 'edc_metrics')
    
    df_subjects = df_edc[
        (df_edc['Subject ID'].notna()) & (df_edc['Subject ID'] != '')
    ][['_study_id', 'Site ID', 'Subject ID', 'Subject Status (Source: PRIMARY Form)']].copy()
    
    df_subjects = df_subjects.rename(columns={
        '_study_id': 'study_id',
        'Site ID': 'site_id',
        'Subject ID': 'subject_id',
        'Subject Status (Source: PRIMARY Form)': 'subject_status'
    })
    
    df_subjects['subject_id'] = df_subjects['subject_id'].apply(clean_subject_id)
    df_subjects['site_id'] = df_subjects['site_id'].apply(clean_site_id)
    
    dim_subject = df_subjects.drop_duplicates(subset=['study_id', 'subject_id'])
    dim_subject['subject_key'] = dim_subject['study_id'] + '_' + dim_subject['subject_id']
    dim_subject['site_key'] = dim_subject['study_id'] + '_' + dim_subject['site_id'].fillna('Unknown')
    
    save_to_silver(dim_subject, silver_path, 'dim_subject')
    return dim_subject


# ============================================================================
# FACT TABLE BUILDERS
# ============================================================================

def build_fact_visits(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build missing visits fact table."""
    print("Building fact_visits...")
    
    df_visits = load_all_bronze(bronze_path, 'visit_tracker')
    
    visit_cols = {
        '_study_id': 'study_id', 'Country': 'country', 'Site': 'site_id',
        'Subject': 'subject_id', 'Visit': 'visit_name',
        'Projected Date': 'projected_date', '# Days Outstanding': 'days_outstanding',
        'Actual Date': 'actual_date',
    }
    
    existing_cols = [c for c in visit_cols.keys() if c in df_visits.columns]
    fact_visits = df_visits[existing_cols].copy()
    fact_visits = fact_visits.rename(columns={k: v for k, v in visit_cols.items() if k in existing_cols})
    
    fact_visits['subject_id'] = fact_visits['subject_id'].apply(clean_subject_id)
    fact_visits['site_id'] = fact_visits['site_id'].apply(clean_site_id)
    fact_visits = fact_visits.dropna(subset=['subject_id'])
    fact_visits['subject_key'] = fact_visits['study_id'] + '_' + fact_visits['subject_id']
    fact_visits['days_outstanding'] = pd.to_numeric(fact_visits['days_outstanding'], errors='coerce')
    
    save_to_silver(fact_visits, silver_path, 'fact_visits')
    return fact_visits


def build_fact_sae(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build SAE discrepancies fact table."""
    print("Building fact_sae...")
    
    df_sae = load_all_bronze(bronze_path, 'sae_dashboard')
    
    sae_cols = {
        '_study_id': 'study_id', 'Country': 'country', 'Site': 'site_id',
        'Patient ID': 'subject_id', 'Discrepancy ID': 'discrepancy_id',
        'Form Name': 'form_name',
        'Discrepancy Created Timestamp in Dashboard': 'created_date',
        'Review Status': 'review_status', 'Action Status': 'action_status',
        '_source_sheet': 'sae_type',
    }
    
    existing_cols = [c for c in sae_cols.keys() if c in df_sae.columns]
    fact_sae = df_sae[existing_cols].copy()
    fact_sae = fact_sae.rename(columns={k: v for k, v in sae_cols.items() if k in existing_cols})
    
    if 'sae_type' in fact_sae.columns:
        fact_sae['sae_type'] = fact_sae['sae_type'].apply(
            lambda x: 'DM' if 'DM' in str(x) else ('Safety' if 'Safety' in str(x) else 'Unknown')
        )
    
    fact_sae['subject_id'] = fact_sae['subject_id'].apply(clean_subject_id)
    fact_sae['site_id'] = fact_sae['site_id'].apply(clean_site_id)
    fact_sae = fact_sae.dropna(subset=['subject_id'])
    fact_sae['subject_key'] = fact_sae['study_id'] + '_' + fact_sae['subject_id']
    
    save_to_silver(fact_sae, silver_path, 'fact_sae')
    return fact_sae


def build_fact_coding(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build combined MedDRA and WHO Drug coding fact table."""
    print("Building fact_coding...")
    
    df_meddra = load_all_bronze(bronze_path, 'meddra')
    df_meddra['coding_dictionary'] = 'MedDRA'
    
    df_whodrug = load_all_bronze(bronze_path, 'whodrug')
    df_whodrug['coding_dictionary'] = 'WHODrug'
    
    df_coding = pd.concat([df_meddra, df_whodrug], ignore_index=True)
    
    coding_cols = {
        '_study_id': 'study_id', 'Subject': 'subject_id',
        'Coding Status': 'coding_status', 'Term': 'term',
        'Form': 'form_name', 'coding_dictionary': 'coding_dictionary',
    }
    
    existing_cols = [c for c in coding_cols.keys() if c in df_coding.columns]
    fact_coding = df_coding[existing_cols].copy()
    fact_coding = fact_coding.rename(columns={k: v for k, v in coding_cols.items() if k in existing_cols})
    
    fact_coding['subject_id'] = fact_coding['subject_id'].apply(clean_subject_id)
    fact_coding = fact_coding.dropna(subset=['subject_id'])
    fact_coding['subject_key'] = fact_coding['study_id'] + '_' + fact_coding['subject_id']
    
    save_to_silver(fact_coding, silver_path, 'fact_coding')
    return fact_coding


def build_fact_lab_issues(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build lab issues fact table."""
    print("Building fact_lab_issues...")
    
    df_lab = load_all_bronze(bronze_path, 'missing_lab')
    fact_lab = df_lab.rename(columns={
        '_study_id': 'study_id', 'Country': 'country',
        'Site number': 'site_id', 'Subject': 'subject_id',
    })
    
    cols_to_keep = ['study_id', 'country', 'site_id', 'subject_id'] + \
                   [c for c in fact_lab.columns if not c.startswith('_') and c not in ['study_id', 'country', 'site_id', 'subject_id']]
    fact_lab = fact_lab[[c for c in cols_to_keep if c in fact_lab.columns]].copy()
    
    fact_lab['subject_id'] = fact_lab['subject_id'].apply(clean_subject_id)
    fact_lab['site_id'] = fact_lab['site_id'].apply(clean_site_id)
    fact_lab = fact_lab.dropna(subset=['subject_id'])
    fact_lab['subject_key'] = fact_lab['study_id'] + '_' + fact_lab['subject_id']
    
    save_to_silver(fact_lab, silver_path, 'fact_lab_issues')
    return fact_lab


def build_fact_missing_pages(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build missing pages fact table."""
    print("Building fact_missing_pages...")
    
    df_pages = load_all_bronze(bronze_path, 'missing_pages')
    fact_pages = df_pages.rename(columns={
        '_study_id': 'study_id', 'Study Name': 'study_name',
        'SiteGroupName(CountryName)': 'country', 'SiteNumber': 'site_id',
        'SubjectName': 'subject_id', 'Overall Subject Status': 'subject_status',
    })
    
    cols_to_keep = ['study_id', 'study_name', 'country', 'site_id', 'subject_id', 'subject_status'] + \
                   [c for c in fact_pages.columns if not c.startswith('_') and c not in ['study_id', 'study_name', 'country', 'site_id', 'subject_id', 'subject_status']]
    fact_pages = fact_pages[[c for c in cols_to_keep if c in fact_pages.columns]].copy()
    
    fact_pages['subject_id'] = fact_pages['subject_id'].apply(clean_subject_id)
    fact_pages['site_id'] = fact_pages['site_id'].apply(clean_site_id)
    fact_pages = fact_pages.dropna(subset=['subject_id'])
    fact_pages['subject_key'] = fact_pages['study_id'] + '_' + fact_pages['subject_id']
    
    save_to_silver(fact_pages, silver_path, 'fact_missing_pages')
    return fact_pages


def build_fact_edrr(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build EDRR third-party reconciliation fact table."""
    print("Building fact_edrr...")
    
    df_edrr = load_all_bronze(bronze_path, 'edrr')
    fact_edrr = df_edrr.rename(columns={
        '_study_id': 'study_id', 'Study': 'study_name',
        'Subject': 'subject_id', 'Total Open issue Count per subject': 'open_issues',
    })
    
    cols_to_keep = ['study_id', 'study_name', 'subject_id', 'open_issues'] + \
                   [c for c in fact_edrr.columns if not c.startswith('_') and c not in ['study_id', 'study_name', 'subject_id', 'open_issues']]
    fact_edrr = fact_edrr[[c for c in cols_to_keep if c in fact_edrr.columns]].copy()
    
    fact_edrr['subject_id'] = fact_edrr['subject_id'].apply(clean_subject_id)
    fact_edrr = fact_edrr.dropna(subset=['subject_id'])
    fact_edrr['subject_key'] = fact_edrr['study_id'] + '_' + fact_edrr['subject_id']
    
    save_to_silver(fact_edrr, silver_path, 'fact_edrr')
    return fact_edrr


def build_fact_inactivated(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """Build inactivated forms fact table."""
    print("Building fact_inactivated...")
    
    df_inact = load_all_bronze(bronze_path, 'inactivated')
    fact_inact = df_inact.rename(columns={
        '_study_id': 'study_id', 'Country': 'country',
        'Study Site Number': 'site_id', 'Subject': 'subject_id',
    })
    
    cols_to_keep = ['study_id', 'country', 'site_id', 'subject_id'] + \
                   [c for c in fact_inact.columns if not c.startswith('_') and c not in ['study_id', 'country', 'site_id', 'subject_id']]
    fact_inact = fact_inact[[c for c in cols_to_keep if c in fact_inact.columns]].copy()
    
    fact_inact['subject_id'] = fact_inact['subject_id'].apply(clean_subject_id)
    fact_inact['site_id'] = fact_inact['site_id'].apply(clean_site_id)
    fact_inact = fact_inact.dropna(subset=['subject_id'])
    fact_inact['subject_key'] = fact_inact['study_id'] + '_' + fact_inact['subject_id']
    
    save_to_silver(fact_inact, silver_path, 'fact_inactivated')
    return fact_inact


def build_fact_edc_quality(bronze_path: Path, silver_path: Path) -> pd.DataFrame:
    """
    Build EDC quality metrics fact table with queries, signatures, and page actions.
    
    This table extracts 20 metrics from EDC Metrics files:
    - 8 Query columns: dm_queries, clinical_queries, medical_queries, etc.
    - 6 Signature columns: crfs_signed, crfs_overdue_*, broken_signatures, etc.
    - 6 Page Action columns: crfs_require_sdv, forms_verified, crfs_frozen, etc.
    
    NOTE: The source files have multi-index headers where first 2 rows are header labels.
    Data starts at row index 2.
    """
    print("Building fact_edc_quality...")
    
    all_data = []
    
    # Load EDC files individually to handle header structure
    for pf in (bronze_path / 'edc_metrics').glob("*.parquet"):
        df = pd.read_parquet(pf)
        
        # Skip first 2 rows (header rows) - data starts at row 2
        df_data = df.iloc[2:].copy()
        
        # Extract base identifier columns
        extracted = df_data[['_study_id', 'Subject ID', 'Site ID']].copy()
        extracted = extracted.rename(columns={
            '_study_id': 'study_id',
            'Subject ID': 'subject_id',
            'Site ID': 'site_id'
        })
        
        # Extract and rename the quality metric columns
        for old_col, new_col in EDC_QUALITY_METRICS_MAPPING.items():
            if old_col in df_data.columns:
                # Convert to numeric, coerce errors to NaN
                extracted[new_col] = pd.to_numeric(df_data[old_col], errors='coerce')
        
        all_data.append(extracted)
    
    if not all_data:
        print("  ⚠️ No EDC metrics files found")
        return pd.DataFrame()
    
    # Combine all data
    fact_edc_quality = pd.concat(all_data, ignore_index=True)
    
    # Clean identifiers
    fact_edc_quality['subject_id'] = fact_edc_quality['subject_id'].apply(clean_subject_id)
    fact_edc_quality['site_id'] = fact_edc_quality['site_id'].apply(clean_site_id)
    fact_edc_quality = fact_edc_quality.dropna(subset=['subject_id'])
    
    # Create composite keys
    fact_edc_quality['subject_key'] = fact_edc_quality['study_id'] + '_' + fact_edc_quality['subject_id']
    fact_edc_quality['site_key'] = fact_edc_quality['study_id'] + '_' + fact_edc_quality['site_id'].fillna('Unknown')
    
    # Fill NaN values with 0 for numeric columns
    numeric_cols = list(EDC_QUALITY_METRICS_MAPPING.values())
    for col in numeric_cols:
        if col in fact_edc_quality.columns:
            fact_edc_quality[col] = fact_edc_quality[col].fillna(0).astype(int)
    
    save_to_silver(fact_edc_quality, silver_path, 'fact_edc_quality')
    return fact_edc_quality


# ============================================================================
# MAIN TRANSFORMATION FUNCTION
# ============================================================================

def transform_bronze_to_silver(bronze_path: Path, silver_path: Path) -> dict:
    """
    Execute the full Bronze to Silver transformation.
    
    Args:
        bronze_path: Path to Bronze layer directory
        silver_path: Path to Silver layer directory
    
    Returns:
        Dictionary with transformation statistics
    """
    print("=" * 70)
    print("BRONZE → SILVER TRANSFORMATION")
    print("=" * 70)
    print(f"Bronze Path: {bronze_path}")
    print(f"Silver Path: {silver_path}")
    print()
    
    start_time = datetime.now()
    results = {}
    
    # Build dimensions
    print("\n📦 Building Dimension Tables...")
    results['dim_study'] = len(build_dim_study(bronze_path, silver_path))
    results['dim_site'] = len(build_dim_site(bronze_path, silver_path))
    results['dim_subject'] = len(build_dim_subject(bronze_path, silver_path))
    
    # Build facts
    print("\n📊 Building Fact Tables...")
    results['fact_visits'] = len(build_fact_visits(bronze_path, silver_path))
    results['fact_sae'] = len(build_fact_sae(bronze_path, silver_path))
    results['fact_coding'] = len(build_fact_coding(bronze_path, silver_path))
    results['fact_lab_issues'] = len(build_fact_lab_issues(bronze_path, silver_path))
    results['fact_missing_pages'] = len(build_fact_missing_pages(bronze_path, silver_path))
    results['fact_edrr'] = len(build_fact_edrr(bronze_path, silver_path))
    results['fact_inactivated'] = len(build_fact_inactivated(bronze_path, silver_path))
    results['fact_edc_quality'] = len(build_fact_edc_quality(bronze_path, silver_path))
    
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    # Summary
    print("\n" + "=" * 70)
    print("✅ TRANSFORMATION COMPLETE")
    print("=" * 70)
    print(f"\nDuration: {duration:.1f} seconds")
    print(f"\nTables Created: {len(results)}")
    print(f"Total Rows: {sum(results.values()):,}")
    
    # Save transformation report
    report = {
        'transformation_timestamp': datetime.now().isoformat(),
        'duration_seconds': duration,
        'tables': results,
        'total_rows': sum(results.values()),
        'bronze_path': str(bronze_path),
        'silver_path': str(silver_path),
    }
    
    report_path = silver_path / 'transformation_report.json'
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2)
    print(f"\nReport saved to: {report_path}")
    
    return results


# ============================================================================
# ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    # Default paths
    PROJECT_ROOT = Path(__file__).parent.parent.parent
    BRONZE_PATH = PROJECT_ROOT / "data" / "bronze"
    SILVER_PATH = PROJECT_ROOT / "data" / "silver"
    
    # Run transformation
    transform_bronze_to_silver(BRONZE_PATH, SILVER_PATH)
