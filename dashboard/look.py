# The HTML parts of the dashboard: tables, cards and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import re
from base64 import b64encode
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


CSS = (WEB / "look.css").read_text(encoding="utf8") + """
[data-testid=stHeader] { background: #f4f7fb; }
[data-testid=stMainBlockContainer] { max-width: 1180px; padding: 4rem 36px 5rem; }
[data-testid=stPlotlyChart] { animation: aw-draw 1.1s .2s ease-out both; }
[class*="st-key-tile"] { animation: aw-rise .6s ease-out both; }
[data-testid=stExpander] details { border: 0; background: none; }
[data-testid=stHeading] h1 { padding: 0 0 4px; } [data-testid=stHeading] h2 { padding: 0 0 6px; }
[data-testid=stSidebarHeader]::before { content: "AgentWeather"; font-size: 20px; font-weight: 700; color: #fff; padding-left: 8px; margin-right: auto; }
[data-testid=stSidebarNavLink] { padding-block: 8px; } [data-testid=stSidebarNavLink] * { color: #c9d8ea; }
[data-testid=stSidebarNavLink][aria-current=page] { background: #234069; } [data-testid=stSidebarNavLink][aria-current=page] * { color: #fff; }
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


def picture(inside, stretch=False):
    """Small drawings go in as images, because Streamlit removes parts of an SVG in HTML."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 46"{' preserveAspectRatio="none"' if stretch else ""}>{inside}</svg>'
    return f'<img class="spark" alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def spark(values, zero=False, top=None):
    """The hours ahead as a small line. zero: the line starts at 0. top: the highest possible value."""
    low = 0 if zero else min(values)
    room = max((top or max(values)) - low, 0.5)
    line = "L".join(f"{280 * i / max(len(values) - 1, 1):.1f} {42 - 36 * (v - low) / room:.1f}" for i, v in enumerate(values))
    return picture(f'<path d="M{line}L280 46L0 46Z" fill="#1f6fb2" fill-opacity=".1"/>'
                   f'<path d="M{line}" fill="none" stroke="#1f6fb2" stroke-width="2" vector-effect="non-scaling-stroke"/>', stretch=True)


def arrows(angles):
    """Every third hour an arrow that points where the wind goes. The angle says where it comes from."""
    return picture("".join(
        f'<g transform="translate({14 + i * 36} 26) rotate({a + 180:.0f})"><path d="M0 10V-9M-5 -4L0 -10L5 -4" fill="none" stroke="#1f6fb2" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>' for i, a in enumerate(angles[::3][:8])))


def card(name, value, unit, word, text, picture):
    """One measure. word: (kind, text) for the small coloured label, or None."""
    tag = f'<span class="tag {word[0]}">{escape(word[1])}</span>' if word else ""
    return (f'<div class="tile card"><div class="label">{escape(name)}{tag}</div><div class="big">{escape(value)}<small>{escape(unit)}</small></div>'
            f'<div class="small">{escape(text)}</div>{picture}</div>')


def section(title, text):
    return html(f'<div class="section"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
