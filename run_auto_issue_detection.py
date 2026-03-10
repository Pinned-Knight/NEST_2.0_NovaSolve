"""
NEST 2.0 - Auto-Issue Detection Script

Automatically detects new signals in the Gold layer and creates issues.
Also auto-resolves issues when signals clear.

Usage:
    python run_auto_issue_detection.py              # Normal run
    python run_auto_issue_detection.py --dry-run    # Preview without changes
    python run_auto_issue_detection.py -d           # Short form of dry-run

Recommended Workflow:
    1. Run Gold transformation: python run_gold_transformation.py
    2. Run auto-detection: python run_auto_issue_detection.py
    3. View results in Issue Tracker dashboard

Schedule this script to run after each Gold layer refresh for continuous monitoring.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from collaboration.auto_issue_detector import run_auto_detection


def main():
    """Main entry point for auto-issue detection."""
    
    # Check for dry-run flag
    dry_run = '--dry-run' in sys.argv or '-d' in sys.argv or '--preview' in sys.argv
    
    # Display header
    print("\n" + "=" * 80)
    print("  🤖 NEST 2.0 - Auto-Issue Detection")
    print("=" * 80)
    
    if dry_run:
        print("\n  ⚠️  Running in DRY RUN mode (no changes will be made)")
        print("  This will show what issues would be created/resolved without making changes.\n")
    else:
        print("\n  ✅ Running in NORMAL mode (issues will be created/resolved)")
        print("  Use --dry-run flag to preview changes without making them.\n")
    
    print("=" * 80)
    print()
    
    # Run auto-detection
    try:
        stats = run_auto_detection(dry_run=dry_run)
        
        # Display summary
        print("\n" + "=" * 80)
        print("  SUMMARY")
        print("=" * 80)
        print(f"  Issues Created:    {stats['created']:>5}")
        print(f"  Issues Resolved:   {stats['resolved']:>5}")
        print(f"  Errors:            {stats['errors']:>5}")
        print("=" * 80)
        
        if dry_run:
            print("\n  💡 This was a dry run. No changes were made.")
            print("  Run without --dry-run to actually create/resolve issues.\n")
        else:
            print("\n  ✅ Auto-detection complete!")
            print("  View results in the Issue Tracker dashboard.\n")
        
        # Exit with error code if there were errors
        if stats['errors'] > 0:
            print("  ⚠️  Completed with errors. Check the log file for details.\n")
            sys.exit(1)
        
        sys.exit(0)
        
    except KeyboardInterrupt:
        print("\n\n  ⚠️  Auto-detection interrupted by user.\n")
        sys.exit(1)
    except Exception as e:
        print(f"\n  ❌ Error: {str(e)}\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
