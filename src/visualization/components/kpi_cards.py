"""
NEST 2.0 — KPI Card Components
Reusable metric card components for dashboards.
"""

import streamlit as st


def render_kpi_card(value: str, label: str, delta: str = None, delta_color: str = "normal"):
    """
    Render a single KPI metric card.
    
    Args:
        value: The main metric value to display
        label: Label describing the metric
        delta: Optional delta/change value
        delta_color: Color for delta ("normal", "inverse", "off")
    """
    st.metric(
        label=label,
        value=value,
        delta=delta,
        delta_color=delta_color
    )


def render_kpi_row(metrics: list[dict], columns: int = None):
    """
    Render a row of KPI cards.
    
    Args:
        metrics: List of dicts with keys: value, label, delta (optional), delta_color (optional)
        columns: Number of columns (defaults to len(metrics))
    
    Example:
        render_kpi_row([
            {"value": "23", "label": "Studies"},
            {"value": "97.3", "label": "Avg DQI", "delta": "+2.1"},
            {"value": "57,997", "label": "Subjects"},
        ])
    """
    if columns is None:
        columns = len(metrics)
    
    cols = st.columns(columns)
    
    for i, metric in enumerate(metrics):
        with cols[i % columns]:
            render_kpi_card(
                value=metric.get("value", "—"),
                label=metric.get("label", ""),
                delta=metric.get("delta"),
                delta_color=metric.get("delta_color", "normal")
            )


def render_colored_kpi(value: str, label: str, color: str = "#667eea"):
    """
    Render a colored KPI card using custom HTML.
    
    Args:
        value: The main metric value
        label: Label for the metric
        color: Background color (hex or CSS color)
    """
    st.markdown(f"""
    <div style="
        background: {color};
        border-radius: 10px;
        padding: 1rem;
        text-align: center;
        color: white;
        margin-bottom: 1rem;
    ">
        <div style="font-size: 2rem; font-weight: 700;">{value}</div>
        <div style="font-size: 0.9rem; font-weight: 500;">{label}</div>
    </div>
    """, unsafe_allow_html=True)


def render_dqi_badge(score: float) -> str:
    """
    Return HTML for a DQI score badge with appropriate color.
    
    Args:
        score: DQI score (0-100)
    
    Returns:
        HTML string for the badge
    """
    if score >= 90:
        color = "#28a745"  # Green
        text = "Excellent"
    elif score >= 75:
        color = "#ffc107"  # Yellow
        text = "Good"
    elif score >= 50:
        color = "#fd7e14"  # Orange
        text = "Needs Attention"
    else:
        color = "#dc3545"  # Red
        text = "Critical"
    
    return f"""
    <span style="
        background: {color};
        color: white;
        padding: 0.25rem 0.75rem;
        border-radius: 20px;
        font-size: 0.85rem;
        font-weight: 600;
    ">
        {score:.1f} — {text}
    </span>
    """


def render_signal_badge(signal_name: str, is_active: bool = True) -> str:
    """
    Return HTML for a signal badge.
    
    Args:
        signal_name: Display name of the signal
        is_active: Whether the signal is active
    
    Returns:
        HTML string for the badge
    """
    if not is_active:
        return ""
    
    # Determine color based on signal type
    if "safety" in signal_name.lower() or "critical" in signal_name.lower():
        color = "#dc3545"  # Red
    elif "overdue" in signal_name.lower() or "attention" in signal_name.lower() or "queries" in signal_name.lower():
        color = "#fd7e14"  # Orange
    else:
        color = "#ffc107"  # Yellow
    
    return f"""
    <span style="
        background: {color};
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 15px;
        font-size: 0.8rem;
        margin-right: 0.5rem;
        display: inline-block;
        margin-bottom: 0.25rem;
    ">
        {signal_name}
    </span>
    """


def render_progress_bar(value: float, max_value: float = 100, label: str = "", color: str = "#667eea"):
    """
    Render a progress bar.
    
    Args:
        value: Current value
        max_value: Maximum value (for percentage calculation)
        label: Optional label
        color: Bar color
    """
    pct = min((value / max_value) * 100, 100) if max_value > 0 else 0
    
    st.markdown(f"""
    <div style="margin-bottom: 0.5rem;">
        <div style="display: flex; justify-content: space-between; margin-bottom: 0.25rem;">
            <span style="font-size: 0.85rem; color: #E8EDF5;">{label}</span>
            <span style="font-size: 0.85rem; font-weight: 600; color: #E8EDF5;">{value:.0f}</span>
        </div>
        <div style="
            background: #3D4654;
            border-radius: 5px;
            height: 8px;
            overflow: hidden;
        ">
            <div style="
                background: {color};
                width: {pct}%;
                height: 100%;
                border-radius: 5px;
            "></div>
        </div>
    </div>
    """, unsafe_allow_html=True)
