# The HTML parts of the dashboard: tables, scales and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import re
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


CSS = (WEB / "look.css").read_text(encoding="utf8") + """
body, #root, .stApp, [data-testid=stAppViewContainer] { background: transparent !important; }
[data-testid=stHeader] { background: rgba(16, 52, 104, .5); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px); }
[data-testid=stMainBlockContainer] { max-width: 1160px; padding: 5rem 24px 6rem; }
[data-testid=stPlotlyChart] { animation: aw-draw 1.1s .2s ease-out both; }
[class*="st-key-tile"] { animation: aw-rise .7s ease-out both; }
[data-testid=stExpander] details { border: 0; background: none; }
[data-testid=stHeading] h1 { text-shadow: 0 1px 16px rgba(4, 24, 64, .4); }
@media (max-width: 700px) { [data-testid=stMainBlockContainer] { padding-inline: 14px; } }"""


def html(text):
    return f'<div class="aw">{text}</div>'


def pill(level):
    return f'<span class="pill {escape(level)}">{escape(level.capitalize())}</span>'


def when(time):
    return f"{time:%a} {time.day} {time:%b}, {time:%H:%M}"


def table(df, columns):
    """columns: {column: (title, kind)} with kind num, time, long or nothing."""
    def show(value, kind):
        if kind == "time":
            return when(value)
        if value is None or value != value:
            return "–"
        return f"{value:.2f}" if isinstance(value, float) else escape(str(value))
    head = "".join(f'<th class="{kind}">{escape(title)}</th>' for title, kind in columns.values())
    rows = "".join("<tr>" + "".join(f'<td class="{kind}">{show(row[c], kind)}</td>' for c, (_, kind) in columns.items()) + "</tr>"
                   for row in df.to_dict("records"))
    return html(f'<div class="rows" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>')


def figures(items):
    return html('<div class="figures">' + "".join(f"<div><b>{escape(str(v))}</b>{escape(t)}</div>" for t, v in items) + "</div>")


def readable(text, names):
    """wind_speed in a text becomes "wind speed"."""
    return re.sub("|".join(sorted(names, key=len, reverse=True)), lambda m: names[m[0]].lower(), text)


SCALES = {   # official colours: US EPA for air quality, WHO for UV
    "us_aqi": (300, "#43a047 0 16.7%, #f6c915 0 33.3%, #f08c00 0 50%, #d6333b 0 66.7%, #8e44ad 0"),
    "uv_index": (12, "#43a047 0 21%, #f6c915 0 46%, #f08c00 0 62%, #d6333b 0 87%, #8e44ad 0"),
    "humidity": (100, "#e8c48c, #8fc7e8 50%, #1f74b8"),
    "precipitation_probability": (100, "#dfe7ee, #1f74b8"),
}


def scale(metric, value):
    """A coloured bar with a marker at the value."""
    if metric not in SCALES or value != value:
        return ""
    top, colors = SCALES[metric]
    place = min(max(100 * value / top, 1), 99)
    return f'<div class="scale" style="background:linear-gradient(90deg,{colors})"><i style="left:{place:.1f}%"></i></div>'


def compass(angle):
    """An arrow that points where the wind goes. The angle says where it comes from."""
    ticks = "".join(f'<path d="M60 6v{6 if i % 15 else 10}" stroke="#fff" stroke-opacity="{.45 if i % 15 else 1}" stroke-width="1.4" '
                    f'transform="rotate({i * 6} 60 60)"/>' for i in range(60))
    names = "".join(f'<text x="{x}" y="{y}" font-size="11" font-weight="600" fill="#fff" text-anchor="middle">{t}</text>'
                    for t, x, y in (("N", 60, 29), ("E", 95, 64), ("S", 60, 99), ("W", 25, 64)))
    return (f'<svg class="compass" viewBox="0 0 120 120" aria-hidden="true">{ticks}{names}<g transform="rotate({angle:.0f} 60 60)">'
            '<path d="M60 18v76" stroke="#ffd76a" stroke-width="3"/><path d="M60 104l-8-15h16z" fill="#ffd76a"/><circle cx="60" cy="16" r="4.5" fill="#ffd76a"/></g></svg>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
