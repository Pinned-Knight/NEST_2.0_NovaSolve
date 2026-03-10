"""
Gold Layer Transformation Runner
================================
Entry point for Silver -> Gold layer transformation.
Creates analytics-ready tables with Data Quality Index (DQI) and signals.

Usage:
    python run_gold_transformation.py

Output:
    data/gold/
    ├── gold_subject_metrics.parquet  # Subject-level KPIs and DQI
    ├── gold_site_metrics.parquet     # Site-level aggregated metrics
    └── gold_study_metrics.parquet    # Study-level aggregated metrics
"""

import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

from transformation.silver_to_gold import transform_silver_to_gold


def main():
    """Run Gold layer transformation."""
    
    base_path = Path(__file__).parent
    silver_path = base_path / "data" / "silver"
    gold_path = base_path / "data" / "gold"
    
    print("\n" + "=" * 70)
    print("🏆 GOLD LAYER TRANSFORMATION")
    print("=" * 70)
    print(f"\n📂 Silver Path: {silver_path}")
    print(f"📂 Gold Path: {gold_path}")
    
    # Verify Silver layer exists
    if not silver_path.exists():
        print(f"\n❌ Error: Silver layer not found at {silver_path}")
        print("Please run run_silver_transformation.py first.")
        return 1
    
    # Run transformation
    try:
        stats = transform_silver_to_gold(str(silver_path), str(gold_path))
        
        print("\n" + "=" * 70)
        print("📊 GOLD LAYER OUTPUT")
        print("=" * 70)
        
        # List created files
        print("\n📁 Created files:")
        for file in sorted(gold_path.glob("*.parquet")):
            size_kb = file.stat().st_size / 1024
            print(f"   ├── {file.name}: {size_kb:.1f} KB")
        
        # DQI Summary
        print(f"\n📈 DQI Summary:")
        print(f"   ├── Average DQI: {stats['dqi_summary']['avg_dqi']}")
        print(f"   ├── Range: {stats['dqi_summary']['min_dqi']} - {stats['dqi_summary']['max_dqi']}")
        print(f"   └── Subjects with signals: {stats['dqi_summary']['subjects_with_signals']:,} ({stats['dqi_summary']['pct_with_signals']}%)")
        
        # DQI Distribution
        print(f"\n📊 DQI Distribution:")
        for category, count in stats['dqi_distribution'].items():
            pct = count / stats['gold_tables']['gold_subject_metrics'] * 100
            print(f"   ├── {category}: {count:,} ({pct:.1f}%)")
        
        print("\n✅ Gold layer transformation complete!")
        return 0
        
    except Exception as e:
        print(f"\n❌ Error during transformation: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
