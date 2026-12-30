# The HTML parts of the dashboard: tables, cards and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import re
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


CSS = (WEB / "look.css").read_text(encoding="utf8") + """
.stApp { background: linear-gradient(160deg, #f6f8fa 40%, #e2ecf4) fixed; }
[data-testid=stHeader] { background: #f6f8fa; }
[data-testid=stMainBlockContainer] { max-width: 1180px; padding: 4rem 40px 5rem; }
[data-testid=stPlotlyChart] { animation: aw-draw 1.1s .2s ease-out both; } .aw .banner, [class*="st-key-tile"] { animation: aw-rise .6s ease-out both; }
[data-testid=stExpander] details { border: 0; background: none; }
[data-testid=stHeading] h2 { padding: 0 0 6px; }
[data-testid=stSidebarHeader]::before { content: "AgentWeather"; font-size: 20px; font-weight: 700; color: #fff; padding-left: 8px; margin-right: auto; }
[data-testid=stSidebarNavLink] { padding-block: 8px; } [data-testid=stSidebarNavLink] * { color: #c8cbce; }
[data-testid=stSidebarNavLink][aria-current=page] { background: #34393e; } [data-testid=stSidebarNavLink][aria-current=page] * { color: #fff; }
[data-testid=stSidebarUserContent] p { font-size: 13px; color: #a3a9ae; padding-left: 8px; margin: 0; }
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


def banner(title, text, top="", figures=()):
    """The dark box at the top of every page. figures: [(value, text)], the first one is the biggest."""
    top = f'<div class="date">{escape(top)}</div>' if top else ""
    numbers = "".join(f"<div><b>{escape(value)}</b><span>{escape(words)}</span></div>" for value, words in figures)
    return html(f'<section class="banner">{top}<h1>{escape(title)}</h1><p>{text}</p>'
                + (f'<div class="numbers">{numbers}</div>' if numbers else "") + "</section>")


def card(name, value, unit, text):
    words = " words" if value[:1].isalpha() else ""
    return (f'<div class="tile card"><div class="label">{escape(name)}</div><div class="big{words}">{escape(value)}<small>{escape(unit)}</small></div>'
            f'<div class="small">{escape(text)}</div></div>')


def section(title, text):
    return html(f'<div class="section"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
