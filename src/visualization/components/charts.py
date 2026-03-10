"""
NEST 2.0 — Chart Components
Reusable Plotly chart helpers for dashboards.
"""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd


# Color palette
COLORS = {
    'primary': '#667eea',
    'secondary': '#764ba2',
    'success': '#28a745',
    'warning': '#ffc107',
    'danger': '#dc3545',
    'info': '#17a2b8',
    'light': '#f8f9fa',
    'dark': '#343a40'
}

# DQI color scale
DQI_COLORS = [
    [0.0, '#dc3545'],    # Red (0-50)
    [0.5, '#fd7e14'],    # Orange (50)
    [0.75, '#ffc107'],   # Yellow (75)
    [0.9, '#28a745'],    # Green (90)
    [1.0, '#20c997']     # Teal (100)
]


def bar_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    title: str = "",
    color: str = None,
    orientation: str = "v",
    height: int = 400,
    color_discrete_sequence: list = None
) -> go.Figure:
    """
    Create a bar chart.
    
    Args:
        df: DataFrame with data
        x: Column for x-axis
        y: Column for y-axis
        title: Chart title
        color: Column for color grouping
        orientation: 'v' for vertical, 'h' for horizontal
        height: Chart height in pixels
        color_discrete_sequence: Custom color palette
    """
    if color_discrete_sequence is None:
        color_discrete_sequence = [COLORS['primary'], COLORS['secondary'], COLORS['info']]
    
    fig = px.bar(
        df,
        x=x,
        y=y,
        color=color,
        orientation=orientation,
        title=title,
        color_discrete_sequence=color_discrete_sequence,
        height=height
    )
    
    fig.update_layout(
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_x=0.5,
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=50, l=50, r=50)
    )
    
    fig.update_xaxes(showgrid=False, tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig


def horizontal_bar_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    title: str = "",
    color_column: str = None,
    height: int = 400
) -> go.Figure:
    """
    Create a horizontal bar chart sorted by value.
    """
    df_sorted = df.sort_values(x, ascending=True)
    
    if color_column and color_column in df.columns:
        colors = df_sorted[color_column].tolist()
    else:
        colors = COLORS['primary']
    
    fig = go.Figure(go.Bar(
        x=df_sorted[x],
        y=df_sorted[y],
        orientation='h',
        marker_color=colors
    ))
    
    fig.update_layout(
        title=title,
        title_x=0.5,
        height=height,
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=50, l=100, r=50)
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(showgrid=False, tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig


def scatter_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    size: str = None,
    color: str = None,
    hover_name: str = None,
    title: str = "",
    height: int = 400
) -> go.Figure:
    """
    Create a scatter/bubble chart.
    """
    fig = px.scatter(
        df,
        x=x,
        y=y,
        size=size,
        color=color,
        hover_name=hover_name,
        title=title,
        height=height,
        color_continuous_scale='RdYlGn'
    )
    
    fig.update_layout(
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_x=0.5,
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=50, l=50, r=50)
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig


def pie_chart(
    df: pd.DataFrame,
    values: str,
    names: str,
    title: str = "",
    height: int = 400,
    hole: float = 0.4
) -> go.Figure:
    """
    Create a pie/donut chart.
    """
    fig = px.pie(
        df,
        values=values,
        names=names,
        title=title,
        height=height,
        hole=hole,
        color_discrete_sequence=px.colors.qualitative.Set2
    )
    
    fig.update_layout(
        title_x=0.5,
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=50, l=50, r=50)
    )
    
    fig.update_traces(textposition='inside', textinfo='percent+label', textfont=dict(color='#333333'))
    
    return fig


def heatmap(
    df: pd.DataFrame,
    x: str,
    y: str,
    z: str,
    title: str = "",
    height: int = 500,
    color_scale: str = "RdYlGn"
) -> go.Figure:
    """
    Create a heatmap.
    """
    # Pivot the data if needed
    if len(df.columns) == 3:
        pivot_df = df.pivot(index=y, columns=x, values=z)
    else:
        pivot_df = df
    
    fig = go.Figure(data=go.Heatmap(
        z=pivot_df.values,
        x=pivot_df.columns.tolist(),
        y=pivot_df.index.tolist(),
        colorscale=color_scale,
        hoverongaps=False
    ))
    
    fig.update_layout(
        title=title,
        title_x=0.5,
        height=height,
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=100, l=100, r=50)
    )
    
    fig.update_xaxes(tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig


def histogram(
    df: pd.DataFrame,
    x: str,
    title: str = "",
    nbins: int = 20,
    height: int = 400,
    color: str = None
) -> go.Figure:
    """
    Create a histogram.
    """
    if color is None:
        color = COLORS['primary']
    
    fig = px.histogram(
        df,
        x=x,
        nbins=nbins,
        title=title,
        height=height,
        color_discrete_sequence=[color]
    )
    
    fig.update_layout(
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_x=0.5,
        title_font=dict(color='#333333'),
        bargap=0.1,
        margin=dict(t=50, b=50, l=50, r=50)
    )
    
    fig.update_xaxes(showgrid=False, tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig


def radar_chart(
    categories: list,
    values: list,
    title: str = "",
    max_value: float = 100,
    height: int = 400
) -> go.Figure:
    """
    Create a radar/spider chart for DQI components.
    
    Args:
        categories: List of category names
        values: List of values (same length as categories)
        title: Chart title
        max_value: Maximum value for normalization
        height: Chart height
    """
    # Normalize values (invert so lower issues = better)
    # For DQI components, higher raw values are worse, so we invert
    normalized = [max(0, 100 - (v / max_value * 100)) for v in values]
    
    # Close the radar chart
    categories = categories + [categories[0]]
    normalized = normalized + [normalized[0]]
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatterpolar(
        r=normalized,
        theta=categories,
        fill='toself',
        fillcolor='rgba(102, 126, 234, 0.3)',
        line=dict(color=COLORS['primary'], width=2),
        name='DQI Components'
    ))
    
    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                tickvals=[25, 50, 75, 100],
                ticktext=['Poor', 'Fair', 'Good', 'Excellent'],
                tickfont=dict(color='#333333')
            ),
            angularaxis=dict(
                tickfont=dict(color='#333333')
            )
        ),
        showlegend=False,
        title=title,
        title_x=0.5,
        height=height,
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_font=dict(color='#333333'),
        margin=dict(t=80, b=50, l=80, r=80)
    )
    
    return fig


def gauge_chart(
    value: float,
    title: str = "DQI Score",
    min_value: float = 0,
    max_value: float = 100,
    height: int = 250
) -> go.Figure:
    """
    Create a gauge chart for DQI score.
    """
    # Determine color based on value
    if value >= 90:
        bar_color = COLORS['success']
    elif value >= 75:
        bar_color = COLORS['warning']
    elif value >= 50:
        bar_color = '#fd7e14'
    else:
        bar_color = COLORS['danger']
    
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        title={'text': title, 'font': {'size': 16, 'color': '#333333'}},
        number={'font': {'color': '#333333'}},
        gauge={
            'axis': {'range': [min_value, max_value], 'tickwidth': 1, 'tickcolor': '#333333', 'tickfont': {'color': '#333333'}},
            'bar': {'color': bar_color},
            'bgcolor': 'white',
            'steps': [
                {'range': [0, 50], 'color': '#ffebee'},
                {'range': [50, 75], 'color': '#fff3e0'},
                {'range': [75, 90], 'color': '#fffde7'},
                {'range': [90, 100], 'color': '#e8f5e9'}
            ],
            'threshold': {
                'line': {'color': 'black', 'width': 2},
                'thickness': 0.75,
                'value': value
            }
        }
    ))
    
    fig.update_layout(
        height=height,
        paper_bgcolor='white',
        font=dict(color='#333333'),
        margin=dict(t=50, b=20, l=30, r=30)
    )
    
    return fig


def line_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    color: str = None,
    title: str = "",
    height: int = 400
) -> go.Figure:
    """
    Create a line chart.
    """
    fig = px.line(
        df,
        x=x,
        y=y,
        color=color,
        title=title,
        height=height,
        markers=True
    )
    
    fig.update_layout(
        plot_bgcolor='white',
        paper_bgcolor='white',
        font=dict(family="Arial, sans-serif", color='#333333'),
        title_x=0.5,
        title_font=dict(color='#333333'),
        margin=dict(t=50, b=50, l=50, r=50)
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    fig.update_yaxes(showgrid=True, gridcolor='#f0f0f0', tickfont=dict(color='#333333'), title_font=dict(color='#333333'))
    
    return fig
