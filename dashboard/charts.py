# All charts in one style: thin lines, light grid, one colour per meaning:
# teal = forecast (or the best), blue = measured, slate = everything else, red = drift.
# The charts have no background, because they sit on dark cards.
import plotly.graph_objects as go

TEAL, BLUE, PALE, RED = "#2fe3a9", "#5f9dfb", "#3a4b64", "#ff6b63"
INK, MUTED, GRID, AXIS = "#f1f5fb", "#a3b1c7", "#1f2b3b", "#33435a"
CLEAR = "rgba(0,0,0,0)"
DIVERGING = [[0, "#2f6fd6"], [0.5, "#1a2536"], [1, "#b8691c"]]


def _style(fig, height, unit=""):
    fig.update_layout(
        height=height, margin={"l": 0, "r": 8, "t": 12, "b": 0}, plot_bgcolor=CLEAR, paper_bgcolor=CLEAR,
        font={"color": MUTED, "size": 13, "family": "Red Hat Display, sans-serif"}, hoverlabel={"bgcolor": "#1f2d42", "bordercolor": AXIS, "font": {"color": "#ffffff"}}, hovermode="x unified", bargap=0.2,
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, automargin=True, fixedrange=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, fixedrange=True, nticks=5,
                     ticksuffix=f" {unit}" if unit else "")
    return fig


def lines(series, unit="", height=320):
    """series: {name: pandas Series}, at most two."""
    fig = go.Figure()
    colors = (BLUE, TEAL) if len(series) > 1 else (TEAL,)
    for (name, s), color in zip(series.items(), colors):
        fig.add_scatter(x=s.index, y=s, name=name, mode="lines", line={"width": 2.5, "color": color},
                        hovertemplate="%{y:.1f}")
    _style(fig, height, unit)
    return fig


def bars(x, y, unit="", height=260, horizontal=False, best=None):
    """best: the position of the one bar to show in full colour."""
    x, y = list(x), list(y)
    color = TEAL if best is None else [TEAL if i == best else PALE for i in range(len(x))]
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


def _heat(z, height, **more):
    """z: a table. Every cell shows its number."""
    fig = go.Figure(go.Heatmap(z=z, x=z.columns, y=z.index, xgap=3, ygap=3, showscale=False, text=z.round(2), textfont={"color": INK}, **more))
    _style(fig, height)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(linecolor=CLEAR)
    fig.update_yaxes(autorange="reversed", showgrid=False, nticks=len(z), ticksuffix="  ")
    return fig


def correlation(corr):
    return _heat(corr, 460, zmin=-1, zmax=1, colorscale=DIVERGING, texttemplate="%{text}", hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>")


def wind_months(share):
    """share: percent of the hours, one row for each direction and one column for each month."""
    return _heat(share, 340, zmin=0, colorscale=[[0, "#16202f"], [1, "#1f9c7c"]], texttemplate="%{text}%",
                 hovertemplate="%{x}, from %{y}: %{z}% of the hours<extra></extra>")
