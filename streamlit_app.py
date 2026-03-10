"""
NEST 2.0 — Clinical Trial Data Intelligence Platform
Main Streamlit Application Entry Point (Dashboard v2.0)

Run with: streamlit run streamlit_app.py
"""

import streamlit as st
import sys
from pathlib import Path

# Ensure src is in the path for AI module imports
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.click_sound import inject_click_sound

# Page configuration - must be first Streamlit command
st.set_page_config(
    page_title="NEST 2.0 — Clinical Trial Intelligence",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Global click sound
inject_click_sound()

# Custom CSS for styling
st.markdown("""
<style>
    /* Main header styling */
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #E8EDF5;
        margin-bottom: 0.5rem;
    }
    
    /* Subheader styling */
    .sub-header {
        font-size: 1.1rem;
        color: #B0B8C4;
        margin-bottom: 2rem;
    }
    
    /* KPI card styling */
    .kpi-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 10px;
        padding: 1.5rem;
        color: white;
        text-align: center;
    }
    
    .kpi-value {
        font-size: 2.5rem;
        font-weight: 700;
    }
    
    .kpi-label {
        font-size: 0.9rem;
        color: rgba(255, 255, 255, 0.85);
        font-weight: 500;
    }
    
    /* Navigation cards */
    .nav-card {
        background: #1E2530;
        border: 1px solid #3D4654;
        border-radius: 10px;
        padding: 1rem;
        margin: 0.5rem 0;
        transition: all 0.2s;
        color: #E8EDF5;
    }
    .nav-card:hover {
        background: #2D3748;
        box-shadow: 0 4px 6px rgba(0,0,0,0.3);
    }
    
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* Button styling */
    div.stButton > button {
        border-radius: 8px;
    }
</style>
""", unsafe_allow_html=True)


def main():
    """Main application entry point."""
    
    # Sidebar
    with st.sidebar:
        st.image("https://img.icons8.com/fluency/96/hospital.png", width=80)
        st.markdown("## NEST 2.0")
        st.markdown("*Clinical Trial Intelligence*")
        st.markdown("---")
        
        st.markdown("### 🧭 Navigation")
        st.markdown("""
        **Dashboard v2.0** — Immersive Experience
        
        - 🏠 **Command Center** — Executive overview
        - 📚 **Study Deep Dive** — Study analysis
        - 📍 **Site Explorer** — Site performance
        - 👤 **Subject 360°** — Complete dossier
        - 🔴 **SAE Tracker** — Safety monitoring
        - 📝 **Query Monitor** — EDC quality
        - 📄 **Data Gaps** — Missing data
        - 💊 **Coding Backlog** — Medical coding
        """)
        
        st.markdown("---")
        st.markdown("### 📦 Data Layers")
        st.markdown("""
        - 🥇 **Gold** — Aggregated metrics
        - 🥈 **Silver** — Cleaned records  
        - 🥉 **Bronze** — Raw source data
        """)
        
        st.markdown("---")
        st.markdown("### ℹ️ About")
        st.markdown("""
        NEST 2.0 transforms clinical trial data into actionable insights 
        using a Data Quality Index (DQI) and signal-based alerting.
        
        **v2.0** — Multi-layer drill-down experience with AI.
        """)
        
        st.markdown("---")
        st.caption("Built for Novartis Hackathon 2026")
    
    # Main content
    st.markdown('<p class="main-header">🏥 NEST 2.0 Dashboard</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Real-Time Operational Dataflow Metrics for Clinical Trials</p>', unsafe_allow_html=True)
    
    # Welcome message
    st.markdown("""
    Welcome to **NEST 2.0** — your unified view of clinical trial data quality.
    
    ### 🚀 Getting Started
    
    Select a page from the **sidebar** to begin exploring:
    
    | Page | Description | Best For |
    |------|-------------|----------|
    | 📊 **Command Center** | High-level KPIs, study comparisons | Study Leads, Management |
    | 📍 **Site Explorer** | Site ranking, AI prioritization | CRAs, Site Monitors |
    | 👤 **Subject 360°** | Individual subject analysis | Data Managers |
    | 🚨 **SAE Tracker** | Safety monitoring | Operations, Safety |
    
    ---
    
    ### 📈 Data Summary
    """)
    
    # Quick data summary
    try:
        from src.visualization.utils.data_loader import load_study_metrics, load_subject_metrics
        
        studies = load_study_metrics()
        subjects = load_subject_metrics()
        
        if not studies.empty and not subjects.empty:
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("Studies", f"{len(studies):,}")
            with col2:
                st.metric("Subjects", f"{len(subjects):,}")
            with col3:
                avg_dqi = subjects['dqi_score'].mean()
                st.metric("Avg DQI", f"{avg_dqi:.1f}")
            with col4:
                flagged = subjects['any_signal'].sum()
                pct = (flagged / len(subjects)) * 100
                st.metric("Subjects Flagged", f"{flagged:,} ({pct:.1f}%)")
        else:
            st.warning("⚠️ Could not load data. Please check that Gold layer files exist.")
            
    except Exception as e:
        st.error(f"Error loading data: {e}")
        st.info("Navigate to a specific page to see detailed error messages.")
    
    st.markdown("---")
    st.markdown("""
    ### 🤖 AI Features (Powered by Gemini)
    
    - **Site Health Summary** — AI-generated analysis of site performance
    - **Subject Prioritization** — AI ranks flagged subjects by urgency
    - **Coming Soon:** Natural language queries, automated recommendations
    """)


if __name__ == "__main__":
    main()
