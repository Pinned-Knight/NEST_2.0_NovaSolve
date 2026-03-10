# =============================================================================
# NEST 2.0 - File Discovery Module
# =============================================================================
# Purpose: Scan and catalog all study files across the data directory.
#          Identifies file types using pattern matching and creates an
#          inventory of available data files for each study.
#
# Key Functions:
#   - discover_study_folders(): Find all study folders
#   - identify_file_type(): Determine file type from filename
#   - discover_study_files(): Catalog files for one study
#   - discover_all_studies(): Complete inventory across all studies
#   - generate_discovery_report(): Summary report of discovered files
#
# Author: NEST 2.0 Implementation Team
# Created: 2026-01-26
# =============================================================================

import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime

# =============================================================================
# CONSTANTS
# =============================================================================

# Base path to the data directory (relative to project root)
BASE_DATA_PATH = Path("Data for problem Statement 1/NEST 2.0 Data files_Anonymized/QC Anonymized Study Files")

# Regex patterns to identify each of the 9 file types
# These patterns are case-insensitive and match against filenames
# Updated to handle naming variations found across studies
FILE_TYPE_PATTERNS = {
    'edc_metrics': r'(?i)(cpid.*metrics|edc.*metrics|cpid.*edc)',
    'visit_tracker': r'(?i)(visit.*(?:projection|tracker)|missing.*visit)',
    'missing_lab': r'(?i)(missing.*lab|missing.*ranges|lab.*missing|missing.*lnr|lnr.*missing)',
    'sae_dashboard': r'(?i)(sae|esae).*(dashboard|report|updated)|dashboard.*(sae|safety)',
    'inactivated': r'(?i)inactivat(?:ed|ion).*(?:forms?|folders?|records?|pages?|report)?|inactivat',
    'missing_pages': r'(?i)missing.*pages?|pages?.*report|missing.*page.*report',
    'edrr': r'(?i)edrr|compiled.*edrr',
    'meddra': r'(?i)meddra|medra|coding.*meddra',
    'whodrug': r'(?i)who.*d|whodd|whodrug|coding.*who'
}

# Expected number of file types per study
EXPECTED_FILE_TYPES = 9


# =============================================================================
# FILE TYPE IDENTIFICATION
# =============================================================================

def identify_file_type(filename: str) -> Optional[str]:
    """
    Identify the file type based on filename pattern matching.
    
    Args:
        filename: Name of the Excel file (without path)
    
    Returns:
        File type string (e.g., 'edc_metrics', 'visit_tracker') or None if unknown
    
    Example:
        >>> identify_file_type("Study 1_CPID_EDC_Metrics_URSV2.0_14 NOV 2025_updated.xlsx")
        'edc_metrics'
    """
    # Only process Excel files
    if not filename.endswith(('.xlsx', '.xls')):
        return None
    
    # Try each pattern to find a match
    for file_type, pattern in FILE_TYPE_PATTERNS.items():
        if re.search(pattern, filename):
            return file_type
    
    # No pattern matched
    return None


def extract_study_id(folder_name: str) -> Optional[str]:
    """
    Extract the study ID from a folder name.
    
    Args:
        folder_name: Name of the study folder
    
    Returns:
        Normalized study ID (e.g., 'Study_1', 'Study_10') or None
    
    Example:
        >>> extract_study_id("Study 1_CPID_Input Files - Anonymization")
        'Study_1'
    """
    # Pattern to match "Study X" or "STUDY X" where X is a number
    match = re.search(r'(?i)study\s*(\d+)', folder_name)
    if match:
        study_num = match.group(1)
        return f"Study_{study_num}"
    return None


# =============================================================================
# STUDY FOLDER DISCOVERY
# =============================================================================

def discover_study_folders(base_path: Optional[Path] = None) -> List[Dict]:
    """
    Discover all study folders in the data directory.
    
    Args:
        base_path: Path to the data directory. Defaults to BASE_DATA_PATH.
    
    Returns:
        List of dictionaries containing:
            - folder_name: Original folder name
            - folder_path: Full path to the folder
            - study_id: Normalized study ID
    
    Example:
        >>> folders = discover_study_folders()
        >>> print(folders[0])
        {'folder_name': 'Study 1_CPID_Input Files...', 'study_id': 'Study_1', ...}
    """
    if base_path is None:
        base_path = BASE_DATA_PATH
    
    # Ensure base_path is a Path object
    base_path = Path(base_path)
    
    if not base_path.exists():
        raise FileNotFoundError(f"Data directory not found: {base_path}")
    
    study_folders = []
    
    # Iterate through all items in the directory
    for item in sorted(base_path.iterdir()):
        if item.is_dir():
            study_id = extract_study_id(item.name)
            if study_id:
                study_folders.append({
                    'folder_name': item.name,
                    'folder_path': item,
                    'study_id': study_id
                })
    
    return study_folders


# =============================================================================
# FILE DISCOVERY PER STUDY
# =============================================================================

def discover_study_files(study_folder: Path, study_id: str) -> Dict:
    """
    Catalog all Excel files for a single study.
    
    Args:
        study_folder: Path to the study folder
        study_id: Normalized study ID
    
    Returns:
        Dictionary containing:
            - study_id: Normalized study ID
            - folder_path: Path to the study folder
            - files: Dict mapping file_type -> file info
            - missing_types: List of expected but missing file types
            - unknown_files: List of files that couldn't be categorized
            - total_files: Total number of Excel files found
    
    Example:
        >>> result = discover_study_files(Path("..."), "Study_1")
        >>> print(result['files']['edc_metrics']['filename'])
        'Study 1_CPID_EDC_Metrics_URSV2.0_14 NOV 2025_updated.xlsx'
    """
    result = {
        'study_id': study_id,
        'folder_path': str(study_folder),
        'files': {},
        'missing_types': [],
        'unknown_files': [],
        'total_files': 0
    }
    
    # Find all Excel files in the folder
    excel_files = list(study_folder.glob("*.xlsx")) + list(study_folder.glob("*.xls"))
    result['total_files'] = len(excel_files)
    
    # Categorize each file
    for file_path in excel_files:
        file_type = identify_file_type(file_path.name)
        
        if file_type:
            # Check for duplicates (shouldn't happen, but log if it does)
            if file_type in result['files']:
                # Keep the first one, log the duplicate
                result['unknown_files'].append({
                    'filename': file_path.name,
                    'path': str(file_path),
                    'reason': f'Duplicate {file_type}'
                })
            else:
                result['files'][file_type] = {
                    'filename': file_path.name,
                    'path': str(file_path),
                    'file_size_kb': round(file_path.stat().st_size / 1024, 2)
                }
        else:
            result['unknown_files'].append({
                'filename': file_path.name,
                'path': str(file_path),
                'reason': 'No matching pattern'
            })
    
    # Identify missing file types
    expected_types = set(FILE_TYPE_PATTERNS.keys())
    found_types = set(result['files'].keys())
    result['missing_types'] = list(expected_types - found_types)
    
    return result


# =============================================================================
# FULL DISCOVERY ACROSS ALL STUDIES
# =============================================================================

def discover_all_studies(base_path: Optional[Path] = None) -> Dict:
    """
    Perform complete discovery across all studies.
    
    Args:
        base_path: Path to the data directory. Defaults to BASE_DATA_PATH.
    
    Returns:
        Dictionary containing:
            - discovery_timestamp: When discovery was run
            - base_path: Path that was scanned
            - total_studies: Number of studies found
            - total_files: Total Excel files across all studies
            - studies: Dict mapping study_id -> study file info
            - summary: Aggregated statistics
    
    Example:
        >>> inventory = discover_all_studies()
        >>> print(f"Found {inventory['total_studies']} studies")
        Found 25 studies
    """
    if base_path is None:
        base_path = BASE_DATA_PATH
    
    base_path = Path(base_path)
    
    # Initialize result structure
    inventory = {
        'discovery_timestamp': datetime.now().isoformat(),
        'base_path': str(base_path),
        'total_studies': 0,
        'total_files': 0,
        'studies': {},
        'summary': {
            'complete_studies': 0,  # Studies with all 9 file types
            'incomplete_studies': 0,
            'files_by_type': {ft: 0 for ft in FILE_TYPE_PATTERNS.keys()},
            'missing_by_type': {ft: [] for ft in FILE_TYPE_PATTERNS.keys()}
        }
    }
    
    # Discover all study folders
    study_folders = discover_study_folders(base_path)
    inventory['total_studies'] = len(study_folders)
    
    # Process each study
    for folder_info in study_folders:
        study_id = folder_info['study_id']
        folder_path = folder_info['folder_path']
        
        # Discover files for this study
        study_result = discover_study_files(folder_path, study_id)
        inventory['studies'][study_id] = study_result
        inventory['total_files'] += study_result['total_files']
        
        # Update summary statistics
        if len(study_result['missing_types']) == 0:
            inventory['summary']['complete_studies'] += 1
        else:
            inventory['summary']['incomplete_studies'] += 1
            # Track which types are missing from which studies
            for missing_type in study_result['missing_types']:
                inventory['summary']['missing_by_type'][missing_type].append(study_id)
        
        # Count files by type
        for file_type in study_result['files'].keys():
            inventory['summary']['files_by_type'][file_type] += 1
    
    return inventory


# =============================================================================
# REPORTING
# =============================================================================

def generate_discovery_report(inventory: Dict) -> str:
    """
    Generate a human-readable report from the discovery inventory.
    
    Args:
        inventory: Result from discover_all_studies()
    
    Returns:
        Formatted string report
    """
    lines = [
        "=" * 70,
        "NEST 2.0 - Data Discovery Report",
        "=" * 70,
        f"Discovery Time: {inventory['discovery_timestamp']}",
        f"Data Path: {inventory['base_path']}",
        "",
        "SUMMARY",
        "-" * 70,
        f"Total Studies Found: {inventory['total_studies']}",
        f"Total Excel Files: {inventory['total_files']}",
        f"Complete Studies (9/9 files): {inventory['summary']['complete_studies']}",
        f"Incomplete Studies: {inventory['summary']['incomplete_studies']}",
        "",
        "FILES BY TYPE",
        "-" * 70,
    ]
    
    # File type counts
    for file_type, count in inventory['summary']['files_by_type'].items():
        status = "✓" if count == inventory['total_studies'] else f"({inventory['total_studies'] - count} missing)"
        lines.append(f"  {file_type:20s}: {count:3d} / {inventory['total_studies']} {status}")
    
    # Missing files detail
    lines.extend([
        "",
        "MISSING FILES DETAIL",
        "-" * 70,
    ])
    
    has_missing = False
    for file_type, missing_studies in inventory['summary']['missing_by_type'].items():
        if missing_studies:
            has_missing = True
            lines.append(f"  {file_type}: Missing in {missing_studies}")
    
    if not has_missing:
        lines.append("  All file types present in all studies!")
    
    # Unknown files
    lines.extend([
        "",
        "UNKNOWN/UNMATCHED FILES",
        "-" * 70,
    ])
    
    has_unknown = False
    for study_id, study_info in inventory['studies'].items():
        if study_info['unknown_files']:
            has_unknown = True
            for uf in study_info['unknown_files']:
                lines.append(f"  [{study_id}] {uf['filename']} - {uf['reason']}")
    
    if not has_unknown:
        lines.append("  No unknown files found.")
    
    lines.append("=" * 70)
    
    return "\n".join(lines)


# =============================================================================
# MAIN EXECUTION (for testing)
# =============================================================================

if __name__ == "__main__":
    # Test the discovery functions
    print("Running file discovery...")
    
    try:
        inventory = discover_all_studies()
        report = generate_discovery_report(inventory)
        print(report)
        
        # Save report to file
        report_path = Path("data/bronze/discovery_report.txt")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, 'w') as f:
            f.write(report)
        print(f"\nReport saved to: {report_path}")
        
    except FileNotFoundError as e:
        print(f"Error: {e}")
        print("Make sure you're running from the project root directory.")
