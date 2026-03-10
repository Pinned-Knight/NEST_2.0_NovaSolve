"""
NEST 2.0 — Dashboard Configuration
Colors, thresholds, display settings, and constants.
"""

# =============================================================================
# COLOR PALETTE
# =============================================================================

# Primary brand colors
COLORS = {
    'primary': '#0460a9',       # Novartis Blue
    'secondary': '#6c757d',     # Gray
    'success': '#28a745',       # Green
    'warning': '#ffc107',       # Yellow/Amber
    'danger': '#dc3545',        # Red
    'info': '#17a2b8',          # Teal
    'light': '#1E2530',         # Dark theme card background
    'dark': '#E8EDF5',          # Dark theme text color
    'white': '#ffffff',
    'orange': '#fd7e14',
    'text': '#E8EDF5',          # Light text for dark backgrounds
    'muted': '#B0B8C4',         # Muted text for dark backgrounds
    'card_bg': '#1E2530',       # Card background for dark theme
    'card_border': '#3D4654'    # Card border for dark theme
}

# DQI category colors
DQI_COLORS = {
    'Excellent': '#28a745',     # Green
    'Good': '#17a2b8',          # Teal
    'Needs Attention': '#ffc107',  # Amber
    'Critical': '#dc3545'       # Red
}

# Signal severity colors
SIGNAL_COLORS = {
    'critical': '#dc3545',      # Red
    'high': '#fd7e14',          # Orange
    'medium': '#ffc107',        # Yellow
    'low': '#17a2b8'            # Teal
}

# Chart color scales
CHART_COLORS = {
    'sequential': ['#f7fbff', '#deebf7', '#c6dbef', '#9ecae1', '#6baed6', '#4292c6', '#2171b5', '#08519c', '#08306b'],
    'diverging': ['#d73027', '#f46d43', '#fdae61', '#fee090', '#ffffbf', '#e0f3f8', '#abd9e9', '#74add1', '#4575b4'],
    'categorical': ['#0460a9', '#28a745', '#dc3545', '#ffc107', '#17a2b8', '#6c757d', '#fd7e14', '#6f42c1', '#20c997']
}


# =============================================================================
# DQI CONFIGURATION
# =============================================================================

# DQI component weights (must sum to 1.0)
DQI_WEIGHTS = {
    'open_queries': 0.20,
    'signature_issues': 0.20,
    'sae_issues': 0.15,
    'missing_pages': 0.10,
    'missing_visits': 0.10,
    'lab_issues': 0.10,
    'uncoded_terms': 0.10,
    'edrr_issues': 0.05
}

# DQI thresholds for penalty calculation
DQI_THRESHOLDS = {
    'open_queries': 6,
    'signature_issues': 25,
    'sae_issues': 10,
    'missing_pages': 6,
    'missing_visits': 2,
    'lab_issues': 70,
    'uncoded_terms': 5,
    'edrr_issues': 1
}

# DQI category boundaries
DQI_CATEGORIES = {
    'Excellent': (90, 100),
    'Good': (75, 89.99),
    'Needs Attention': (50, 74.99),
    'Critical': (0, 49.99)
}


# =============================================================================
# SIGNAL CONFIGURATION
# =============================================================================

# Signal thresholds
SIGNAL_THRESHOLDS = {
    'safety_alert': 1,           # ≥1 SAE issue
    'high_open_queries': 3,      # ≥3 open queries
    'overdue_signatures': 10,    # ≥10 signature issues
    'visit_compliance_risk': 2,  # ≥2 missing visits
    'page_completion_risk': 3,   # ≥3 missing pages
    'lab_data_gap': 5,           # ≥5 lab issues
    'coding_backlog': 2,         # ≥2 uncoded terms
    'edrr_block': 1,             # ≥1 EDRR issue
    'dqi_critical': 50,          # DQI < 50
    'dqi_needs_attention': 75    # DQI < 75
}

# Signal display configuration
SIGNAL_CONFIG = {
    'signal_safety_alert': {
        'name': 'Safety Alert',
        'icon': '🔴',
        'color': '#dc3545',
        'severity': 'critical',
        'description': 'Unresolved SAE discrepancies'
    },
    'signal_dqi_critical': {
        'name': 'DQI Critical',
        'icon': '🔴',
        'color': '#dc3545',
        'severity': 'critical',
        'description': 'Data quality score below 50'
    },
    'signal_high_open_queries': {
        'name': 'High Open Queries',
        'icon': '🟠',
        'color': '#fd7e14',
        'severity': 'high',
        'description': 'Multiple unresolved queries'
    },
    'signal_overdue_signatures': {
        'name': 'Overdue Signatures',
        'icon': '🟠',
        'color': '#fd7e14',
        'severity': 'high',
        'description': 'CRF signature compliance issues'
    },
    'signal_dqi_needs_attention': {
        'name': 'DQI Needs Attention',
        'icon': '🟠',
        'color': '#fd7e14',
        'severity': 'high',
        'description': 'Data quality score between 50-75'
    },
    'signal_visit_compliance_risk': {
        'name': 'Visit Compliance Risk',
        'icon': '🟡',
        'color': '#ffc107',
        'severity': 'medium',
        'description': 'Missing scheduled visits'
    },
    'signal_page_completion_risk': {
        'name': 'Page Completion Risk',
        'icon': '🟡',
        'color': '#ffc107',
        'severity': 'medium',
        'description': 'Missing CRF pages'
    },
    'signal_lab_data_gap': {
        'name': 'Lab Data Gap',
        'icon': '🟡',
        'color': '#ffc107',
        'severity': 'medium',
        'description': 'Lab data quality issues'
    },
    'signal_coding_backlog': {
        'name': 'Coding Backlog',
        'icon': '🟡',
        'color': '#ffc107',
        'severity': 'medium',
        'description': 'Uncoded medical/drug terms'
    },
    'signal_edrr_block': {
        'name': 'EDRR Block',
        'icon': '🟡',
        'color': '#ffc107',
        'severity': 'medium',
        'description': 'Third-party reconciliation issues'
    }
}


# =============================================================================
# ISSUE TYPE CONFIGURATION
# =============================================================================

ISSUE_TYPES = {
    'sae': {
        'name': 'SAE Discrepancies',
        'icon': '🔴',
        'color': '#dc3545',
        'table': 'fact_sae',
        'description': 'Serious Adverse Event review discrepancies'
    },
    'queries': {
        'name': 'Open Queries',
        'icon': '📝',
        'color': '#fd7e14',
        'table': 'fact_edc_quality',
        'description': 'Unresolved EDC data queries'
    },
    'signatures': {
        'name': 'Signature Issues',
        'icon': '✍️',
        'color': '#fd7e14',
        'table': 'fact_edc_quality',
        'description': 'Overdue or broken CRF signatures'
    },
    'lab': {
        'name': 'Lab Issues',
        'icon': '🧪',
        'color': '#ffc107',
        'table': 'fact_lab_issues',
        'description': 'Missing lab names, ranges, or units'
    },
    'pages': {
        'name': 'Missing Pages',
        'icon': '📄',
        'color': '#ffc107',
        'table': 'fact_missing_pages',
        'description': 'Missing CRF pages'
    },
    'visits': {
        'name': 'Missing Visits',
        'icon': '📅',
        'color': '#ffc107',
        'table': 'fact_visits',
        'description': 'Overdue or missed patient visits'
    },
    'coding': {
        'name': 'Uncoded Terms',
        'icon': '💊',
        'color': '#17a2b8',
        'table': 'fact_coding',
        'description': 'MedDRA/WHODrug terms requiring coding'
    },
    'edrr': {
        'name': 'EDRR Issues',
        'icon': '🔄',
        'color': '#17a2b8',
        'table': 'fact_edrr',
        'description': 'Third-party data reconciliation issues'
    },
    'inactivated': {
        'name': 'Inactivated Forms',
        'icon': '❌',
        'color': '#6c757d',
        'table': 'fact_inactivated',
        'description': 'Inactivated forms and loglines'
    }
}


# =============================================================================
# DISPLAY SETTINGS
# =============================================================================

# Number formatting
NUMBER_FORMAT = {
    'decimal_places': 1,
    'thousands_separator': ',',
    'percentage_decimal_places': 1
}

# Table pagination
TABLE_CONFIG = {
    'page_size': 100,
    'max_rows_display': 1000,
    'show_index': False
}

# Chart defaults
CHART_CONFIG = {
    'font_color': '#333333',
    'font_family': 'Arial, sans-serif',
    'background_color': 'rgba(0,0,0,0)',
    'grid_color': '#e0e0e0',
    'height_small': 300,
    'height_medium': 400,
    'height_large': 500
}


# =============================================================================
# PAGE CONFIGURATION
# =============================================================================

PAGES = {
    '1_Command_Center': {
        'title': 'Command Center',
        'icon': '🏠',
        'description': 'Executive overview and quick access'
    },
    '2_Study_Deep_Dive': {
        'title': 'Study Deep Dive',
        'icon': '📚',
        'description': 'Study-level analysis and site comparison'
    },
    '3_Site_Explorer': {
        'title': 'Site Explorer',
        'icon': '📍',
        'description': 'Site performance and subject list'
    },
    '4_Subject_360': {
        'title': 'Subject 360°',
        'icon': '👤',
        'description': 'Complete subject dossier with all records'
    },
    '5_SAE_Tracker': {
        'title': 'SAE Tracker',
        'icon': '🔴',
        'description': 'Browse all SAE discrepancy records'
    },
    '6_Query_Signature': {
        'title': 'Query & Signature Monitor',
        'icon': '📝',
        'description': 'EDC quality metrics and compliance'
    },
    '7_Data_Gaps': {
        'title': 'Data Gaps Explorer',
        'icon': '📄',
        'description': 'Missing pages, visits, lab issues, EDRR'
    },
    '8_Coding_Backlog': {
        'title': 'Coding Backlog',
        'icon': '💊',
        'description': 'MedDRA and WHODrug coding records'
    }
}


# =============================================================================
# DATA LAYER INFO
# =============================================================================

DATA_LAYERS = {
    'gold': {
        'name': 'Gold Layer',
        'description': 'Aggregated metrics and DQI scores',
        'color': '#ffc107',
        'tables': ['gold_subject_metrics', 'gold_site_metrics', 'gold_study_metrics']
    },
    'silver': {
        'name': 'Silver Layer',
        'description': 'Cleaned and normalized records',
        'color': '#c0c0c0',
        'tables': ['dim_study', 'dim_site', 'dim_subject', 'fact_sae', 'fact_edc_quality',
                   'fact_coding', 'fact_lab_issues', 'fact_missing_pages', 'fact_visits',
                   'fact_edrr', 'fact_inactivated']
    },
    'bronze': {
        'name': 'Bronze Layer',
        'description': 'Raw source data from Excel files',
        'color': '#cd7f32',
        'tables': ['edc_metrics', 'sae_dashboard', 'visit_tracker', 'missing_lab',
                   'missing_pages', 'meddra', 'whodrug', 'edrr', 'inactivated']
    }
}
