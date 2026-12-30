# All charts in one style: thin lines, light grid, one colour per meaning:
# blue = forecast (or the best), grey = measured, pale grey = everything else, red = drift.
# The charts have no background, because they sit on white cards.
import pandas as pd
import plotly.graph_objects as go

BLUE, GREY, PALE, RED = "#1c74a8", "#7b8791", "#c3ced7", "#c8372d"
INK, MUTED, GRID, AXIS = "#191e23", "#55626c", "#e9eef1", "#c9d2d9"
CLEAR = "rgba(0,0,0,0)"
DIVERGING = [[0, "#5b9bd5"], [0.5, "#f3f6fa"], [1, "#eb9a5b"]]


def _style(fig, height, unit=""):
    fig.update_layout(
        height=height, margin={"l": 0, "r": 8, "t": 12, "b": 0}, plot_bgcolor=CLEAR, paper_bgcolor=CLEAR,
        font={"color": MUTED, "size": 13, "family": "Hanken Grotesk, sans-serif"}, hoverlabel={"bgcolor": "#14181c", "font": {"color": "#ffffff"}}, hovermode="x unified", bargap=0.2,
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, automargin=True, fixedrange=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True, nticks=5,
                     ticksuffix=f" {unit}" if unit else "")
    return fig


def _soft(rgb, strength):
    return f"rgba({rgb},{strength})"


def _two_lines(fig, past, future, error, limit, blue, grey, bottom):
    """The measured line, the forecast line, the usual error around it and a soft colour under both. blue and grey: "r,g,b"."""
    ahead = pd.concat([past.tail(1), future])   # no gap between the two lines
    curve = {"shape": "spline", "smoothing": 0.6}
    if error:
        off = pd.Series(error, index=ahead.index)
        off.iloc[0] = 0
        low, high = (ahead - off).clip(lower=None if bottom else 0), (ahead + off).clip(upper=limit)
        fig.add_scatter(x=low.index, y=low, mode="lines", line={"width": 0, **curve}, hoverinfo="skip")
        fig.add_scatter(x=high.index, y=high, mode="lines", line={"width": 0, **curve}, fill="tonexty", fillcolor=_soft(blue, 0.15), hoverinfo="skip")
    for name, s, rgb, strength in (("Measured", past, grey, 0.12), ("Forecast", ahead, blue, 0.28)):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line={"width": 3 if rgb == blue else 2.5, "color": f"rgb({rgb})", **curve}, hovertemplate="%{y:.1f}",
                        fill="tozeroy", fillgradient={"type": "vertical", "start": bottom, "stop": float(max(past.max(), future.max())), "colorscale": [[0, _soft(rgb, 0)], [1, _soft(rgb, strength)]]})


def _now(fig, past, future, blue, grey, back):
    """Where the measured hours end and the forecast begins."""
    time, value = past.index[-1], past.iloc[-1]
    fig.add_vline(x=time, line={"color": grey, "width": 1, "dash": "dot"})
    for text, anchor, color, shift in (("Measured", "right", grey, -8), ("Forecast", "left", blue, 8)):
        fig.add_annotation(x=time, y=1, yref="paper", yanchor="bottom", xanchor=anchor, xshift=shift, text=text, showarrow=False, font={"color": color, "size": 13})
    fig.add_scatter(x=[time], y=[value], mode="markers", marker={"size": 11, "color": back, "line": {"color": blue, "width": 3}}, hoverinfo="skip", cliponaxis=False)
    fig.update_xaxes(dtick=12 * 3600e3, tickformat="%H:%M\n%a", range=[past.index[0], future.index[-1]])
    fig.update_layout(margin_t=30)


def stage(past, future, error=None):
    """The temperature line on the dark top of the forecast page."""
    blue, grey, both = "143,208,247", "170,184,194", pd.concat([past, future])
    room = max(error or 0, 1) * 2
    fig = _style(go.Figure(), 270)
    _two_lines(fig, past, future, error, None, blue, grey, float(both.min() - room))
    _now(fig, past, future, f"rgb({blue})", "#b9c9d5", "#1d3a4e")
    for time, place in ((future.idxmax(), "top center"), (future.idxmin(), "bottom center")):
        fig.add_scatter(x=[time], y=[future[time]], mode="markers+text", text=f"{future[time]:.0f}°", textposition=place, textfont={"color": "#fff", "size": 17},
                        marker={"size": 9, "color": "#1d3a4e", "line": {"color": f"rgb({blue})", "width": 3}}, hoverinfo="skip", cliponaxis=False)
    fig.update_yaxes(visible=False, range=[both.min() - room, both.max() + room])
    fig.update_xaxes(linecolor="rgba(255,255,255,.28)", tickfont={"color": "#b9c9d5"})
    fig.update_layout(margin_r=0, hoverlabel={"bgcolor": "#ffffff", "font": {"color": INK}})
    return fig


def past_and_forecast(past, future, unit, is_rain=False, error=None, limit=None, is_angle=False):
    """Past values (grey) and forecasts (blue) on one time axis. error: how far off the model usually is."""
    fig = _style(go.Figure(), 370, unit)
    if is_angle:   # 359° and 1° are neighbours, so dots and not a line
        for name, s, color in (("Measured", past, GREY), ("Forecast", future, BLUE)):
            fig.add_scatter(x=s.index, y=s, name=name, mode="markers", marker={"size": 8, "color": color}, hovertemplate="%{y:.0f}")
        fig.update_yaxes(range=[-8, 368], tickvals=[0, 90, 180, 270, 360], ticktext=["North", "East", "South", "West", "North"], ticksuffix="  ")
    else:
        highest, lowest = max(past.max(), future.max()), min(past.min(), future.min())
        room = max(error or 0, (highest - lowest) * 0.12, 0.9 if is_rain else 0.2)
        bottom = float(lowest - room) if unit == "°C" else 0.0   # only the temperature does not start at 0
        _two_lines(fig, past, future, error, limit, "28,116,168", "123,135,145", bottom)
        fig.update_yaxes(range=[bottom, min(highest + room, limit or float("inf"))])
    _now(fig, past, future, BLUE, MUTED, "#ffffff")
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
