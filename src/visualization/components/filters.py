"""
NEST 2.0 — Filter Components
Reusable sidebar filter components for dashboards.
"""

import streamlit as st
from utils.data_loader import (
    get_studies_list,
    get_sites_for_study,
    get_subjects_for_site,
    get_signal_columns,
    get_signal_display_names
)


def study_filter(key: str = "study_filter") -> str:
    """
    Render a study selector dropdown.
    
    Args:
        key: Unique key for the widget
    
    Returns:
        Selected study ID or "All"
    """
    studies = get_studies_list()
    options = ["All"] + studies
    
    selected = st.selectbox(
        "📚 Select Study",
        options=options,
        key=key
    )
    
    return selected


def site_filter(study_id: str = None, key: str = "site_filter") -> str:
    """
    Render a site selector dropdown.
    
    Args:
        study_id: Study ID to filter sites (None for all)
        key: Unique key for the widget
    
    Returns:
        Selected site ID or "All"
    """
    if study_id and study_id != "All":
        sites = get_sites_for_study(study_id)
    else:
        sites = []
    
    options = ["All"] + sites
    
    selected = st.selectbox(
        "📍 Select Site",
        options=options,
        key=key,
        disabled=(len(sites) == 0)
    )
    
    return selected


def subject_filter(study_id: str = None, site_id: str = None, key: str = "subject_filter") -> str:
    """
    Render a subject selector/search.
    
    Args:
        study_id: Study ID to filter subjects
        site_id: Site ID to filter subjects
        key: Unique key for the widget
    
    Returns:
        Selected subject ID or "All"
    """
    if study_id and study_id != "All" and site_id and site_id != "All":
        subjects = get_subjects_for_site(study_id, site_id)
    else:
        subjects = []
    
    options = ["All"] + subjects
    
    selected = st.selectbox(
        "👤 Select Subject",
        options=options,
        key=key,
        disabled=(len(subjects) == 0)
    )
    
    return selected


def signal_filter(key: str = "signal_filter", multiselect: bool = True) -> list:
    """
    Render a signal type filter.
    
    Args:
        key: Unique key for the widget
        multiselect: Whether to allow multiple selections
    
    Returns:
        List of selected signal column names
    """
    signal_columns = get_signal_columns()
    display_names = get_signal_display_names()
    
    # Create display options
    options = {display_names.get(col, col): col for col in signal_columns}
    
    if multiselect:
        selected_display = st.multiselect(
            "🚨 Filter by Signal",
            options=list(options.keys()),
            default=list(options.keys()),
            key=key
        )
        return [options[d] for d in selected_display]
    else:
        selected_display = st.selectbox(
            "🚨 Select Signal",
            options=["All"] + list(options.keys()),
            key=key
        )
        if selected_display == "All":
            return signal_columns
        return [options[selected_display]]


def dqi_range_filter(key: str = "dqi_filter") -> tuple:
    """
    Render a DQI score range slider.
    
    Args:
        key: Unique key for the widget
    
    Returns:
        Tuple of (min_dqi, max_dqi)
    """
    min_val, max_val = st.slider(
        "📊 DQI Score Range",
        min_value=0,
        max_value=100,
        value=(0, 100),
        key=key
    )
    
    return (min_val, max_val)


def dqi_category_filter(key: str = "dqi_category_filter") -> list:
    """
    Render a DQI category filter (Excellent, Good, Needs Attention, Critical).
    
    Args:
        key: Unique key for the widget
    
    Returns:
        List of selected categories
    """
    categories = ["Excellent (90-100)", "Good (75-89)", "Needs Attention (50-74)", "Critical (<50)"]
    
    selected = st.multiselect(
        "📊 DQI Category",
        options=categories,
        default=categories,
        key=key
    )
    
    return selected


def render_sidebar_filters(
    show_study: bool = True,
    show_site: bool = True,
    show_subject: bool = False,
    show_signal: bool = False,
    show_dqi: bool = False
) -> dict:
    """
    Render a standard set of sidebar filters.
    
    Args:
        show_study: Show study filter
        show_site: Show site filter
        show_subject: Show subject filter
        show_signal: Show signal filter
        show_dqi: Show DQI range filter
    
    Returns:
        Dictionary with filter values
    """
    filters = {}
    
    st.sidebar.markdown("### 🔍 Filters")
    
    with st.sidebar:
        if show_study:
            filters['study'] = study_filter()
        
        if show_site:
            study = filters.get('study')
            filters['site'] = site_filter(study_id=study)
        
        if show_subject:
            study = filters.get('study')
            site = filters.get('site')
            filters['subject'] = subject_filter(study_id=study, site_id=site)
        
        if show_signal:
            filters['signals'] = signal_filter()
        
        if show_dqi:
            filters['dqi_range'] = dqi_range_filter()
    
    return filters


def apply_filters(df, filters: dict):
    """
    Apply filter values to a DataFrame.
    
    Args:
        df: DataFrame to filter
        filters: Dictionary of filter values from render_sidebar_filters
    
    Returns:
        Filtered DataFrame
    """
    filtered = df.copy()
    
    if 'study' in filters and filters['study'] != "All":
        if 'study_id' in filtered.columns:
            filtered = filtered[filtered['study_id'] == filters['study']]
    
    if 'site' in filters and filters['site'] != "All":
        if 'site_id' in filtered.columns:
            filtered = filtered[filtered['site_id'] == filters['site']]
    
    if 'subject' in filters and filters['subject'] != "All":
        if 'subject_id' in filtered.columns:
            filtered = filtered[filtered['subject_id'] == filters['subject']]
    
    if 'dqi_range' in filters:
        min_dqi, max_dqi = filters['dqi_range']
        if 'dqi_score' in filtered.columns:
            filtered = filtered[
                (filtered['dqi_score'] >= min_dqi) & 
                (filtered['dqi_score'] <= max_dqi)
            ]
    
    if 'signals' in filters and len(filters['signals']) > 0:
        # Filter to rows where ANY of the selected signals is True
        signal_mask = filtered[filters['signals']].any(axis=1)
        # Only apply if we're actually filtering (not all signals selected)
        if len(filters['signals']) < len(get_signal_columns()):
            filtered = filtered[signal_mask]
    
    return filtered
