# =============================================================================
# NEST 2.0 - Run Bronze Ingestion
# =============================================================================
# This script runs the complete ingestion pipeline to load all study data
# into the Bronze layer as Parquet files.
# =============================================================================

import sys
sys.path.insert(0, 'src')

from src.ingestion.file_discovery import discover_all_studies, generate_discovery_report
from src.ingestion.excel_loader import ingest_all_studies
import json
from pathlib import Path

def main():
    print("=" * 70)
    print("NEST 2.0 - Bronze Layer Ingestion")
    print("=" * 70)
    
    # Step 1: Discover files
    print("\n[Step 1] Discovering files...")
    inventory = discover_all_studies()
    print(f"Found {inventory['total_studies']} studies with {inventory['total_files']} files")
    
    # Print discovery report
    report = generate_discovery_report(inventory)
    print("\n" + report)
    
    # Step 2: Run ingestion
    print("\n[Step 2] Ingesting to Bronze layer...")
    result = ingest_all_studies(inventory, validate=False)
    
    # Step 3: Summary
    print("\n" + "=" * 70)
    print("INGESTION COMPLETE")
    print("=" * 70)
    print(f"Studies Processed: {result['total_studies']}")
    print(f"Files Processed: {result['total_files']}")
    print(f"Total Rows Ingested: {result['total_rows']:,}")
    print(f"Failed Studies: {len(result['failed_studies'])}")
    
    if result['failed_studies']:
        print(f"\nStudies with failures: {result['failed_studies']}")
        for study_id in result['failed_studies']:
            study_result = result['study_results'].get(study_id, {})
            for file_type, detail in study_result.get('details', {}).items():
                if detail.get('status') == 'failed':
                    print(f"  - {study_id}/{file_type}: {detail.get('error', 'Unknown error')}")
    
    # Save ingestion report
    report_path = Path("data/bronze/ingestion_report.json")
    with open(report_path, 'w') as f:
        # Convert to JSON-serializable format
        json_result = {
            'ingestion_timestamp': result['ingestion_timestamp'],
            'total_studies': result['total_studies'],
            'total_files': result['total_files'],
            'total_rows': result['total_rows'],
            'failed_studies': result['failed_studies'],
            'study_summaries': {
                study_id: {
                    'files_processed': sr['files_processed'],
                    'files_failed': sr['files_failed'],
                    'total_rows': sr['total_rows']
                }
                for study_id, sr in result['study_results'].items()
            }
        }
        json.dump(json_result, f, indent=2)
    print(f"\nIngestion report saved to: {report_path}")
    
    return result

if __name__ == "__main__":
    main()
