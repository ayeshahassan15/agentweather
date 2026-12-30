# The HTML parts of the dashboard: tables, scales and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import re
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


CSS = (WEB / "look.css").read_text(encoding="utf8") + """
[data-testid=stMain] { overflow-x: hidden; }
[data-testid=stMainBlockContainer] { max-width: 1288px; padding: 3.75rem 24px 4rem; }
[data-testid=stPlotlyChart] { animation: aw-draw 1.1s .15s ease-out both; }
[data-testid=stHtml] > .aw { animation: aw-rise .6s ease-out both; }
[data-testid=stHeading], [data-testid=stMarkdownContainer] { animation: aw-in .6s both; }
@media (max-width: 700px) { [data-testid=stMainBlockContainer] { padding-inline: 16px; } }"""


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
    marks = "".join(f'<text x="{x}" y="{y}" font-size="11" fill="#566375" text-anchor="middle">{t}</text>'
                    for t, x, y in (("N", 30, 11), ("E", 54, 34), ("S", 30, 58), ("W", 6, 34)))
    return (f'<svg class="compass" viewBox="0 0 60 60" aria-hidden="true"><circle cx="30" cy="30" r="17" fill="none" stroke="#d8dee6" stroke-width="2"/>'
            f'{marks}<path d="M30 44l-6-16h4v-11h4v11h4z" fill="#d9480f" transform="rotate({angle:.0f} 30 30)"/></svg>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
