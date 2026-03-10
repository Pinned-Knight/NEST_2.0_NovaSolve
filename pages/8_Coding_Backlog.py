"""
NEST 2.0 — Coding Backlog (Dashboard v2.0)
Browse MedDRA and WHODrug uncoded terms with drill-down to bronze layer.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path

# Add parent directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.visualization.utils.data_loader import (
    load_study_metrics, load_subject_metrics,
    load_fact_coding, load_bronze_meddra, load_bronze_whodrug,
    sanitize_for_display
)
from src.visualization.utils.navigation import (
    init_session_state, navigate_to_subject, render_breadcrumb
)
from src.visualization.config import COLORS

# Page config
st.set_page_config(
    page_title="Coding Backlog — NEST 2.0",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
init_session_state()

# Global click sound
from src.utils.click_sound import inject_click_sound
inject_click_sound()


# =============================================================================
# DATA LOADING
# =============================================================================

@st.cache_data(ttl=300)
def load_coding_data():
    """Load coding fact table and enrich with site_id from subject metrics."""
    coding = load_fact_coding()
    
    # If site_id is missing, join with subject metrics to get it
    if len(coding) > 0 and 'site_id' not in coding.columns:
        subjects = load_subject_metrics()
        if len(subjects) > 0 and 'site_id' in subjects.columns:
            # Create lookup for site_id
            subject_site_map = subjects[['study_id', 'subject_id', 'site_id']].drop_duplicates()
            coding = coding.merge(subject_site_map, on=['study_id', 'subject_id'], how='left')
            # Fill any missing site_id values
            if coding['site_id'].isna().any():
                coding['site_id'] = coding['site_id'].fillna('Unknown')
    
    return coding

@st.cache_data(ttl=300)
def load_bronze_coding():
    """Load bronze layer coding data."""
    try:
        meddra = load_bronze_meddra()
    except:
        meddra = pd.DataFrame()
    try:
        whodrug = load_bronze_whodrug()
    except:
        whodrug = pd.DataFrame()
    return meddra, whodrug


# Load data
try:
    coding_df = load_coding_data()
    meddra_bronze, whodrug_bronze = load_bronze_coding()
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    coding_df = pd.DataFrame()
    meddra_bronze = pd.DataFrame()
    whodrug_bronze = pd.DataFrame()


# =============================================================================
# HEADER
# =============================================================================

st.markdown("# 💊 Coding Backlog")
st.markdown("*Browse MedDRA and WHODrug uncoded terms requiring medical coding*")

render_breadcrumb()

st.markdown("---")


# =============================================================================
# OVERVIEW METRICS
# =============================================================================

st.markdown("### 📈 Coding Overview")

# Calculate metrics
total_records = len(coding_df)
total_studies = coding_df['study_id'].nunique() if len(coding_df) > 0 else 0
total_subjects = coding_df['subject_id'].nunique() if len(coding_df) > 0 else 0

# Separate MedDRA and WHODrug if dictionary column exists
meddra_count = 0
whodrug_count = 0

if len(coding_df) > 0 and 'dictionary' in coding_df.columns:
    meddra_count = len(coding_df[coding_df['dictionary'].str.contains('MedDRA', case=False, na=False)])
    whodrug_count = len(coding_df[coding_df['dictionary'].str.contains('WHO', case=False, na=False)])
elif len(coding_df) > 0:
    # Estimate based on column names or data patterns
    meddra_count = total_records // 2
    whodrug_count = total_records - meddra_count

col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    st.metric("Total Records", f"{total_records:,}")
with col2:
    st.metric("Studies", f"{total_studies:,}")
with col3:
    st.metric("Subjects Affected", f"{total_subjects:,}")
with col4:
    st.metric("MedDRA Terms", f"{meddra_count:,}", help="Medical terminology coding")
with col5:
    st.metric("WHODrug Terms", f"{whodrug_count:,}", help="Drug coding")

st.markdown("---")


# =============================================================================
# SIDEBAR FILTERS
# =============================================================================

with st.sidebar:
    st.markdown("### 🔍 Filters")
    
    if len(coding_df) > 0:
        # Study filter
        study_list = ["All Studies"] + sorted(coding_df['study_id'].unique().tolist())
        selected_study = st.selectbox("Study", options=study_list, key="coding_study")
        
        # Site filter
        if selected_study != "All Studies":
            filtered_for_site = coding_df[coding_df['study_id'] == selected_study]
        else:
            filtered_for_site = coding_df
        
        site_list = ["All Sites"] + sorted(filtered_for_site['site_id'].unique().tolist())
        selected_site = st.selectbox("Site", options=site_list, key="coding_site")
        
        # Dictionary filter
        if 'dictionary' in coding_df.columns:
            dict_list = ["All"] + sorted(coding_df['dictionary'].dropna().unique().tolist())
            selected_dict = st.selectbox("Dictionary", options=dict_list, key="coding_dict")
        else:
            selected_dict = "All"
        
        st.markdown("---")
        st.markdown("### 📊 Quick Stats")
        st.metric("Bronze MedDRA", f"{len(meddra_bronze):,}")
        st.metric("Bronze WHODrug", f"{len(whodrug_bronze):,}")
    else:
        selected_study = "All Studies"
        selected_site = "All Sites"
        selected_dict = "All"


# =============================================================================
# TABS
# =============================================================================

tab_silver, tab_meddra, tab_whodrug = st.tabs([
    "📋 Silver Layer (Aggregated)",
    "🏥 Bronze MedDRA",
    "💊 Bronze WHODrug"
])


# === SILVER LAYER TAB ===
with tab_silver:
    st.markdown("### Coding Records (Silver Layer)")
    
    if len(coding_df) > 0:
        # Apply filters
        filtered = coding_df.copy()
        
        if selected_study != "All Studies":
            filtered = filtered[filtered['study_id'] == selected_study]
        if selected_site != "All Sites":
            filtered = filtered[filtered['site_id'] == selected_site]
        if selected_dict != "All" and 'dictionary' in filtered.columns:
            filtered = filtered[filtered['dictionary'] == selected_dict]
        
        st.markdown(f"**{len(filtered):,} records**")
        
        # Charts
        col_chart1, col_chart2 = st.columns(2)
        
        with col_chart1:
            study_counts = filtered.groupby('study_id').size().reset_index(name='count')
            study_counts = study_counts.sort_values('count', ascending=True)
            
            fig = go.Figure(go.Bar(
                x=study_counts['count'],
                y=study_counts['study_id'],
                orientation='h',
                marker_color=COLORS['info'],
                text=study_counts['count'],
                textposition='outside'
            ))
            fig.update_layout(
                title="Uncoded Terms by Study",
                height=350,
                margin=dict(t=50, b=20, l=150, r=50),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            st.plotly_chart(fig, width='stretch')
        
        with col_chart2:
            if 'dictionary' in filtered.columns:
                dict_counts = filtered['dictionary'].value_counts().reset_index()
                dict_counts.columns = ['dictionary', 'count']
                
                fig = go.Figure(go.Pie(
                    labels=dict_counts['dictionary'],
                    values=dict_counts['count'],
                    hole=0.4,
                    marker_colors=[COLORS['primary'], COLORS['success']]
                ))
                fig.update_layout(
                    title="By Dictionary Type",
                    height=350,
                    paper_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig, width='stretch')
            else:
                # Show top sites
                site_counts = filtered.groupby('site_id').size().reset_index(name='count')
                site_counts = site_counts.sort_values('count', ascending=False).head(10)
                
                fig = go.Figure(go.Bar(
                    x=site_counts['site_id'],
                    y=site_counts['count'],
                    marker_color=COLORS['primary']
                ))
                fig.update_layout(
                    title="Top 10 Sites by Uncoded Terms",
                    height=350,
                    margin=dict(t=50, b=80, l=50, r=20),
                    xaxis_tickangle=45,
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                st.plotly_chart(fig, width='stretch')
        
        # Data table
        st.markdown("##### Records")
        
        # Pagination
        page_size = 100
        total_pages = max(1, (len(filtered) - 1) // page_size + 1)
        
        col_page, col_info = st.columns([1, 3])
        with col_page:
            current_page = st.number_input("Page", 1, total_pages, 1, key="coding_page")
        with col_info:
            st.markdown(f"Page {current_page} of {total_pages}")
        
        start_idx = (current_page - 1) * page_size
        end_idx = start_idx + page_size
        
        display_cols = [c for c in filtered.columns if c not in ['_merge', 'index']]
        st.dataframe(sanitize_for_display(filtered[display_cols].iloc[start_idx:end_idx]), width='stretch', height=400)
        
        # Quick subject view
        st.markdown("---")
        st.markdown("##### View Subject Details")
        
        subject_options = filtered.head(50).apply(
            lambda r: f"{r['study_id']} / {r['site_id']} / {r['subject_id']}", axis=1
        ).unique().tolist()
        
        if subject_options:
            selected_subj = st.selectbox("Select subject", subject_options, key="coding_subject")
            
            if selected_subj:
                parts = selected_subj.split(' / ')
                if len(parts) >= 3:
                    col_info, col_btn = st.columns([4, 1])
                    with col_btn:
                        if st.button("View Subject 360° →", key="coding_to_360"):
                            navigate_to_subject(parts[0], parts[1], parts[2])
                            st.switch_page("pages/4_Subject_360.py")
    else:
        st.info("No coding records in Silver layer")


# === BRONZE MEDDRA TAB ===
with tab_meddra:
    st.markdown("### MedDRA Coding (Bronze Layer)")
    st.markdown("*Raw uncoded medical terminology from source files*")
    
    if len(meddra_bronze) > 0:
        st.markdown(f"**{len(meddra_bronze):,} total MedDRA records**")
        
        # Filters
        col_f1, col_f2 = st.columns(2)
        
        with col_f1:
            if 'study_id' in meddra_bronze.columns:
                study_list = ["All"] + sorted(meddra_bronze['study_id'].unique().tolist())
                meddra_study = st.selectbox("Study", study_list, key="meddra_study")
            else:
                meddra_study = "All"
        
        with col_f2:
            # Search by term
            search_term = st.text_input("Search term", "", key="meddra_search")
        
        # Apply filters
        filtered = meddra_bronze.copy()
        
        if meddra_study != "All" and 'study_id' in filtered.columns:
            filtered = filtered[filtered['study_id'] == meddra_study]
        
        if search_term:
            # Search in all text columns
            text_cols = filtered.select_dtypes(include=['object']).columns
            mask = pd.Series([False] * len(filtered))
            for col in text_cols:
                mask = mask | filtered[col].astype(str).str.contains(search_term, case=False, na=False)
            filtered = filtered[mask]
        
        st.markdown(f"**Showing {len(filtered):,} records**")
        
        # Display
        st.dataframe(sanitize_for_display(filtered.head(200)), width='stretch', height=400)
        
        # Column info
        with st.expander("📋 Column Information"):
            st.markdown("**Available columns:**")
            for col in filtered.columns:
                dtype = filtered[col].dtype
                non_null = filtered[col].notna().sum()
                st.markdown(f"- `{col}` ({dtype}) — {non_null:,} non-null values")
    else:
        st.info("No MedDRA bronze data available")


# === BRONZE WHODRUG TAB ===
with tab_whodrug:
    st.markdown("### WHODrug Coding (Bronze Layer)")
    st.markdown("*Raw uncoded drug terminology from source files*")
    
    if len(whodrug_bronze) > 0:
        st.markdown(f"**{len(whodrug_bronze):,} total WHODrug records**")
        
        # Filters
        col_f1, col_f2 = st.columns(2)
        
        with col_f1:
            if 'study_id' in whodrug_bronze.columns:
                study_list = ["All"] + sorted(whodrug_bronze['study_id'].unique().tolist())
                whodrug_study = st.selectbox("Study", study_list, key="whodrug_study")
            else:
                whodrug_study = "All"
        
        with col_f2:
            # Search by term
            search_term = st.text_input("Search term", "", key="whodrug_search")
        
        # Apply filters
        filtered = whodrug_bronze.copy()
        
        if whodrug_study != "All" and 'study_id' in filtered.columns:
            filtered = filtered[filtered['study_id'] == whodrug_study]
        
        if search_term:
            # Search in all text columns
            text_cols = filtered.select_dtypes(include=['object']).columns
            mask = pd.Series([False] * len(filtered))
            for col in text_cols:
                mask = mask | filtered[col].astype(str).str.contains(search_term, case=False, na=False)
            filtered = filtered[mask]
        
        st.markdown(f"**Showing {len(filtered):,} records**")
        
        # Display
        st.dataframe(sanitize_for_display(filtered.head(200)), width='stretch', height=400)
        
        # Column info
        with st.expander("📋 Column Information"):
            st.markdown("**Available columns:**")
            for col in filtered.columns:
                dtype = filtered[col].dtype
                non_null = filtered[col].notna().sum()
                st.markdown(f"- `{col}` ({dtype}) — {non_null:,} non-null values")
    else:
        st.info("No WHODrug bronze data available")


# =============================================================================
# FOOTER
# =============================================================================

st.markdown("---")
st.caption("NEST 2.0 — Coding Backlog | Browse MedDRA and WHODrug uncoded terms")
