#!/usr/bin/env python
"""
NEST 2.0 - Silver Layer Transformation Runner
==============================================

This script transforms Bronze layer data into normalized Silver layer tables.
Run this after the Bronze layer has been populated.

Usage:
    python run_silver_transformation.py

Output:
    - 10 Silver layer tables in data/silver/
    - Transformation report in data/silver/transformation_report.json

Author: NEST 2.0 Implementation
Date: 2026-01-26
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.transformation.bronze_to_silver import transform_bronze_to_silver


def main():
    """Run the Bronze to Silver transformation."""
    
    # Define paths
    bronze_path = PROJECT_ROOT / "data" / "bronze"
    silver_path = PROJECT_ROOT / "data" / "silver"
    
    # Validate Bronze layer exists
    if not bronze_path.exists():
        print("❌ ERROR: Bronze layer not found!")
        print(f"   Expected path: {bronze_path}")
        print("   Run 'python run_bronze_ingestion.py' first.")
        sys.exit(1)
    
    # Count Bronze files
    bronze_files = list(bronze_path.glob("*/*.parquet"))
    if len(bronze_files) == 0:
        print("❌ ERROR: No Parquet files found in Bronze layer!")
        print("   Run 'python run_bronze_ingestion.py' first.")
        sys.exit(1)
    
    print(f"Found {len(bronze_files)} Bronze layer files")
    print()
    
    # Run transformation
    results = transform_bronze_to_silver(bronze_path, silver_path)
    
    # Summary
    print("\n" + "=" * 70)
    print("SILVER LAYER TRANSFORMATION COMPLETE")
    print("=" * 70)
    print(f"\nTables created: {len(results)}")
    print(f"Total rows: {sum(results.values()):,}")
    print(f"\nOutput directory: {silver_path}")
    print("\nTo explore the Silver layer, open:")
    print("  analysis/silver_layer.ipynb")


if __name__ == "__main__":
    main()
