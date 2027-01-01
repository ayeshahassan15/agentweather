# The HTML parts of the dashboard: tables, cards and alerts. Their style is in web/look.css.
# Every text from the data goes through escape(), so nothing in it can run as code.
import base64
import re
from html import escape
from pathlib import Path

import streamlit as st

WEB = Path(__file__).resolve().parents[1] / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf8")


def picture(name):
    """A picture from the web folder, written into the page itself."""
    kind = "svg+xml" if name.endswith(".svg") else "webp"
    return f"data:image/{kind};base64," + base64.b64encode((WEB / name).read_bytes()).decode()


# The ring and the flash that follow the mouse: their rules are in room.css
TOUCH = "\n".join(line for line in read("room.css").splitlines() if line.startswith((".touch", ".ring {", ".flash", "@keyframes room-flash")))

# --side is the free space left and right of the content. The top of a page goes over it, from edge to edge.
CSS = read("look.css").replace("banner.webp", picture("banner.webp")).replace("city.svg", picture("city.svg")) + """
[data-testid=stMain] { container-type: inline-size; }
[data-testid=stMainBlockContainer] { --side: max(32px, (100cqw - 1240px) / 2); max-width: none; padding: 0 var(--side) 3rem; overflow-x: clip; }
[data-testid=stHeader] { background: none; } [data-testid=stToolbarActions], [data-testid=stExpandSidebarButton] { background: #0a1019; border-radius: 8px; }
.aw .banner, .st-key-room { margin: 0 calc(-1 * var(--side)) 10px; width: 100cqw; max-width: none; } .aw .banner { padding: 68px var(--side) 64px; }
.st-key-room { --bar: 40px; --top: 40px; margin-top: -14px; padding-top: 40px; background: #0a1019; }   /* --top: the map is that much lower than the screen */
/* The space at the top is for the buttons that Streamlit Cloud puts there */
[data-testid=stPlotlyChart] { animation: aw-draw 1.3s .2s cubic-bezier(.3, .1, .2, 1) both; } [class*="st-key-tile"] { animation: aw-rise .7s cubic-bezier(.2, .8, .2, 1) backwards; transition: background .3s; } [class*="st-key-tile"]:hover { background: #131d2c; }
.st-key-tile_data_drift, .st-key-tile_scores, .st-key-tile_hour { animation-name: aw-left; } .st-key-tile_model_drift, .st-key-tile_shap, .st-key-tile_values { animation-name: aw-right; }
:is(.st-key-tile_hour, .st-key-tile_month, .st-key-tile_values) .barlayer .point path { animation-name: aw-up; transform-origin: 50% 100%; }
[data-testid=stPlotlyChart] { position: relative; } .wait [data-testid=stPlotlyChart], .wait [data-testid=stPlotlyChart]::after { animation: none !important; }
/* The part that moves the page (web/follow.js) is not visible and takes no space */
.st-key-motion, [data-testid=stLayoutWrapper]:has(> .st-key-motion) { position: absolute; width: 0; height: 0; overflow: hidden; }
/* The buttons: the same as on the website, and the picked one has a tick */
[data-testid=stButtonGroup] [role=radiogroup] { gap: 7px; flex-wrap: wrap; }
[data-testid=stButtonGroup] button { position: relative; overflow: visible; height: 40px; min-height: 0; margin: 0 !important; padding: 8px 15px !important; border: 1px solid transparent !important; border-radius: 7px !important; background: #1a2536 !important; color: #d3dcea !important; transition: background .25s, color .25s, transform .35s; }
[data-testid=stButtonGroup] button * { font-size: 14.5px !important; color: inherit !important; }
[data-testid=stButtonGroup] button:hover { background: #223147 !important; transform: translateY(-2px); }
[data-testid=stButtonGroup] button[aria-checked=true] { background: #13343f !important; border-color: #2fe3a9 !important; color: #fff !important; box-shadow: 0 0 18px -4px #2fe3a988; animation: aw-hit .8s ease-out; }
[data-testid=stButtonGroup] button[aria-checked=true]::after { content: "✓"; position: absolute; z-index: 1; right: -4px; top: -5px; width: 15px; height: 15px; border-radius: 50%; background: #2fe3a9; color: #07221a; font: 700 10px/15px sans-serif; text-align: center; animation: aw-pop .35s cubic-bezier(.3, 1.6, .5, 1) backwards; }
[class*="st-key-tile"] .story { padding: 8px 8px 0; } [data-testid=stHeading] h2 { padding: 0 0 6px; }
[data-testid=stExpander] details { border: 0; background: none; } [data-testid=stExpander] summary { padding: 0; min-height: 0; } [data-testid=stExpanderDetails] { padding: 12px 0 0; }
[data-testid=stMainBlockContainer] > [data-testid=stVerticalBlock] { gap: 14px; }
.hide { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }

/* The menu */
[data-testid=stSidebar] { border: 0; } [data-testid=stSidebarHeader] { padding-top: 14px; }
[data-testid=stSidebarHeader]::before { content: "AgentWeather"; font-size: 20px; font-weight: 700; letter-spacing: -.02em; color: #2fe3a9; padding-left: 8px; margin-right: auto; }
[data-testid=stSidebarNavLink] { height: auto; padding: 10px 12px; border-radius: 8px; } [data-testid=stSidebarNavLink] * { color: #c3cee0; }
[data-testid=stSidebarNavLink][aria-current=page] { background: linear-gradient(90deg, #143c46, #0f2a3b); } [data-testid=stSidebarNavLink][aria-current=page] * { color: #fff; }
/* On a computer it is a thin row of icons with names, like on the website */
@media (min-width: 861px) {
  [data-testid=stSidebar] { width: 88px !important; min-width: 88px !important; max-width: 88px !important; transform: none !important; } [data-testid=stExpandSidebarButton] { display: none; } [data-testid=stSidebar] > div:not([data-testid=stSidebarContent]), [data-testid=stSidebarCollapseButton], [data-testid=stLogoSpacer], [data-testid=stSidebarUserContent] { display: none; }
  [data-testid=stSidebarContent] { width: 88px; padding: 0 !important; overflow-x: hidden; scrollbar-width: none; scrollbar-gutter: auto; }
  [data-testid=stSidebarHeader] { height: 61px; min-height: 0; margin: 0; padding: 18px 0 0; justify-content: center; align-items: flex-start; } [data-testid=stSidebarHeader]::before { content: "AW"; font-size: 18px; line-height: 27px; padding: 0; margin: 0; }
  [data-testid=stSidebarNav], [data-testid=stSidebarNav] ul, [data-testid=stSidebarNav] li, [data-testid=stSidebarNavLinkContainer] { padding: 0 !important; margin: 0 !important; width: 100%; } [data-testid=stSidebarNav] li { margin-bottom: 6px !important; }
  [data-testid=stSidebarNavLink] { flex-direction: column; align-items: center; gap: 5px; width: 76px; margin: 0 auto; padding: 9px 2px 8px; box-sizing: border-box; transition: background .25s; }
  [data-testid=stSidebarNavLink] * { white-space: normal !important; overflow: visible !important; text-align: center; font-size: 12px; line-height: 1.25 !important; } [data-testid=stSidebarNavLink] [data-testid=stIconMaterial] { width: 22px; height: 22px; font-size: 22px; line-height: 1 !important; } [data-testid=stSidebarNavLink] span:has([data-testid=stIconMaterial]) { width: 22px; height: 22px; }
  [data-testid=stSidebarNavLink][aria-current=page] { background: linear-gradient(180deg, #143c46, #0f2a3b); } [data-testid=stSidebarNavLink][aria-current=page] [data-testid=stIconMaterial] { color: #2fe3a9; }
}
.foot p { font-size: 14px !important; color: #a3b1c7; } .foot a { color: #8fd0ff; }
@media (max-width: 860px) { [data-testid=stMainBlockContainer] { --side: 14px; } .aw .banner { padding-top: 62px; padding-bottom: 28px; } .st-key-room { --bar: 62px; padding-top: 58px; } }""" + "\n" + TOUCH


def room():
    """The first page of the website (web/room.js) as a Streamlit component."""
    parts = [read(name) for name in ("plan.js", "touch.js", "wind.js", "room.js")]   # one file: Streamlit cannot load the parts by itself
    code = re.sub(r"^import .*\n", "", "".join(parts), flags=re.M).replace("export function", "function") + """
export default function ({ parentElement, data }) {
  let box = parentElement.querySelector(".aw-room");
  box.leave?.();
  const report = () => document.querySelector('[class*="st-key-tile_report"]')?.scrollIntoView({ behavior: "smooth" });
  box.leave = room(box, data.weather, { map: data.map, onReport: report });
  return () => box.leave?.();
}"""
    return st.components.v2.component("control_room", html='<div class="aw-room"></div>', css=read("room.css"), js=code)


def motion():
    """The movements of the website (web/follow.js) for all pages except the first. If it fails, the page is just still."""
    parts = [read(name) for name in ("touch.js", "wind.js", "motion.js", "follow.js")]
    code = re.sub(r"^import .*\n", "", "".join(parts), flags=re.M).replace("export function", "function").replace("export const", "const") + """
export default function ({ parentElement, data }) {
  const main = document.querySelector("[data-testid=stMain]");
  if (main) parentElement.still ||= follow(main, data);   // once for each page, also when Streamlit runs again
  return () => { parentElement.still?.(); parentElement.still = null; };
}"""
    return st.components.v2.component("page_motion", html="<i></i>", js=code)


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
    """The top of a page, on a strip of the map."""
    return html(f'<section class="banner"><h1>{escape(title)}</h1><p>{text}</p></section>')


def made(text, who):
    return html(f'<p class="made">{escape(text)} <b>{escape(who)}</b></p>')


def step(name, state, when_text, does, where):
    """One row of the How it works page."""
    word = {"": "Working", "late": "Late", "wait": "Not started yet"}[state]
    return (f'<div class="step"><h3>{escape(name)}</h3><div><p>{escape(does)}</p><p class="small">{escape(where)}</p></div>'
            f'<div><div class="state {state}">{word}</div><div class="small">{escape(when_text)}</div></div></div>')
