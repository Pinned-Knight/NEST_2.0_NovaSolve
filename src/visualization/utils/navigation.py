"""
NEST 2.0 — Navigation & Session State Management
Handles cross-page navigation with context passing.
"""

import streamlit as st
from typing import Optional, Dict, Any


# =============================================================================
# SESSION STATE INITIALIZATION
# =============================================================================

def init_session_state():
    """Initialize all session state variables."""
    defaults = {
        # Navigation context
        'selected_study': None,
        'selected_site': None,
        'selected_subject': None,
        
        # Page-specific filters
        'sae_filter_study': None,
        'sae_filter_site': None,
        'sae_filter_status': None,
        
        # Navigation history
        'nav_history': [],
        'current_page': 'Command Center',
        
        # Data cache timestamps
        'last_refresh': None
    }
    
    for key, default_value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default_value


# =============================================================================
# NAVIGATION FUNCTIONS
# =============================================================================

def navigate_to_study(study_id: str):
    """Navigate to Study Deep Dive page with study context."""
    st.session_state.selected_study = study_id
    st.session_state.selected_site = None
    st.session_state.selected_subject = None
    st.session_state._nav_triggered = True  # Flag to indicate navigation occurred
    _add_to_history('Study Deep Dive', {'study_id': study_id})


def navigate_to_site(study_id: str, site_id: str):
    """Navigate to Site Explorer page with site context."""
    st.session_state.selected_study = study_id
    st.session_state.selected_site = site_id
    st.session_state.selected_subject = None
    st.session_state._nav_triggered = True  # Flag to indicate navigation occurred
    _add_to_history('Site Explorer', {'study_id': study_id, 'site_id': site_id})


def navigate_to_subject(study_id: str, site_id: str, subject_id: str):
    """Navigate to Subject 360 page with subject context."""
    st.session_state.selected_study = study_id
    st.session_state.selected_site = site_id
    st.session_state.selected_subject = subject_id
    st.session_state._nav_triggered = True  # Flag to indicate navigation occurred
    _add_to_history('Subject 360', {'study_id': study_id, 'site_id': site_id, 'subject_id': subject_id})


def navigate_to_sae_tracker(study_id: Optional[str] = None, site_id: Optional[str] = None, subject_key: Optional[str] = None):
    """Navigate to SAE Tracker with optional filters."""
    st.session_state.sae_filter_study = study_id
    st.session_state.sae_filter_site = site_id
    if subject_key:
        st.session_state.selected_subject = subject_key
    _add_to_history('SAE Tracker', {'study_id': study_id, 'site_id': site_id})


def clear_navigation():
    """Clear all navigation context."""
    st.session_state.selected_study = None
    st.session_state.selected_site = None
    st.session_state.selected_subject = None
    st.session_state.sae_filter_study = None
    st.session_state.sae_filter_site = None
    st.session_state.sae_filter_status = None


def _add_to_history(page: str, context: Dict[str, Any]):
    """Add navigation event to history."""
    st.session_state.nav_history.append({
        'page': page,
        'context': context
    })
    # Keep only last 20 items
    if len(st.session_state.nav_history) > 20:
        st.session_state.nav_history = st.session_state.nav_history[-20:]


# =============================================================================
# CONTEXT GETTERS
# =============================================================================

def get_selected_study() -> Optional[str]:
    """Get currently selected study ID."""
    return st.session_state.get('selected_study')


def get_selected_site() -> Optional[str]:
    """Get currently selected site ID."""
    return st.session_state.get('selected_site')


def get_selected_subject() -> Optional[str]:
    """Get currently selected subject key."""
    return st.session_state.get('selected_subject')


def get_navigation_context() -> Dict[str, Any]:
    """Get complete navigation context."""
    return {
        'study_id': get_selected_study(),
        'site_id': get_selected_site(),
        'subject_key': get_selected_subject()
    }


# =============================================================================
# PAGE LINK HELPERS
# =============================================================================

def get_page_link(page_name: str) -> str:
    """Get URL-friendly page link."""
    page_map = {
        'Command Center': '1_Command_Center',
        'Study Deep Dive': '2_Study_Deep_Dive',
        'Site Explorer': '3_Site_Explorer',
        'Subject 360': '4_Subject_360',
        'SAE Tracker': '5_SAE_Tracker',
        'Query & Signature': '6_Query_Signature',
        'Data Gaps': '7_Data_Gaps',
        'Coding Backlog': '8_Coding_Backlog'
    }
    return page_map.get(page_name, page_name)


# =============================================================================
# BREADCRUMB HELPER
# =============================================================================

def render_breadcrumb():
    """Render navigation breadcrumb based on current context."""
    parts = ["🏠 Home"]
    
    study = get_selected_study()
    site = get_selected_site()
    subject = get_selected_subject()
    
    if study:
        parts.append(f"📚 {study}")
    if site:
        parts.append(f"📍 {site}")
    if subject and isinstance(subject, str):
        # Truncate subject key if too long
        display_subject = subject if len(subject) < 25 else f"...{subject[-20:]}"
        parts.append(f"👤 {display_subject}")
    
    return " → ".join(parts)


# =============================================================================
# QUICK NAVIGATION SIDEBAR
# =============================================================================

def render_quick_nav_sidebar():
    """Render quick navigation sidebar component."""
    with st.sidebar:
        st.markdown("### 🧭 Quick Navigation")
        
        # Current context
        study = get_selected_study()
        site = get_selected_site()
        subject = get_selected_subject()
        
        if study or site or subject:
            st.markdown("**Current Context:**")
            if study:
                st.markdown(f"- Study: `{study}`")
            if site:
                st.markdown(f"- Site: `{site}`")
            if subject:
                st.markdown(f"- Subject: `{subject[:20]}...`" if len(subject or '') > 20 else f"- Subject: `{subject}`")
            
            if st.button("🔄 Clear Context", width='stretch'):
                clear_navigation()
                st.rerun()
        else:
            st.info("No context selected. Browse to set context.")
        
        st.markdown("---")
        
        # Navigation links
        st.markdown("**📄 Pages:**")
        pages = [
            ("🏠 Command Center", "1_Command_Center"),
            ("📚 Study Deep Dive", "2_Study_Deep_Dive"),
            ("📍 Site Explorer", "3_Site_Explorer"),
            ("👤 Subject 360°", "4_Subject_360"),
            ("🔴 SAE Tracker", "5_SAE_Tracker"),
            ("📝 Query & Signature", "6_Query_Signature"),
            ("📄 Data Gaps", "7_Data_Gaps"),
            ("💊 Coding Backlog", "8_Coding_Backlog")
        ]
        
        for label, page_file in pages:
            st.page_link(f"pages/{page_file}.py", label=label, width='stretch')


# =============================================================================
# INITIALIZATION
# =============================================================================

# Auto-initialize when module is imported
init_session_state()
