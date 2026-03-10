"""
NEST 2.0 — AI Assistant (Dashboard v2.0)
Natural Language Data Query Interface powered by Google Gemini
"""

import streamlit as st
import pandas as pd
import sys
from pathlib import Path
from typing import Dict, Any, Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Import data loaders
from src.visualization.utils.data_loader import (
    load_study_metrics, load_subject_metrics, load_site_metrics,
    sanitize_for_display
)
from src.visualization.utils.navigation import init_session_state

# AI Module imports
AI_AVAILABLE = False
AI_IMPORT_ERROR = None

try:
    from src.ai import get_gemini_client
    from src.ai.prompts import NATURAL_LANGUAGE_QUERY_PROMPT, QUERY_RESPONSE_PROMPT
    AI_AVAILABLE = True
except ImportError as e:
    AI_IMPORT_ERROR = str(e)

# Page config
st.set_page_config(
    page_title="AI Assistant — NEST 2.0",
    page_icon="🤖",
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
def load_all_data():
    """Load all required data for the AI Assistant."""
    studies = load_study_metrics()
    subjects = load_subject_metrics()
    sites = load_site_metrics()
    return studies, subjects, sites


# =============================================================================
# QUERY EXECUTION ENGINE
# =============================================================================

def execute_query(parsed_query: Dict[str, Any], studies_df: pd.DataFrame, 
                  sites_df: pd.DataFrame, subjects_df: pd.DataFrame) -> tuple:
    """
    Execute a parsed query against the data.
    
    Returns:
        Tuple of (result_df, summary_text)
    """
    entity_type = parsed_query.get('entity_type', 'subject')
    intent = parsed_query.get('intent', 'list_entities')
    filters = parsed_query.get('filters', {})
    metrics = parsed_query.get('metrics', [])
    sort_by = parsed_query.get('sort_by')
    sort_order = parsed_query.get('sort_order', 'desc')
    limit = parsed_query.get('limit', 10)
    aggregation = parsed_query.get('aggregation', 'none')
    
    # Select the appropriate dataframe
    if entity_type == 'study':
        df = studies_df.copy()
        id_col = 'study_id'
    elif entity_type == 'site':
        df = sites_df.copy()
        id_col = 'site_id'
    else:  # subject
        df = subjects_df.copy()
        id_col = 'subject_id'
    
    if df.empty:
        return pd.DataFrame(), "No data available for this query."
    
    # Apply filters
    for col, condition in filters.items():
        if col not in df.columns:
            continue
            
        if isinstance(condition, dict):
            # Handle comparison operators
            if 'lt' in condition:
                df = df[df[col] < condition['lt']]
            if 'lte' in condition:
                df = df[df[col] <= condition['lte']]
            if 'gt' in condition:
                df = df[df[col] > condition['gt']]
            if 'gte' in condition:
                df = df[df[col] >= condition['gte']]
            if 'eq' in condition:
                df = df[df[col] == condition['eq']]
            if 'ne' in condition:
                df = df[df[col] != condition['ne']]
        elif isinstance(condition, bool):
            df = df[df[col] == condition]
        elif isinstance(condition, str):
            # Robustness: handle string operators that Gemini may produce
            # e.g. "> 30", "< 80", ">= 5", "<= 100", "== 50"
            import re as _re
            m = _re.match(r'^\s*(>=|<=|>|<|==|!=)\s*([\d.]+)\s*$', condition)
            if m:
                op, val = m.group(1), float(m.group(2))
                op_map = {'>': '__gt__', '<': '__lt__', '>=': '__ge__',
                          '<=': '__le__', '==': '__eq__', '!=': '__ne__'}
                df = df[getattr(df[col], op_map[op])(val)]
            else:
                df = df[df[col] == condition]
        elif isinstance(condition, (int, float)):
            df = df[df[col] == condition]
    
    # Handle aggregation
    if aggregation != 'none' and metrics:
        if aggregation == 'count':
            result = pd.DataFrame({'count': [len(df)]})
            summary = f"Total count: {len(df)}"
            return result, summary
        elif aggregation == 'avg' and metrics:
            metric_col = metrics[0] if metrics else 'dqi_score'
            if metric_col in df.columns:
                avg_val = df[metric_col].mean()
                result = pd.DataFrame({metric_col: [avg_val]})
                summary = f"Average {metric_col}: {avg_val:.2f}"
                return result, summary
        elif aggregation == 'sum' and metrics:
            metric_col = metrics[0] if metrics else 'open_queries'
            if metric_col in df.columns:
                sum_val = df[metric_col].sum()
                result = pd.DataFrame({metric_col: [sum_val]})
                summary = f"Total {metric_col}: {sum_val:,.0f}"
                return result, summary
    
    # Select columns
    if metrics:
        # Always include the ID column
        display_cols = [id_col] + [m for m in metrics if m in df.columns and m != id_col]
    else:
        # Default columns based on entity type
        if entity_type == 'study':
            display_cols = ['study_id', 'avg_dqi_score', 'subject_count', 'site_count', 'flagged_count']
        elif entity_type == 'site':
            display_cols = ['site_id', 'study_id', 'avg_dqi_score', 'subject_count', 'flagged_count', 'total_open_queries']
        else:
            display_cols = ['subject_id', 'site_id', 'study_id', 'dqi_score', 'any_signal', 'open_queries', 'sae_issues']
        
        display_cols = [c for c in display_cols if c in df.columns]
    
    # Apply sorting
    if sort_by and sort_by in df.columns:
        ascending = sort_order == 'asc'
        df = df.sort_values(by=sort_by, ascending=ascending)
    elif 'dqi_score' in df.columns:
        df = df.sort_values(by='dqi_score', ascending=(sort_order == 'asc'))
    elif 'avg_dqi_score' in df.columns:
        df = df.sort_values(by='avg_dqi_score', ascending=(sort_order == 'asc'))
    
    # Apply limit
    if limit and limit > 0:
        df = df.head(limit)
    
    # Select columns for display
    result_df = df[display_cols] if display_cols else df
    
    # Generate summary
    summary_lines = [f"Found {len(result_df)} {entity_type}(s)"]
    if filters:
        summary_lines.append(f"Filters applied: {filters}")
    
    # Add some statistics to summary
    if 'dqi_score' in result_df.columns:
        summary_lines.append(f"DQI range: {result_df['dqi_score'].min():.1f} - {result_df['dqi_score'].max():.1f}")
    elif 'avg_dqi_score' in result_df.columns:
        summary_lines.append(f"Avg DQI range: {result_df['avg_dqi_score'].min():.1f} - {result_df['avg_dqi_score'].max():.1f}")
    
    # Convert to markdown table for AI
    summary_lines.append("\nData:\n" + result_df.to_markdown(index=False))
    
    return result_df, "\n".join(summary_lines)


# =============================================================================
# EXAMPLE QUERIES
# =============================================================================

EXAMPLE_QUERIES = [
    "Which sites have the most overdue signatures?",
    "Show me all subjects with critical DQI scores below 50",
    "What's the average DQI across all studies?",
    "List the top 10 worst performing sites",
    "How many subjects have safety alerts?",
    "Which study has the most open queries?",
    "Show subjects with SAE issues in Study 17",
    "List sites with more than 50 subjects",
    "What are the top 5 sites by flagged subject count?",
    "Show me studies with average DQI below 90"
]


# =============================================================================
# MAIN PAGE
# =============================================================================

st.markdown("# 🤖 AI Assistant")
st.markdown("*Ask questions about your clinical trial data in natural language*")

# Load data
try:
    studies_df, subjects_df, sites_df = load_all_data()
    data_loaded = True
except Exception as e:
    st.error(f"⚠️ Error loading data: {str(e)}")
    data_loaded = False

# Sidebar with data summary
with st.sidebar:
    st.markdown("### 📊 Available Data")
    if data_loaded:
        st.metric("Studies", len(studies_df))
        st.metric("Sites", len(sites_df))
        st.metric("Subjects", len(subjects_df))
    
    st.markdown("---")
    st.markdown("### 💡 Example Questions")
    st.markdown("*Click to try:*")
    
    for i, example in enumerate(EXAMPLE_QUERIES[:5]):
        if st.button(f"📝 {example[:40]}...", key=f"example_{i}", help=example):
            st.session_state['ai_query_input'] = example

st.markdown("---")

# Check AI availability
if not AI_AVAILABLE:
    st.error(f"⚠️ AI features unavailable: {AI_IMPORT_ERROR}")
    st.info("Please ensure the AI module is properly installed and configured.")
    st.stop()

# Initialize Gemini client (singleton — survives Streamlit reruns)
client = get_gemini_client()

if not client.is_available():
    st.warning("⚠️ Gemini API key not configured. Please add `GEMINI_API_KEY` to `.streamlit/secrets.toml`")
    
    with st.expander("ℹ️ How to configure", expanded=True):
        st.code("""
# .streamlit/secrets.toml
GEMINI_API_KEY = "your-api-key-here"
        """)
    st.stop()

# Main chat interface
st.markdown("### 💬 Ask a Question")

# Initialize chat history
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []

# Query input
query_input = st.text_input(
    "Type your question here:",
    value=st.session_state.get('ai_query_input', ''),
    placeholder="e.g., Which sites have the most overdue signatures?",
    key="query_text_input"
)

# Clear the preset query after it's been used
if 'ai_query_input' in st.session_state:
    del st.session_state['ai_query_input']

col_submit, col_clear = st.columns([1, 4])

with col_submit:
    submit_query = st.button("🔍 Ask AI", type="primary", width='stretch')

with col_clear:
    if st.button("🗑️ Clear History"):
        st.session_state.chat_history = []
        st.rerun()

# Process query
if submit_query and query_input and data_loaded:
    with st.spinner("🔄 Processing your question..."):
        # Step 1: Parse the query
        parsed = client.parse_natural_language_query(NATURAL_LANGUAGE_QUERY_PROMPT, query_input)
        
        if 'error' in parsed:
            st.error(f"⚠️ {parsed['error']}")
        else:
            # Step 2: Execute the query
            result_df, data_summary = execute_query(parsed, studies_df, sites_df, subjects_df)
            
            # Step 3: Generate natural language response
            ai_response = client.generate_query_response(QUERY_RESPONSE_PROMPT, query_input, data_summary)
            
            # Add to chat history
            st.session_state.chat_history.append({
                'query': query_input,
                'parsed': parsed,
                'response': ai_response,
                'data': result_df
            })

# Display chat history
if st.session_state.chat_history:
    st.markdown("---")
    st.markdown("### 📜 Conversation")
    
    for i, chat in enumerate(reversed(st.session_state.chat_history)):
        # User query
        st.markdown(
            f"""
            <div style="background: #1e3a5f; padding: 15px; border-radius: 10px; margin: 10px 0;">
                <p style="color: #7db3ff; font-size: 12px; margin: 0;">You asked:</p>
                <p style="color: #ffffff; margin: 5px 0 0 0; font-size: 16px;">{chat['query']}</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        
        # AI response
        st.markdown(
            """
            <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                        padding: 15px; border-radius: 10px; border-left: 4px solid #00d4ff; margin: 10px 0;">
                <p style="color: #a0a0a0; font-size: 12px; margin-bottom: 10px;">
                    🤖 AI Response
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )
        st.markdown(chat['response'])
        
        # Show data table if available
        if chat['data'] is not None and not chat['data'].empty and len(chat['data']) > 1:
            with st.expander(f"📊 View Data ({len(chat['data'])} rows)", expanded=False):
                st.dataframe(sanitize_for_display(chat['data']), width='stretch')
        
        # Show parsed query for transparency
        with st.expander("🔍 Query Details", expanded=False):
            st.json(chat['parsed'])
        
        st.markdown("---")

else:
    # Welcome message
    st.markdown("---")
    st.markdown(
        """
        <div style="background: linear-gradient(135deg, #0d1117 0%, #161b22 100%); 
                    padding: 30px; border-radius: 15px; text-align: center; margin: 20px 0;">
            <h3 style="color: #58a6ff; margin-bottom: 15px;">👋 Welcome to the AI Assistant</h3>
            <p style="color: #8b949e; font-size: 16px; margin-bottom: 20px;">
                Ask questions about your clinical trial data using natural language.<br/>
                I can help you find sites, subjects, and metrics across your studies.
            </p>
            <p style="color: #6e7681; font-size: 14px;">
                Try one of the example questions from the sidebar, or type your own!
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )
    
    # Quick action buttons
    st.markdown("### 🚀 Quick Questions")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("📉 Show worst performing sites", width='stretch'):
            st.session_state['ai_query_input'] = "List the top 10 worst performing sites by DQI score"
            st.rerun()
        
        if st.button("⚠️ Find subjects with safety alerts", width='stretch'):
            st.session_state['ai_query_input'] = "Show me subjects that have safety alerts"
            st.rerun()
        
        if st.button("📊 Average DQI by study", width='stretch'):
            st.session_state['ai_query_input'] = "What is the average DQI score for each study?"
            st.rerun()
    
    with col2:
        if st.button("🔴 Critical DQI subjects", width='stretch'):
            st.session_state['ai_query_input'] = "List subjects with critical DQI scores below 50"
            st.rerun()
        
        if st.button("📝 Sites with most queries", width='stretch'):
            st.session_state['ai_query_input'] = "Which sites have the most open queries?"
            st.rerun()
        
        if st.button("🏥 Largest sites by subject count", width='stretch'):
            st.session_state['ai_query_input'] = "Show the top 10 sites with the most subjects"
            st.rerun()


# Footer
st.markdown("---")
st.caption("🤖 Powered by Google Gemini | Responses are based on actual data from your NEST 2.0 dashboard")
