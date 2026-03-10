"""
NEST 2.0 — Enhanced Data Loader for Visualization v2.0
Loads Gold, Silver, and Bronze layer parquet files with Streamlit caching.
Supports full drill-down from aggregates to individual records.
"""

import pandas as pd
import streamlit as st
from pathlib import Path
from typing import Optional, List, Dict, Any

# =============================================================================
# PATH CONFIGURATION
# =============================================================================

DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"
GOLD_DIR = DATA_DIR / "gold"
SILVER_DIR = DATA_DIR / "silver"
BRONZE_DIR = DATA_DIR / "bronze"


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def sanitize_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Sanitize a DataFrame for Arrow/Streamlit display by converting mixed-type columns to strings."""
    if df.empty:
        return df
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == 'object':
            # Convert object columns to string to avoid Arrow serialization errors
            df[col] = df[col].astype(str).replace('nan', '').replace('None', '')
    return df


# =============================================================================
# GOLD LAYER LOADERS (Aggregated Metrics)
# =============================================================================

def _normalize_site_id(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize site_id values to consistent 'Site XX' format."""
    if 'site_id' in df.columns:
        # Convert site_id to string and normalize format
        df['site_id'] = df['site_id'].astype(str).apply(
            lambda x: f"Site {x}" if x.isdigit() or (x.replace('.', '').isdigit() and '.' not in x) else x
        )
    return df


@st.cache_data(ttl=3600)
def load_subject_metrics() -> pd.DataFrame:
    """Load Gold subject metrics table (57,997 rows).
    
    Extracts subject_id from subject_key (format: 'Study_XX_Subject YYY').
    Also normalizes column names from '_count' suffix to match page expectations.
    """
    path = GOLD_DIR / "gold_subject_metrics.parquet"
    if not path.exists():
        st.error(f"Subject metrics file not found: {path}")
        return pd.DataFrame()
    
    df = pd.read_parquet(path)
    
    # Extract subject_id from subject_key (format: 'Study_XX_Subject YYY' or 'Study_XX_YYY')
    if 'subject_key' in df.columns and 'subject_id' not in df.columns:
        # First try: Extract 'Subject XXX' pattern
        df['subject_id'] = df['subject_key'].str.extract(r'_?(Subject\s*\d+)', expand=False)
        
        # For rows where that didn't work, extract the last part after underscore
        # and normalize to 'Subject XXX' format
        mask = df['subject_id'].isna()
        if mask.any():
            last_part = df.loc[mask, 'subject_key'].str.split('_').str[-1]
            # If it's just a number, prefix with 'Subject '
            df.loc[mask, 'subject_id'] = last_part.apply(
                lambda x: f"Subject {x}" if str(x).isdigit() else x
            )
    
    # Normalize column names: remove '_count' suffix to match page expectations
    rename_map = {
        'sae_issues_count': 'sae_issues',
        'lab_issues_count': 'lab_issues',
        'missing_pages_count': 'missing_pages',
        'missing_visits_count': 'missing_visits',
        'edrr_issues_count': 'edrr_issues',
        'uncoded_terms_count': 'uncoded_terms'
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    
    # Normalize site_id to consistent format
    df = _normalize_site_id(df)
    
    # Drop duplicate subjects (same study_id, site_id, subject_id) keeping first
    if df.duplicated(subset=['study_id', 'site_id', 'subject_id']).any():
        df = df.drop_duplicates(subset=['study_id', 'site_id', 'subject_id'], keep='first')
    
    return df


@st.cache_data(ttl=3600)
def load_site_metrics() -> pd.DataFrame:
    """Load Gold site metrics table (3,424 rows)."""
    path = GOLD_DIR / "gold_site_metrics.parquet"
    if not path.exists():
        st.error(f"Site metrics file not found: {path}")
        return pd.DataFrame()
    df = pd.read_parquet(path)
    df = _normalize_site_id(df)
    # Drop duplicates that may result from normalization (e.g., '27' and 'Site 27' become same)
    # Keep first occurrence and aggregate numeric columns
    if df.duplicated(subset=['study_id', 'site_id']).any():
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        group_cols = ['study_id', 'site_id']
        agg_dict = {col: 'sum' for col in numeric_cols if col not in group_cols}
        df = df.groupby(group_cols, as_index=False).agg(agg_dict)
    return df


@st.cache_data(ttl=3600)
def load_study_metrics() -> pd.DataFrame:
    """Load Gold study metrics table (23 rows)."""
    path = GOLD_DIR / "gold_study_metrics.parquet"
    if not path.exists():
        st.error(f"Study metrics file not found: {path}")
        return pd.DataFrame()
    return pd.read_parquet(path)


# =============================================================================
# SILVER LAYER LOADERS (Dimension Tables)
# =============================================================================

@st.cache_data(ttl=3600)
def load_dim_study() -> pd.DataFrame:
    """Load Silver dimension: Study master (23 rows)."""
    path = SILVER_DIR / "dim_study.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_dim_site() -> pd.DataFrame:
    """Load Silver dimension: Site hierarchy (3,424 rows)."""
    path = SILVER_DIR / "dim_site.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_dim_subject() -> pd.DataFrame:
    """Load Silver dimension: Subject master (57,997 rows)."""
    path = SILVER_DIR / "dim_subject.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


# =============================================================================
# SILVER LAYER LOADERS (Fact Tables - Individual Records)
# =============================================================================

@st.cache_data(ttl=3600)
def load_fact_sae() -> pd.DataFrame:
    """Load Silver fact: SAE discrepancies (26,870 rows)."""
    path = SILVER_DIR / "fact_sae.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_edc_quality() -> pd.DataFrame:
    """Load Silver fact: EDC quality metrics (57,997 rows)."""
    path = SILVER_DIR / "fact_edc_quality.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_coding() -> pd.DataFrame:
    """Load Silver fact: Coding records - MedDRA + WHODrug (808,581 rows)."""
    path = SILVER_DIR / "fact_coding.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_lab_issues() -> pd.DataFrame:
    """Load Silver fact: Lab issues (20,669 rows)."""
    path = SILVER_DIR / "fact_lab_issues.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_missing_pages() -> pd.DataFrame:
    """Load Silver fact: Missing CRF pages (5,897 rows)."""
    path = SILVER_DIR / "fact_missing_pages.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_visits() -> pd.DataFrame:
    """Load Silver fact: Missing visits (1,595 rows)."""
    path = SILVER_DIR / "fact_visits.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_edrr() -> pd.DataFrame:
    """Load Silver fact: EDRR reconciliation issues (891 rows)."""
    path = SILVER_DIR / "fact_edrr.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


@st.cache_data(ttl=3600)
def load_fact_inactivated() -> pd.DataFrame:
    """Load Silver fact: Inactivated forms (66,829 rows)."""
    path = SILVER_DIR / "fact_inactivated.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


# =============================================================================
# BRONZE LAYER LOADERS (Raw Source Data)
# =============================================================================

@st.cache_data(ttl=3600)
def load_bronze_edc_metrics(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw EDC metrics (58,043 rows total)."""
    bronze_path = BRONZE_DIR / "edc_metrics"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        # Load specific study
        file_path = bronze_path / f"{study_id}_edc_metrics.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        # Load all studies
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_sae_dashboard(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw SAE dashboard data (26,870 rows total)."""
    bronze_path = BRONZE_DIR / "sae_dashboard"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_sae_dashboard.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_visit_tracker(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw visit tracker data (3,102 rows total)."""
    bronze_path = BRONZE_DIR / "visit_tracker"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_visit_tracker.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_missing_lab(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw missing lab data (20,669 rows total)."""
    bronze_path = BRONZE_DIR / "missing_lab"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_missing_lab.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_missing_pages(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw missing pages data (6,116 rows total)."""
    bronze_path = BRONZE_DIR / "missing_pages"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_missing_pages.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_meddra(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw MedDRA coding data (498,393 rows total)."""
    bronze_path = BRONZE_DIR / "meddra"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_meddra.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_whodrug(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw WHODrug coding data (310,188 rows total)."""
    bronze_path = BRONZE_DIR / "whodrug"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_whodrug.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_edrr(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw EDRR data (893 rows total)."""
    bronze_path = BRONZE_DIR / "edrr"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_edrr.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


@st.cache_data(ttl=3600)
def load_bronze_inactivated(study_id: Optional[str] = None) -> pd.DataFrame:
    """Load Bronze: Raw inactivated forms data (66,884 rows total)."""
    bronze_path = BRONZE_DIR / "inactivated"
    if not bronze_path.exists():
        return pd.DataFrame()
    
    if study_id:
        file_path = bronze_path / f"{study_id}_inactivated.parquet"
        if file_path.exists():
            return pd.read_parquet(file_path)
        return pd.DataFrame()
    else:
        dfs = []
        for f in bronze_path.glob("*.parquet"):
            dfs.append(pd.read_parquet(f))
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def aggregate_issue_counts(df: pd.DataFrame) -> Dict[str, int]:
    """Get aggregated issue counts from a subject metrics DataFrame.
    
    Use this when you have a filtered DataFrame and want to sum up issues.
    For global issue counts across all data, use get_issue_counts() instead.
    """
    counts = {}
    issue_cols = ['open_queries', 'signature_issues', 'sae_issues', 
                  'missing_pages', 'missing_visits', 'lab_issues', 
                  'uncoded_terms', 'edrr_issues']
    
    for col in issue_cols:
        if col in df.columns:
            counts[col] = int(df[col].sum())
        else:
            counts[col] = 0
    return counts


def get_dqi_config() -> Dict[str, Any]:
    """Get DQI configuration including weights and thresholds."""
    return {
        'weights': {
            'open_queries': 0.20,
            'signature_issues': 0.20,
            'sae_issues': 0.15,
            'missing_pages': 0.10,
            'missing_visits': 0.10,
            'lab_issues': 0.10,
            'uncoded_terms': 0.10,
            'edrr_issues': 0.05
        },
        'thresholds': {
            'open_queries': 6,
            'signature_issues': 25,
            'sae_issues': 10,
            'missing_pages': 6,
            'missing_visits': 2,
            'lab_issues': 70,
            'uncoded_terms': 5,
            'edrr_issues': 1
        },
        'categories': {
            'Excellent': (90, 100),
            'Good': (75, 89.99),
            'Needs Attention': (50, 74.99),
            'Critical': (0, 49.99)
        }
    }


# =============================================================================
# FILTERED DATA GETTERS (For drill-down navigation)
# =============================================================================

def _extract_id_number(value: str) -> str:
    """Extract just the numeric part from 'Site 13' -> '13' or 'Subject 48' -> '48'."""
    if not value:
        return value
    value = str(value)
    # If it starts with 'Site ' or 'Subject ', extract just the number
    if value.startswith('Site '):
        return value.replace('Site ', '')
    if value.startswith('Subject '):
        return value.replace('Subject ', '')
    return value


def _build_subject_key(study_id: str, subject_id: str) -> str:
    """Build subject_key for Silver layer lookups.
    
    The Gold layer extracts subject_id from subject_key, normalizing to 'Subject X' format.
    To reverse this, we extract the raw number and build possible subject_key formats.
    
    Examples:
        ('Study_14', 'Subject 3') -> 'Study_14_3'
        ('Study_17', 'Subject 48') -> 'Study_17_48'
    """
    raw_subject = _extract_id_number(subject_id)
    return f"{study_id}_{raw_subject}"


def _filter_by_subject(df: pd.DataFrame, study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Helper to filter DataFrame by study, site, subject.
    
    Primary strategy: Use subject_key for matching (most reliable).
    Fallback: Match by individual ID columns with format normalization.
    
    This handles format mismatches between Gold layer ('Site 13', 'Subject 48') and 
    Silver layer ('13', '48', or subject_key like 'Study_14_3').
    """
    if df.empty:
        return pd.DataFrame()
    
    result = df.copy()
    
    # STRATEGY 1: Try subject_key first (most reliable for Silver layer)
    if 'subject_key' in result.columns:
        # Build possible subject_key formats
        raw_subject = _extract_id_number(subject_id)
        subject_key_variants = [
            f"{study_id}_{raw_subject}",  # Study_14_3
            f"{study_id}_Subject {raw_subject}",  # Study_14_Subject 3
            f"{study_id}_{subject_id}",  # Study_14_Subject 3 (if already formatted)
        ]
        
        # Filter by any matching subject_key
        mask = result['subject_key'].isin(subject_key_variants)
        if mask.any():
            return result[mask]
    
    # STRATEGY 2: Fallback to individual column matching
    # Filter by study_id
    if 'study_id' in result.columns:
        result = result[result['study_id'] == study_id]
    
    # Filter by site_id - handle both 'Site 13' and '13' formats
    if 'site_id' in result.columns and len(result) > 0:
        site_id_raw = _extract_id_number(site_id)
        site_id_full = f"Site {site_id_raw}" if not site_id.startswith('Site ') else site_id
        result = result[
            (result['site_id'].astype(str) == site_id) | 
            (result['site_id'].astype(str) == site_id_raw) |
            (result['site_id'].astype(str) == site_id_full)
        ]
    
    # Filter by subject_id - handle both 'Subject 48' and '48' formats
    subject_cols = ['subject_id', 'patient_id', 'subject', 'subject_name']
    for col in subject_cols:
        if col in result.columns and len(result) > 0:
            subject_id_raw = _extract_id_number(subject_id)
            subject_id_full = f"Subject {subject_id_raw}" if not subject_id.startswith('Subject ') else subject_id
            result = result[
                (result[col].astype(str) == subject_id) | 
                (result[col].astype(str) == subject_id_raw) |
                (result[col].astype(str) == subject_id_full)
            ]
            break
    
    return result


def get_subject_record(study_id: str, site_id: str, subject_id: str) -> Dict[str, Any]:
    """Get complete subject record from Gold layer."""
    df = load_subject_metrics()
    if df.empty:
        return {}
    
    result = _filter_by_subject(df, study_id, site_id, subject_id)
    if result.empty:
        return {}
    return result.iloc[0].to_dict()


def get_subject_sae_records(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all SAE records for a subject from Silver layer."""
    df = load_fact_sae()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_lab_issues(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all lab issues for a subject from Silver layer."""
    df = load_fact_lab_issues()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_missing_pages(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all missing pages for a subject from Silver layer."""
    df = load_fact_missing_pages()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_visits(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all visit records for a subject from Silver layer."""
    df = load_fact_visits()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_coding_records(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all coding records for a subject from Silver layer."""
    df = load_fact_coding()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_edrr_records(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all EDRR records for a subject from Silver layer."""
    df = load_fact_edrr()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_inactivated_records(study_id: str, site_id: str, subject_id: str) -> pd.DataFrame:
    """Get all inactivated records for a subject from Silver layer."""
    df = load_fact_inactivated()
    return _filter_by_subject(df, study_id, site_id, subject_id)


def get_subject_edc_quality(study_id: str, site_id: str, subject_id: str) -> Dict[str, Any]:
    """Get EDC quality metrics for a subject from Silver layer."""
    df = load_fact_edc_quality()
    result = _filter_by_subject(df, study_id, site_id, subject_id)
    if result.empty:
        return {}
    return result.iloc[0].to_dict()


# =============================================================================
# SITE-LEVEL FILTERED DATA
# =============================================================================

def get_site_subjects(study_id: str, site_id: str) -> pd.DataFrame:
    """Get all subjects for a site from Gold layer."""
    df = load_subject_metrics()
    if df.empty:
        return pd.DataFrame()
    
    mask = (df['study_id'] == study_id) & (df['site_id'] == site_id)
    return df[mask]


def get_site_sae_records(study_id: str, site_id: str) -> pd.DataFrame:
    """Get all SAE records for a site from Silver layer."""
    df = load_fact_sae()
    if df.empty:
        return pd.DataFrame()
    
    mask = (df['study_id'] == study_id) & (df['site_id'] == site_id)
    return df[mask]


def get_site_lab_issues(study_id: str, site_id: str) -> pd.DataFrame:
    """Get all lab issues for a site from Silver layer."""
    df = load_fact_lab_issues()
    if df.empty:
        return pd.DataFrame()
    
    # Check column names
    study_col = 'study_id' if 'study_id' in df.columns else '_study_id'
    site_col = 'site_id' if 'site_id' in df.columns else 'site_number'
    
    if study_col in df.columns and site_col in df.columns:
        mask = (df[study_col] == study_id) & (df[site_col] == site_id)
        return df[mask]
    return pd.DataFrame()


def get_site_missing_pages(study_id: str, site_id: str) -> pd.DataFrame:
    """Get all missing pages for a site from Silver layer."""
    df = load_fact_missing_pages()
    if df.empty:
        return pd.DataFrame()
    
    study_col = 'study_id' if 'study_id' in df.columns else '_study_id'
    site_col = 'site_id' if 'site_id' in df.columns else 'site_number'
    
    if study_col in df.columns and site_col in df.columns:
        mask = (df[study_col] == study_id) & (df[site_col] == site_id)
        return df[mask]
    return pd.DataFrame()


# =============================================================================
# STUDY-LEVEL FILTERED DATA
# =============================================================================

def get_study_sites(study_id: str) -> pd.DataFrame:
    """Get all sites for a study from Gold layer."""
    df = load_site_metrics()
    if df.empty:
        return pd.DataFrame()
    return df[df['study_id'] == study_id]


def get_study_subjects(study_id: str) -> pd.DataFrame:
    """Get all subjects for a study from Gold layer."""
    df = load_subject_metrics()
    if df.empty:
        return pd.DataFrame()
    return df[df['study_id'] == study_id]


def get_study_sae_records(study_id: str) -> pd.DataFrame:
    """Get all SAE records for a study from Silver layer."""
    df = load_fact_sae()
    if df.empty:
        return pd.DataFrame()
    return df[df['study_id'] == study_id]


def get_study_coding_records(study_id: str) -> pd.DataFrame:
    """Get all coding records for a study from Silver layer."""
    df = load_fact_coding()
    if df.empty:
        return pd.DataFrame()
    
    study_col = 'study_id' if 'study_id' in df.columns else '_study_id'
    if study_col in df.columns:
        return df[df[study_col] == study_id]
    return pd.DataFrame()


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def get_studies_list() -> List[str]:
    """Get list of unique study IDs."""
    df = load_study_metrics()
    if df.empty:
        return []
    return sorted(df['study_id'].unique().tolist())


def get_sites_for_study(study_id: str) -> List[str]:
    """Get list of sites for a given study."""
    df = load_site_metrics()
    if df.empty:
        return []
    sites = df[df['study_id'] == study_id]['site_id'].unique().tolist()
    return sorted(sites)


def get_subjects_for_site(study_id: str, site_id: str) -> List[str]:
    """Get list of subjects for a given study and site."""
    df = load_subject_metrics()
    if df.empty:
        return []
    mask = (df['study_id'] == study_id) & (df['site_id'] == site_id)
    subjects = df[mask]['subject_key'].unique().tolist()
    return sorted(subjects)


def search_subjects(query: str, limit: int = 50) -> pd.DataFrame:
    """Search subjects by subject_key (partial match)."""
    df = load_subject_metrics()
    if df.empty or not query:
        return pd.DataFrame()
    
    mask = df['subject_key'].str.contains(query, case=False, na=False)
    return df[mask].head(limit)


# =============================================================================
# SIGNAL & DQI CONFIGURATION
# =============================================================================

def get_signal_columns() -> List[str]:
    """Get list of signal column names."""
    return [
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


def get_signal_display_names() -> Dict[str, str]:
    """Map signal column names to display names with icons."""
    return {
        'signal_safety_alert': '🔴 Safety Alert',
        'signal_high_open_queries': '🟠 High Open Queries',
        'signal_overdue_signatures': '🟠 Overdue Signatures',
        'signal_visit_compliance_risk': '🟡 Visit Compliance Risk',
        'signal_page_completion_risk': '🟡 Page Completion Risk',
        'signal_lab_data_gap': '🟡 Lab Data Gap',
        'signal_coding_backlog': '🟡 Coding Backlog',
        'signal_edrr_block': '🟡 EDRR Block',
        'signal_dqi_critical': '🔴 DQI Critical',
        'signal_dqi_needs_attention': '🟠 DQI Needs Attention'
    }


def get_signal_colors() -> Dict[str, str]:
    """Map signal column names to colors."""
    return {
        'signal_safety_alert': '#dc3545',
        'signal_high_open_queries': '#fd7e14',
        'signal_overdue_signatures': '#fd7e14',
        'signal_visit_compliance_risk': '#ffc107',
        'signal_page_completion_risk': '#ffc107',
        'signal_lab_data_gap': '#ffc107',
        'signal_coding_backlog': '#ffc107',
        'signal_edrr_block': '#ffc107',
        'signal_dqi_critical': '#dc3545',
        'signal_dqi_needs_attention': '#fd7e14'
    }


def get_dqi_components() -> List[str]:
    """Get list of DQI component columns for radar chart."""
    return [
        'open_queries',
        'signature_issues',
        'sae_issues_count',
        'missing_pages_count',
        'missing_visits_count',
        'lab_issues_count',
        'uncoded_terms_count',
        'edrr_issues_count'
    ]


def get_dqi_component_names() -> Dict[str, str]:
    """Map DQI component columns to display names."""
    return {
        'open_queries': 'Open Queries',
        'signature_issues': 'Signature Issues',
        'sae_issues_count': 'SAE Issues',
        'missing_pages_count': 'Missing Pages',
        'missing_visits_count': 'Missing Visits',
        'lab_issues_count': 'Lab Issues',
        'uncoded_terms_count': 'Uncoded Terms',
        'edrr_issues_count': 'EDRR Issues'
    }


def get_dqi_category_colors() -> Dict[str, str]:
    """Map DQI categories to colors."""
    return {
        'Excellent': '#28a745',
        'Good': '#17a2b8',
        'Needs Attention': '#ffc107',
        'Critical': '#dc3545'
    }


# =============================================================================
# ISSUE COUNTS (For Quick Access Cards)
# =============================================================================

@st.cache_data(ttl=3600)
def get_issue_counts() -> Dict[str, int]:
    """Get total counts for all issue types."""
    return {
        'sae_records': len(load_fact_sae()),
        'lab_issues': len(load_fact_lab_issues()),
        'missing_pages': len(load_fact_missing_pages()),
        'missing_visits': len(load_fact_visits()),
        'coding_records': len(load_fact_coding()),
        'edrr_issues': len(load_fact_edrr()),
        'inactivated': len(load_fact_inactivated())
    }


@st.cache_data(ttl=3600)
def get_layer_summary() -> Dict[str, Any]:
    """Get summary statistics for all data layers."""
    return {
        'gold': {
            'subjects': len(load_subject_metrics()),
            'sites': len(load_site_metrics()),
            'studies': len(load_study_metrics())
        },
        'silver': {
            'dim_study': len(load_dim_study()),
            'dim_site': len(load_dim_site()),
            'dim_subject': len(load_dim_subject()),
            'fact_sae': len(load_fact_sae()),
            'fact_edc_quality': len(load_fact_edc_quality()),
            'fact_coding': len(load_fact_coding()),
            'fact_lab_issues': len(load_fact_lab_issues()),
            'fact_missing_pages': len(load_fact_missing_pages()),
            'fact_visits': len(load_fact_visits()),
            'fact_edrr': len(load_fact_edrr()),
            'fact_inactivated': len(load_fact_inactivated())
        }
    }


# =============================================================================
# TEST FUNCTION
# =============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("NEST 2.0 — Data Loader Test")
    print("=" * 60)
    
    print(f"\n📁 Data Directories:")
    print(f"   Gold:   {GOLD_DIR} (exists: {GOLD_DIR.exists()})")
    print(f"   Silver: {SILVER_DIR} (exists: {SILVER_DIR.exists()})")
    print(f"   Bronze: {BRONZE_DIR} (exists: {BRONZE_DIR.exists()})")
    
    print("\n📊 Gold Layer:")
    subjects = pd.read_parquet(GOLD_DIR / "gold_subject_metrics.parquet")
    sites = pd.read_parquet(GOLD_DIR / "gold_site_metrics.parquet")
    studies = pd.read_parquet(GOLD_DIR / "gold_study_metrics.parquet")
    print(f"   Subjects: {len(subjects):,} rows")
    print(f"   Sites:    {len(sites):,} rows")
    print(f"   Studies:  {len(studies):,} rows")
    
    print("\n📊 Silver Layer:")
    for table in ['dim_study', 'dim_site', 'dim_subject', 'fact_sae', 
                  'fact_edc_quality', 'fact_coding', 'fact_lab_issues',
                  'fact_missing_pages', 'fact_visits', 'fact_edrr', 'fact_inactivated']:
        path = SILVER_DIR / f"{table}.parquet"
        if path.exists():
            df = pd.read_parquet(path)
            print(f"   {table}: {len(df):,} rows, {len(df.columns)} cols")
    
    print("\n📊 Bronze Layer:")
    for folder in ['edc_metrics', 'sae_dashboard', 'visit_tracker', 'missing_lab',
                   'missing_pages', 'meddra', 'whodrug', 'edrr', 'inactivated']:
        path = BRONZE_DIR / folder
        if path.exists():
            files = list(path.glob("*.parquet"))
            total = sum(len(pd.read_parquet(f)) for f in files)
            print(f"   {folder}: {len(files)} files, {total:,} rows total")
    
    print("\n✅ Data loader test complete!")
    print(f"Study metrics: {len(studies):,} rows, {len(studies.columns)} cols")
    
    print("\nStudies:", get_studies_list()[:5], "...")
    print("Signal columns:", get_signal_columns()[:3], "...")
