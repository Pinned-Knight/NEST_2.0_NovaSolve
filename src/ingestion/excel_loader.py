# =============================================================================
# NEST 2.0 - Excel Loader Module
# =============================================================================
# Purpose: Load Excel files from source studies, validate against expected
#          schemas, and save to Bronze layer as Parquet files.
#
# Key Functions:
#   - load_excel_file(): Generic Excel loader with header handling
#   - load_edc_metrics(): Specialized loader for multi-header EDC files
#   - load_sae_dashboard(): Load both DM and Safety sheets
#   - add_metadata_columns(): Add StudyID, SourceFile, Timestamp
#   - validate_dataframe(): Validate against expected schema
#   - save_to_bronze(): Save as Parquet in Bronze layer
#   - ingest_study(): Complete ingestion for one study
#   - ingest_all_studies(): Batch ingestion for all studies
#
# Author: NEST 2.0 Implementation Team
# Created: 2026-01-26
# =============================================================================

import os
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple
from datetime import datetime
import logging
import yaml

# =============================================================================
# LOGGING SETUP
# =============================================================================

# Configure logging for the ingestion process
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# CONSTANTS
# =============================================================================

# Path to Bronze layer for storing raw Parquet files
BRONZE_PATH = Path("data/bronze")

# Path to schema definitions
SCHEMA_CONFIG_PATH = Path("config/schema_definitions.yaml")

# Sheet configurations for each file type
# Specifies which sheets to load and how to handle headers
SHEET_CONFIG = {
    'edc_metrics': {
        'sheets': ['Subject Level Metrics'],  # Primary sheet for subject-level data
        'header_rows': [0, 1],  # Multi-row header
        'flatten_header': True
    },
    'visit_tracker': {
        'sheets': ['Missing Visits'],
        'header_rows': 0,
        'flatten_header': False
    },
    'missing_lab': {
        'sheets': None,  # Use first sheet (name varies)
        'header_rows': 0,
        'flatten_header': False
    },
    'sae_dashboard': {
        'sheets': ['SAE Dashboard_DM', 'SAE Dashboard_Safety'],
        'header_rows': 0,
        'flatten_header': False,
        'combine_sheets': True,  # Combine into single DataFrame with source column
        'sheet_column': 'source_sheet'
    },
    'inactivated': {
        'sheets': None,  # Use first sheet
        'header_rows': 0,
        'flatten_header': False
    },
    'missing_pages': {
        'sheets': None,  # Use first sheet
        'header_rows': 0,
        'flatten_header': False
    },
    'edrr': {
        'sheets': None,  # Use first sheet (often 'OpenIssuesSummary')
        'header_rows': 0,
        'flatten_header': False
    },
    'meddra': {
        'sheets': None,  # Use first sheet
        'header_rows': 0,
        'flatten_header': False
    },
    'whodrug': {
        'sheets': None,  # Use first sheet
        'header_rows': 0,
        'flatten_header': False
    }
}


# =============================================================================
# SCHEMA LOADING
# =============================================================================

def load_schema_definitions() -> Dict:
    """
    Load schema definitions from YAML configuration file.
    
    Returns:
        Dictionary of schema definitions by file type
    """
    if SCHEMA_CONFIG_PATH.exists():
        with open(SCHEMA_CONFIG_PATH, 'r') as f:
            return yaml.safe_load(f)
    else:
        logger.warning(f"Schema config not found at {SCHEMA_CONFIG_PATH}, validation disabled")
        return {}


# =============================================================================
# HEADER FLATTENING
# =============================================================================

def flatten_multiindex_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Flatten a MultiIndex column structure into single-level columns.
    
    For EDC Metrics files with 2-row headers like:
        ('Input files', 'Missing Visits')
    This becomes:
        'Input files_Missing Visits'
    
    Args:
        df: DataFrame with MultiIndex columns
    
    Returns:
        DataFrame with flattened column names
    """
    if isinstance(df.columns, pd.MultiIndex):
        # Combine levels with underscore, removing 'Unnamed' placeholders
        new_columns = []
        for col in df.columns:
            parts = []
            for part in col:
                # Skip unnamed columns (level fillers)
                if not str(part).startswith('Unnamed:'):
                    parts.append(str(part).strip())
            # Join non-empty parts
            new_col = '_'.join(parts) if parts else str(col)
            new_columns.append(new_col)
        df.columns = new_columns
    
    return df


# =============================================================================
# METADATA HANDLING
# =============================================================================

def add_metadata_columns(
    df: pd.DataFrame,
    study_id: str,
    source_file: str,
    file_type: str,
    source_sheet: Optional[str] = None
) -> pd.DataFrame:
    """
    Add metadata columns to track data lineage.
    
    Args:
        df: Input DataFrame
        study_id: Normalized study identifier (e.g., 'Study_1')
        source_file: Original filename
        file_type: Type of file (e.g., 'edc_metrics')
        source_sheet: Sheet name if applicable
    
    Returns:
        DataFrame with added metadata columns
    """
    df = df.copy()
    
    # Add metadata columns at the beginning
    df.insert(0, '_study_id', study_id)
    df.insert(1, '_source_file', source_file)
    df.insert(2, '_file_type', file_type)
    df.insert(3, '_ingestion_timestamp', datetime.now().isoformat())
    
    if source_sheet:
        df.insert(4, '_source_sheet', source_sheet)
    
    return df


# =============================================================================
# EXCEL LOADING FUNCTIONS
# =============================================================================

def load_excel_file(
    file_path: Union[str, Path],
    file_type: str,
    study_id: str
) -> Dict[str, pd.DataFrame]:
    """
    Load an Excel file based on its type configuration.
    
    This is the main entry point for loading any of the 9 file types.
    It handles sheet selection, header parsing, and metadata addition.
    
    Args:
        file_path: Path to the Excel file
        file_type: Type of file (key from SHEET_CONFIG)
        study_id: Normalized study ID
    
    Returns:
        Dictionary mapping sheet names to DataFrames
        For single-sheet files, key is the file_type
        For multi-sheet files (like SAE), each sheet is a key
    
    Example:
        >>> dfs = load_excel_file("study1_edc.xlsx", "edc_metrics", "Study_1")
        >>> print(dfs.keys())
        dict_keys(['edc_metrics'])
    """
    file_path = Path(file_path)
    
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    config = SHEET_CONFIG.get(file_type)
    if not config:
        raise ValueError(f"Unknown file type: {file_type}")
    
    result = {}
    
    try:
        # Get Excel file handle to inspect sheets
        xl = pd.ExcelFile(file_path)
        available_sheets = xl.sheet_names
        
        # Determine which sheets to load
        sheets_to_load = config['sheets']
        if sheets_to_load is None:
            # Use first available sheet
            sheets_to_load = [available_sheets[0]]
        
        # Load each sheet
        loaded_dfs = []
        for sheet_name in sheets_to_load:
            # Skip if sheet doesn't exist (handle variations)
            if sheet_name not in available_sheets:
                # Try to find a similar sheet name
                matching = [s for s in available_sheets if sheet_name.lower() in s.lower()]
                if matching:
                    sheet_name = matching[0]
                else:
                    logger.warning(f"Sheet '{sheet_name}' not found in {file_path.name}, available: {available_sheets}")
                    continue
            
            # Load with appropriate header configuration
            header_rows = config['header_rows']
            df = pd.read_excel(
                file_path,
                sheet_name=sheet_name,
                header=header_rows if isinstance(header_rows, list) else header_rows
            )
            
            # Flatten multi-index columns if needed
            if config.get('flatten_header', False):
                df = flatten_multiindex_columns(df)
            
            # Clean column names (remove extra whitespace)
            df.columns = [str(c).strip() for c in df.columns]
            
            # Add metadata
            df = add_metadata_columns(
                df=df,
                study_id=study_id,
                source_file=file_path.name,
                file_type=file_type,
                source_sheet=sheet_name if len(sheets_to_load) > 1 else None
            )
            
            # Store result
            if config.get('combine_sheets', False):
                # Add sheet identifier column for combined files
                df[config.get('sheet_column', 'source_sheet')] = sheet_name
                loaded_dfs.append(df)
            else:
                result[f"{file_type}_{sheet_name}" if len(sheets_to_load) > 1 else file_type] = df
        
        # Combine sheets if configured
        if config.get('combine_sheets', False) and loaded_dfs:
            combined = pd.concat(loaded_dfs, ignore_index=True)
            result[file_type] = combined
        
        logger.info(f"Loaded {file_type} from {file_path.name}: {sum(len(df) for df in result.values())} rows")
        
    except Exception as e:
        logger.error(f"Error loading {file_path.name}: {str(e)}")
        raise
    
    return result


# =============================================================================
# VALIDATION
# =============================================================================

def validate_dataframe(
    df: pd.DataFrame,
    file_type: str,
    schema_definitions: Optional[Dict] = None
) -> Tuple[bool, List[str]]:
    """
    Validate a DataFrame against expected schema.
    
    Args:
        df: DataFrame to validate
        file_type: Type of file for schema lookup
        schema_definitions: Optional pre-loaded schema definitions
    
    Returns:
        Tuple of (is_valid, list of warning messages)
    """
    warnings = []
    
    if schema_definitions is None:
        schema_definitions = load_schema_definitions()
    
    if not schema_definitions or file_type not in schema_definitions:
        return True, ["No schema defined for validation"]
    
    expected = schema_definitions[file_type]
    expected_columns = expected.get('required_columns', [])
    
    # Check for required columns
    actual_columns = set(df.columns)
    # Skip metadata columns in validation
    actual_columns = {c for c in actual_columns if not c.startswith('_')}
    
    for col in expected_columns:
        if col not in actual_columns:
            # Try partial match
            matches = [c for c in actual_columns if col.lower() in c.lower()]
            if matches:
                warnings.append(f"Column '{col}' not found exactly, possible match: {matches[0]}")
            else:
                warnings.append(f"Required column '{col}' not found")
    
    # Check for empty DataFrame
    if len(df) == 0:
        warnings.append("DataFrame is empty")
    
    is_valid = len([w for w in warnings if 'not found' in w and 'possible match' not in w]) == 0
    
    return is_valid, warnings


# =============================================================================
# PARQUET STORAGE
# =============================================================================

def convert_mixed_columns_to_string(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert columns with mixed types to string to avoid Parquet conversion errors.
    
    This is necessary because Parquet requires homogeneous column types,
    but Excel data often has mixed types (e.g., numbers and text in same column).
    
    Args:
        df: Input DataFrame
    
    Returns:
        DataFrame with mixed-type columns converted to string
    """
    df = df.copy()
    
    for col in df.columns:
        # Skip metadata columns
        if col.startswith('_'):
            continue
        
        # Check if column has mixed types
        col_types = df[col].apply(type).unique()
        # Filter out NoneType
        col_types = [t for t in col_types if t != type(None)]
        
        if len(col_types) > 1:
            # Mixed types detected - convert to string
            df[col] = df[col].astype(str).replace('None', '').replace('nan', '')
        elif df[col].dtype == 'object':
            # Object columns may have mixed types not detected above
            try:
                # Try to infer better dtype
                df[col] = pd.to_numeric(df[col], errors='ignore')
            except:
                pass
    
    return df


def save_to_bronze(
    df: pd.DataFrame,
    study_id: str,
    file_type: str,
    sheet_suffix: Optional[str] = None,
    bronze_path: Optional[Path] = None
) -> Path:
    """
    Save a DataFrame to the Bronze layer as a Parquet file.
    
    File naming convention:
        {study_id}_{file_type}[_{sheet_suffix}].parquet
    
    Directory structure:
        data/bronze/{file_type}/{study_id}_{file_type}.parquet
    
    Args:
        df: DataFrame to save
        study_id: Normalized study ID
        file_type: Type of file
        sheet_suffix: Optional suffix for multi-sheet files
        bronze_path: Override default bronze path
    
    Returns:
        Path to the saved Parquet file
    """
    if bronze_path is None:
        bronze_path = BRONZE_PATH
    
    bronze_path = Path(bronze_path)
    
    # Create directory structure: bronze/{file_type}/
    output_dir = bronze_path / file_type
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate filename
    filename = f"{study_id}_{file_type}"
    if sheet_suffix:
        filename += f"_{sheet_suffix}"
    filename += ".parquet"
    
    output_path = output_dir / filename
    
    # Convert mixed-type columns to string for Parquet compatibility
    df = convert_mixed_columns_to_string(df)
    
    # Save as Parquet
    df.to_parquet(output_path, index=False, engine='pyarrow')
    
    logger.info(f"Saved to Bronze: {output_path} ({len(df)} rows)")
    
    return output_path


# =============================================================================
# STUDY-LEVEL INGESTION
# =============================================================================

def ingest_study(
    study_files: Dict,
    study_id: str,
    bronze_path: Optional[Path] = None,
    validate: bool = True,
    skip_existing: bool = True
) -> Dict:
    """
    Ingest all files for a single study into the Bronze layer.
    
    Args:
        study_files: Dictionary from discover_study_files() containing file info
        study_id: Normalized study ID
        bronze_path: Override default bronze path
        validate: Whether to validate against schema
        skip_existing: If True, skip files that already exist in Bronze
    
    Returns:
        Dictionary containing:
            - study_id: Study identifier
            - files_processed: Number of files processed
            - files_failed: Number of files that failed
            - files_skipped: Number of files skipped (already exist)
            - details: Per-file results
            - total_rows: Total rows ingested
    """
    if bronze_path is None:
        bronze_path = BRONZE_PATH
    
    result = {
        'study_id': study_id,
        'files_processed': 0,
        'files_failed': 0,
        'files_skipped': 0,
        'details': {},
        'total_rows': 0,
        'ingestion_timestamp': datetime.now().isoformat()
    }
    
    schema_definitions = load_schema_definitions() if validate else None
    
    # Process each file type
    for file_type, file_info in study_files.get('files', {}).items():
        file_path = file_info['path']
        
        # Check if already exists
        expected_output = Path(bronze_path) / file_type / f"{study_id}_{file_type}.parquet"
        if skip_existing and expected_output.exists():
            result['files_skipped'] += 1
            result['details'][file_type] = {
                'source_file': file_info['filename'],
                'status': 'skipped',
                'reason': 'Already exists in Bronze'
            }
            continue
        
        try:
            # Load the Excel file
            dfs = load_excel_file(file_path, file_type, study_id)
            
            file_result = {
                'source_file': file_info['filename'],
                'sheets_loaded': [],
                'rows': 0,
                'output_files': [],
                'validation_warnings': [],
                'status': 'success'
            }
            
            # Save each resulting DataFrame
            for key, df in dfs.items():
                # Validate if enabled
                if validate:
                    is_valid, warnings = validate_dataframe(df, file_type, schema_definitions)
                    file_result['validation_warnings'].extend(warnings)
                
                # Determine sheet suffix for multi-sheet files
                sheet_suffix = None
                if key != file_type:
                    sheet_suffix = key.replace(f"{file_type}_", "")
                
                # Save to Bronze
                output_path = save_to_bronze(
                    df=df,
                    study_id=study_id,
                    file_type=file_type,
                    sheet_suffix=sheet_suffix,
                    bronze_path=bronze_path
                )
                
                file_result['sheets_loaded'].append(key)
                file_result['rows'] += len(df)
                file_result['output_files'].append(str(output_path))
            
            result['details'][file_type] = file_result
            result['files_processed'] += 1
            result['total_rows'] += file_result['rows']
            
        except Exception as e:
            logger.error(f"Failed to process {file_type} for {study_id}: {str(e)}")
            result['details'][file_type] = {
                'source_file': file_info.get('filename', 'unknown'),
                'status': 'failed',
                'error': str(e)
            }
            result['files_failed'] += 1
    
    return result


# =============================================================================
# BATCH INGESTION
# =============================================================================

def ingest_all_studies(
    inventory: Dict,
    bronze_path: Optional[Path] = None,
    validate: bool = True,
    skip_existing: bool = True
) -> Dict:
    """
    Ingest all studies from a discovery inventory into Bronze layer.
    
    Args:
        inventory: Result from discover_all_studies()
        bronze_path: Override default bronze path
        validate: Whether to validate against schema
        skip_existing: If True, skip files that already exist in Bronze
    
    Returns:
        Dictionary containing:
            - ingestion_timestamp: When ingestion started
            - total_studies: Number of studies processed
            - total_files: Total files processed
            - total_rows: Total rows ingested
            - failed_studies: List of studies with failures
            - study_results: Per-study results
    """
    result = {
        'ingestion_timestamp': datetime.now().isoformat(),
        'total_studies': 0,
        'total_files': 0,
        'total_skipped': 0,
        'total_rows': 0,
        'failed_studies': [],
        'study_results': {}
    }
    
    total_studies = len(inventory.get('studies', {}))
    
    # Process each study
    for idx, (study_id, study_info) in enumerate(inventory.get('studies', {}).items(), 1):
        logger.info(f"Ingesting {study_id} ({idx}/{total_studies})...")
        
        study_result = ingest_study(
            study_files=study_info,
            study_id=study_id,
            bronze_path=bronze_path,
            validate=validate,
            skip_existing=skip_existing
        )
        
        result['study_results'][study_id] = study_result
        result['total_studies'] += 1
        result['total_files'] += study_result['files_processed']
        result['total_skipped'] += study_result.get('files_skipped', 0)
        result['total_rows'] += study_result['total_rows']
        
        if study_result['files_failed'] > 0:
            result['failed_studies'].append(study_id)
    
    logger.info(f"Ingestion complete: {result['total_studies']} studies, {result['total_files']} files, {result['total_rows']} rows, {result['total_skipped']} skipped")
    
    return result


# =============================================================================
# MAIN EXECUTION (for testing)
# =============================================================================

if __name__ == "__main__":
    from file_discovery import discover_all_studies, generate_discovery_report
    
    print("Running data ingestion pipeline...")
    
    try:
        # Step 1: Discover all files
        print("\n[Step 1] Discovering files...")
        inventory = discover_all_studies()
        print(generate_discovery_report(inventory))
        
        # Step 2: Ingest to Bronze
        print("\n[Step 2] Ingesting to Bronze layer...")
        ingestion_result = ingest_all_studies(inventory, validate=True)
        
        # Print summary
        print("\n" + "=" * 70)
        print("INGESTION SUMMARY")
        print("=" * 70)
        print(f"Studies Processed: {ingestion_result['total_studies']}")
        print(f"Files Processed: {ingestion_result['total_files']}")
        print(f"Total Rows: {ingestion_result['total_rows']}")
        print(f"Failed Studies: {len(ingestion_result['failed_studies'])}")
        
        if ingestion_result['failed_studies']:
            print(f"\nStudies with failures: {ingestion_result['failed_studies']}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
