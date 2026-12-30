# All charts in one style: thin lines, light grid, one colour per meaning:
# orange = forecast, grey = the past, blue = everything else, red = drift.
import plotly.graph_objects as go

SUN, SEA, PAST = "#d9480f", "#1f74b8", "#7b8794"
INK, MUTED, GRID = "#10233a", "#566375", "#e4e9ef"
DIVERGING = [[0, "#1f74b8"], [0.5, "#f1f3f5"], [1, "#d9480f"]]


def _style(fig, height, unit=""):
    fig.update_layout(
        height=height, margin={"l": 0, "r": 8, "t": 12, "b": 0}, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
        font={"color": MUTED, "size": 13, "family": "Figtree, sans-serif"}, hovermode="x unified", bargap=0.2,
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0}, showlegend=False,
    )
    fig.update_xaxes(showgrid=False, linecolor="#b4bfcb", automargin=True, fixedrange=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True, nticks=5,
                     ticksuffix=f" {unit}" if unit else "")
    return fig


def past_and_forecast(past, future, unit, is_angle=False, is_rain=False, error=None, limit=None):
    """Past values (grey) and forecasts (orange) on one time axis. error: how far off the model usually is."""
    mode = "markers" if is_angle else "lines"   # a line between 359° and 1° would mislead
    fig = go.Figure()
    if error and not is_angle:
        low, high = (future - error).clip(lower=min(0, past.min())), (future + error).clip(upper=limit)
        fig.add_scatter(x=[*high.index, *low.index[::-1]], y=[*high, *low[::-1]], fill="toself", mode="none",
                        fillcolor="rgba(217,72,15,.13)", hoverinfo="skip")
    for name, s, color in (("Last 24 hours", past, PAST), ("Forecast", future, SUN)):
        fig.add_scatter(x=s.index, y=s, name=name, mode=mode, line={"width": 3, "color": color},
                        marker={"size": 7, "color": color}, hovertemplate="%{y:.1f}")
    _style(fig, 190, unit)
    fig.update_xaxes(nticks=6, tickformat="%H:%M\n%a %d %b")
    fig.add_vline(x=past.index[-1], line={"color": "#b4bfcb", "width": 1, "dash": "dot"})
    if is_angle:
        fig.update_yaxes(range=[0, 360], tickvals=[0, 90, 180, 270, 360],
                         ticktext=["N", "E", "S", "W", "N"], ticksuffix="")
    elif min(past.min(), future.min()) >= 0:
        fig.update_yaxes(rangemode="tozero" if past.max() < 15 else "normal")
    if is_rain:   # a dry day is a flat line at 0: show 0 to 1 mm, not -1 to 1
        fig.update_yaxes(range=[0, max(1, past.max() * 1.1, (future.max() + (error or 0)) * 1.1)])
    return fig


def lines(series, unit="", height=320):
    """series: {name: pandas Series}, at most two."""
    fig = go.Figure()
    colors = (PAST, SUN) if len(series) > 1 else (SEA,)
    for (name, s), color in zip(series.items(), colors):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line={"width": 2.5, "color": color},
                        hovertemplate="%{y:.1f}")
    _style(fig, height, unit)
    if len(series) > 1:
        fig.update_layout(showlegend=True, margin_t=36)
    return fig


def bars(x, y, unit="", height=260, horizontal=False, best=None):
    """best: the position of the one bar to show in full colour."""
    x, y = list(x), list(y)
    color = SEA if best is None else [SEA if i == best else "#a9c7e0" for i in range(len(x))]
    fig = go.Figure(go.Bar(x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v",
                           marker={"color": color, "cornerradius": 3},
                           hovertemplate=("%{x:.3g}" if horizontal else "%{y:.3g}") + "<extra></extra>"))
    _style(fig, height)
    fig.update_layout(hovermode="closest")
    suffix = f" {unit}" if unit else ""
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(x), ticksuffix="  ", tickfont={"color": INK, "size": 14})
        fig.update_xaxes(showgrid=True, gridcolor=GRID, ticksuffix=suffix, linecolor="#ffffff")
    else:
        fig.update_yaxes(ticksuffix=suffix)
    return fig


def drift_bars(table):
    """Score divided by threshold. Everything right of the line at 1 is drift."""
    ratio = table["score"] / table["threshold"]
    fig = go.Figure(go.Bar(
        y=table["name"], x=ratio, orientation="h",
        marker={"color": ["#c92a2a" if r > 1 else "#a9c7e0" for r in ratio], "cornerradius": 3},
        text=["Drift" if r > 1 else "" for r in ratio], textposition="outside", textfont={"color": "#c92a2a", "size": 14},
        customdata=table[["score", "threshold"]], cliponaxis=False,
        hovertemplate="score %{customdata[0]:.2f}, limit %{customdata[1]:.2f}<extra></extra>"))
    _style(fig, 340)
    fig.add_vline(x=1, line={"color": INK, "width": 2}, annotation_text="Limit", annotation_position="top",
                  annotation_font={"color": INK, "size": 13})
    fig.update_layout(hovermode="closest", margin_t=28)
    fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(table), ticksuffix="  ", tickfont={"color": INK, "size": 14})
    fig.update_xaxes(showticklabels=False, range=[0, max(1.3, ratio.max() * 1.25)], linecolor="#ffffff")
    return fig


def correlation(corr):
    fig = go.Figure(go.Heatmap(
        z=corr, x=corr.columns, y=corr.index, zmin=-1, zmax=1, colorscale=DIVERGING, xgap=3, ygap=3, showscale=False,
        text=corr.round(2), texttemplate="%{text}", hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
    _style(fig, 460)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(linecolor="#ffffff")
    fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(corr), ticksuffix="  ")
    return fig
