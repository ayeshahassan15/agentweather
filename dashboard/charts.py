# All charts in one style: thin lines, light grid, one colour per meaning.
import plotly.graph_objects as go

BLUE = "#257de0"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
DIVERGING = [[0, "#257de0"], [0.5, "#efefef"], [1, "#ec4647"]]


def _style(fig, title, height, unit=""):
    fig.update_layout(
        title={"text": title, "font": {"size": 15, "color": INK}, "x": 0, "xanchor": "left"},
        height=height, margin={"l": 8, "r": 16, "t": 64, "b": 8},
        plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", font={"color": MUTED, "size": 12},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0}, hovermode="x unified",
        bargap=0.25,
    )
    fig.update_xaxes(gridcolor=GRID, showgrid=False, linecolor="#c2c2c2")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, ticksuffix=f" {unit}" if unit else "")
    return fig


def past_and_forecast(past, future, title, unit, is_angle=False):
    """Past values (grey) and forecasts (blue) on one time axis."""
    mode = "markers" if is_angle else "lines"   # a line between 359° and 1° would mislead
    shape = {"width": 2}
    fig = go.Figure()
    fig.add_scatter(x=past.index, y=past, name="Last 24 hours", mode=mode, line={**shape, "color": MUTED},
                    marker={"size": 6, "color": MUTED}, hovertemplate="%{y:.1f}")
    fig.add_scatter(x=future.index, y=future, name="Forecast", mode=mode, line={**shape, "color": BLUE},
                    marker={"size": 6, "color": BLUE}, hovertemplate="%{y:.1f}")
    _style(fig, title, 250, unit)
    if is_angle:
        fig.update_yaxes(range=[0, 360], tickvals=[0, 90, 180, 270, 360],
                         ticktext=["N", "E", "S", "W", "N"], ticksuffix="")
    elif min(past.min(), future.min()) >= 0:
        fig.update_yaxes(rangemode="tozero" if past.max() < 15 else "normal")
    if title == "Rain":   # a dry day is a flat line at 0: show 0 to 1 mm, not -1 to 1
        fig.update_yaxes(range=[0, max(1, past.max() * 1.1, future.max() * 1.1)])
    return fig


def lines(series, title, unit="", height=300):
    """series: {name: pandas Series}, at most two."""
    fig = go.Figure()
    colors = (MUTED, BLUE) if len(series) > 1 else (BLUE,)
    for (name, s), color in zip(series.items(), colors):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line={"width": 2, "color": color},
                        hovertemplate="%{y:.1f}")
    _style(fig, title, height, unit)
    fig.update_layout(showlegend=len(series) > 1)
    return fig


def bars(x, y, title, unit="", height=300, horizontal=False):
    fig = go.Figure()
    if horizontal:
        fig.add_bar(y=x, x=y, orientation="h", marker={"color": BLUE, "cornerradius": 4},
                    hovertemplate="%{x:.3g}<extra></extra>")
    else:
        fig.add_bar(x=x, y=y, marker={"color": BLUE, "cornerradius": 4},
                    hovertemplate="%{y:.3g}<extra></extra>")
    _style(fig, title, height)
    fig.update_layout(hovermode="closest", showlegend=False)
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
        fig.update_xaxes(showgrid=True, ticksuffix=f" {unit}" if unit else "")
    else:
        fig.update_yaxes(ticksuffix=f" {unit}" if unit else "")
    return fig


def drift_bars(table, title):
    """Score divided by threshold. Everything right of the line at 1 is drift."""
    ratio = table["score"] / table["threshold"]
    colors = ["#dc3c3d" if r > 1 else "#9dc8f7" for r in ratio]
    fig = go.Figure(go.Bar(
        y=table["name"], x=ratio, orientation="h", marker={"color": colors, "cornerradius": 4},
        text=["⚠ Drift" if r > 1 else "" for r in ratio], textposition="outside",
        customdata=table[["score", "threshold"]], cliponaxis=False,
        hovertemplate="score %{customdata[0]:.2f}, threshold %{customdata[1]:.2f}<extra></extra>"))
    _style(fig, title, 340)
    fig.add_vline(x=1, line={"color": INK, "width": 1, "dash": "dash"},
                  annotation_text="threshold", annotation_position="top")
    fig.update_layout(hovermode="closest", showlegend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    fig.update_xaxes(showgrid=True, range=[0, max(1.3, ratio.max() * 1.25)], title="score ÷ threshold")
    return fig


def correlation(corr, title):
    fig = go.Figure(go.Heatmap(
        z=corr, x=corr.columns, y=corr.index, zmin=-1, zmax=1, colorscale=DIVERGING, xgap=2, ygap=2,
        text=corr.round(2), texttemplate="%{text}", hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
    _style(fig, title, 480)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(autorange="reversed", automargin=True)
    return fig
