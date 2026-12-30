# The HTML parts of the dashboard: tables, cards and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import re
from html import escape
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
MENU = {"agents": "Warnings, advice, decisions", "monitoring": "Is anything going wrong?", "models": "Which one predicts best",
        "data": "A year of Karachi weather", "how": "Every part, step by step"}


# --side is the free space left and right of the content. The dark top of a page goes over it, from edge to edge.
CSS = (WEB / "look.css").read_text(encoding="utf8") + """
[data-testid=stMain] { container-type: inline-size; }
[data-testid=stMainBlockContainer] { --side: max(44px, (100cqw - 1200px) / 2); max-width: none; padding: 0 var(--side) 3rem; }
[data-testid=stHeader] { background: none; } [data-testid=stExpandSidebarButton] { background: #14181c; border-radius: 10px; } [data-testid=stExpandSidebarButton] * { color: #fff; }
[data-testid=stToolbarActions] { background: #14181c; border-radius: 10px; } [data-testid=stToolbarActions] * { color: #fff !important; } [data-testid=stToolbarActionButtonIcon] { filter: invert(1); }
.aw .banner:not(.stage), [class*="st-key-stage"] { margin: 0 calc(-1 * var(--side)) 14px; width: 100cqw; max-width: none; padding: 44px var(--side) 46px; }
[class*="st-key-stage"] { padding-bottom: 18px; } .aw .stage { background: none; }
[data-testid=stPlotlyChart] { animation: aw-draw 1.3s .2s cubic-bezier(.3, .1, .2, 1) both; } [class*="st-key-tile"], .aw .section { animation: aw-rise .7s cubic-bezier(.2, .7, .2, 1) both; }
[class*="st-key-tile"] .story { padding: 6px 6px 0; } [data-testid=stHeading] h2 { padding: 0 0 6px; }
[data-testid=stExpander] details { border: 0; background: none; }

/* The list of measures: a radio button whose rows show the name, the next 24 hours and the newest value */
.st-key-measures [data-testid=stRadio], .st-key-measures [data-testid=stElementContainer], .st-key-measures [role=radiogroup] { width: 100%; } .st-key-measures [role=radiogroup] { gap: 4px; }
.st-key-measures [role=radiogroup] > div { position: relative; width: 100%; padding: 8px 14px 9px; border-radius: 11px; transition: background .25s; }
.st-key-measures [role=radiogroup] > div:hover { background: #f3f6f8; } .st-key-measures [role=radiogroup] > div[data-selected] { background: #e2eff8; }
.st-key-measures [role=radiogroup] > div:has([data-focus-visible]) { outline: 3px solid #5aaee0; }
.st-key-measures label[data-testid=stRadioOption] { position: static; padding: 0; margin: 0; } .st-key-measures label[data-testid=stRadioOption]::after { content: ""; position: absolute; inset: 0; cursor: pointer; }
.st-key-measures label > div, .st-key-measures label [data-testid=stMarkdownContainer] { position: static; } .st-key-measures label > div > div:first-child { display: none; }
.st-key-measures label p { font-size: 15px; font-weight: 600; } .st-key-measures [data-testid=stRadioCaption] { padding: 0; margin: 0; } .st-key-measures [data-testid=stRadioCaption] * { color: #55626c; font-size: 13.5px; opacity: 1; }
.st-key-measures label code { position: absolute; right: 14px; top: 50%; transform: translateY(-50%); font: 500 21px/1.2 "Hanken Grotesk", sans-serif; letter-spacing: -.03em; color: #191e23; background: none; padding: 0; }

/* The menu: under each page name, what the page is for */
[data-testid=stSidebar] { border: 0; } [data-testid=stSidebarHeader] { padding-top: 14px; }
[data-testid=stSidebarHeader]::before { content: "AgentWeather"; font-size: 21px; font-weight: 600; letter-spacing: -.02em; color: #fff; padding-left: 8px; margin-right: auto; }
[data-testid=stSidebarNavLink] { flex-wrap: wrap; row-gap: 0; height: auto; padding: 8px 12px 9px; border-radius: 10px; } [data-testid=stSidebarNavLink] * { color: #dfe4e8; }
[data-testid=stSidebarNavLink]::after { flex-basis: 100%; font-size: 13px; line-height: 1.3; color: #8d99a3; content: "The next 24 hours"; }
""" + "".join(f'[data-testid=stSidebarNavLink][href$="/{page}"]::after {{ content: "{text}"; }}\n' for page, text in MENU.items()) + """
[data-testid=stSidebarNavLink][aria-current=page] { background: #24323d; } [data-testid=stSidebarNavLink][aria-current=page] * { color: #fff; } [data-testid=stSidebarNavLink][aria-current=page]::after { color: #a9c9de; }
[data-testid=stSidebarUserContent] .aw p { font-size: 13px; color: #8d99a3; padding-left: 8px; } [data-testid=stSidebarUserContent] .aw p.state { color: #dfe4e8; font-weight: 500; margin-bottom: 14px; }
@media (max-width: 860px) { [data-testid=stMainBlockContainer] { --side: 18px; } .aw .banner:not(.stage), [class*="st-key-stage"] { padding-top: 58px; padding-bottom: 28px; } [class*="st-key-stage"] { padding-bottom: 10px; } }"""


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


def banner(title, text):
    """The dark top of a page."""
    return html(f'<section class="banner"><h1>{escape(title)}</h1><p>{text}</p></section>')


def stage(date, degrees, words, facts):
    """The dark top of the forecast page. The temperature line follows under it. facts: [(title, value, text)]"""
    facts = "".join(f"<div><dt>{escape(title)}</dt><dd>{escape(value)}</dd><span>{escape(text)}</span></div>" for title, value, text in facts)
    return html(f'<div class="banner stage"><div class="top"><div><h1>Karachi Weather Forecast</h1><div class="hour">{escape(date)}</div>'
                f'<div class="degrees">{degrees:.1f}<sup>°C</sup></div><p class="said">{escape(words)}</p></div><dl class="facts">{facts}</dl></div></div>')


def day_parts(parts, low, high):
    """The next parts of the day: [(name, weekday, lowest, highest, text)]. Each bar goes from the lowest to the highest temperature."""
    size = (high - low) or 1
    rows = "".join(f'<div><div><b>{name}</b><span>{day}</span></div><div class="span"><span>{a:.0f}°</span><div class="track"><i style="left: {(a - low) / size:.1%}; '
                   f'width: {max(0.05, (b - a) / size):.1%}"></i></div><span>{b:.0f}°</span></div><small>{escape(text)}</small></div>' for name, day, a, b, text in parts)
    return html(f'<h3>The day in four parts</h3><div class="parts">{rows}</div>')


def section(title, text):
    return html(f'<div class="section"><h2>{escape(title)}</h2><p>{escape(text)}</p></div>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
