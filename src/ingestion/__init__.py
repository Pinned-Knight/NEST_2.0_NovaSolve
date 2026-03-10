# =============================================================================
# NEST 2.0 - Ingestion Package
# =============================================================================
# This package contains modules for data ingestion from Excel source files.
#
# Modules:
#   - file_discovery: Scan and catalog study files across all studies
#   - excel_loader: Load Excel files with schema validation and save to Bronze
# =============================================================================

from .file_discovery import (
    discover_study_folders,
    discover_study_files,
    discover_all_studies,
    generate_discovery_report
)

from .excel_loader import (
    load_excel_file,
    ingest_study,
    ingest_all_studies
)

__all__ = [
    'discover_study_folders',
    'discover_study_files', 
    'discover_all_studies',
    'generate_discovery_report',
    'load_excel_file',
    'ingest_study',
    'ingest_all_studies'
]
