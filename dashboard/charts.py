# All charts in one style: thin lines, light grid, one colour per meaning:
# blue = forecast (or the best), grey = measured, pale grey = everything else, red = drift.
# The charts have no background, because they sit on white cards.
import pandas as pd
import plotly.graph_objects as go

BLUE, GREY, PALE, RED = "#1c74a8", "#68707f", "#c3ced7", "#c8372d"
INK, MUTED, GRID, AXIS = "#191e23", "#5c676f", "#e1e7eb", "#8a93a3"
CLEAR = "rgba(0,0,0,0)"
DIVERGING = [[0, "#5b9bd5"], [0.5, "#f3f6fa"], [1, "#eb9a5b"]]


def _style(fig, height, unit=""):
    fig.update_layout(
        height=height, margin={"l": 0, "r": 8, "t": 12, "b": 0}, plot_bgcolor=CLEAR, paper_bgcolor=CLEAR,
        font={"color": MUTED, "size": 13, "family": "Hanken Grotesk, sans-serif"}, hoverlabel={"bgcolor": "#1b2025", "font": {"color": "#ffffff"}}, hovermode="x unified", bargap=0.2,
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, automargin=True, fixedrange=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True, nticks=5,
                     ticksuffix=f" {unit}" if unit else "")
    return fig


def past_and_forecast(past, future, unit, is_rain=False, error=None, limit=None, is_angle=False):
    """Past values (grey) and forecasts (blue) on one time axis. error: how far off the model usually is."""
    fig = go.Figure()
    line = future if is_angle else pd.concat([past.tail(1), future])   # no gap between the two lines
    if error:
        low, high = (future - error).clip(lower=min(0, past.min())), (future + error).clip(upper=limit)
        fig.add_scatter(x=[*high.index, *low.index[::-1]], y=[*high, *low[::-1]], fill="toself", mode="none",
                        fillcolor="rgba(28,116,168,.13)", hoverinfo="skip")
    for name, s, color in (("Forecast", line, BLUE), ("Measured", past, GREY)):
        fig.add_scatter(x=s.index, y=s, name=name, mode="markers" if is_angle else "lines",
                        line={"width": 2.5, "color": color}, marker={"size": 8, "color": color}, hovertemplate="%{y:.1f}")
    _style(fig, 320, unit)
    fig.update_xaxes(dtick=12 * 3600e3, tickformat="%H:%M\n%a %d")
    fig.add_vline(x=past.index[-1], line={"color": AXIS, "width": 1, "dash": "dot"})
    if is_angle:   # 359° and 1° are neighbours, so dots and not a line
        fig.update_yaxes(range=[-8, 368], tickvals=[0, 90, 180, 270, 360], ticktext=["North", "East", "South", "West", "North"], ticksuffix="  ")
    elif min(past.min(), future.min()) >= 0:
        fig.update_yaxes(rangemode="tozero" if past.max() < 15 else "normal")
    if is_rain:   # a dry day is a flat line at 0: show 0 to 1 mm, not -1 to 1
        fig.update_yaxes(range=[0, max(1, past.max() * 1.1, (future.max() + (error or 0)) * 1.1)])
    return fig


def lines(series, unit="", height=320):
    """series: {name: pandas Series}, at most two."""
    fig = go.Figure()
    colors = (GREY, BLUE) if len(series) > 1 else (BLUE,)
    for (name, s), color in zip(series.items(), colors):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line={"width": 2.5, "color": color},
                        hovertemplate="%{y:.1f}")
    _style(fig, height, unit)
    return fig


def bars(x, y, unit="", height=260, horizontal=False, best=None):
    """best: the position of the one bar to show in full colour."""
    x, y = list(x), list(y)
    color = BLUE if best is None else [BLUE if i == best else PALE for i in range(len(x))]
    fig = go.Figure(go.Bar(x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v",
                           marker={"color": color, "cornerradius": 3},
                           hovertemplate=("%{x:.3g}" if horizontal else "%{y:.3g}") + "<extra></extra>"))
    _style(fig, height)
    fig.update_layout(hovermode="closest")
    suffix = f" {unit}" if unit else ""
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(x), ticksuffix="  ", tickfont={"color": INK, "size": 14})
        fig.update_xaxes(showgrid=True, gridcolor=GRID, ticksuffix=suffix, linecolor=CLEAR)
    else:
        fig.update_yaxes(ticksuffix=suffix)
    return fig


def drift_bars(table):
    """Score divided by threshold. Everything right of the line at 1 is drift."""
    ratio = table["score"] / table["threshold"]
    fig = go.Figure(go.Bar(
        y=table["name"], x=ratio, orientation="h",
        marker={"color": [RED if r > 1 else PALE for r in ratio], "cornerradius": 3},
        text=["Drift" if r > 1 else "" for r in ratio], textposition="outside", textfont={"color": RED, "size": 14},
        customdata=table[["score", "threshold"]], cliponaxis=False,
        hovertemplate="score %{customdata[0]:.2f}, limit %{customdata[1]:.2f}<extra></extra>"))
    _style(fig, 340)
    fig.add_vline(x=1, line={"color": INK, "width": 2}, annotation_text="Limit", annotation_position="top",
                  annotation_font={"color": INK, "size": 13})
    fig.update_layout(hovermode="closest", margin_t=28)
    fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(table), ticksuffix="  ", tickfont={"color": INK, "size": 14})
    fig.update_xaxes(showticklabels=False, range=[0, max(1.3, ratio.max() * 1.25)], linecolor=CLEAR)
    return fig


def correlation(corr):
    fig = go.Figure(go.Heatmap(
        z=corr, x=corr.columns, y=corr.index, zmin=-1, zmax=1, colorscale=DIVERGING, xgap=3, ygap=3, showscale=False,
        text=corr.round(2), texttemplate="%{text}", textfont={"color": INK}, hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
    _style(fig, 460)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(linecolor=CLEAR)
    fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(corr), ticksuffix="  ")
    return fig
