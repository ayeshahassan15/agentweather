# Weather Report Agent: one news-style report, every day and after each new alert.
import common
import numpy as np
import pandas as pd

from alert_agent import describe
from llm import call_llm, check_numbers
from store import save_table

AGENT = "report"
DAILY_HOUR = 6   # the daily report comes with the first run after 6 AM


def why_now(state):
    """Return the reason to write a report now, or '' if there is none."""
    if len(state["new_alerts"]):
        return "new alert"
    reports, now = state["reports"], common.now()
    written_today = len(reports) and (reports["created_at"].dt.date == now.date()).any()
    if now.hour >= DAILY_HOUR and not written_today:
        return "daily"
    return ""


def build_facts(forecasts, hazards):
    """Turn the forecast table into short sentences the LLM can use."""
    f = forecasts.pivot_table(index="target_time", columns="metric", values="forecast")
    facts = [f"Period: {f.index.min():%A} {common.clock(f.index.min())} to "
             f"{f.index.max():%A} {common.clock(f.index.max())}"]
    for metric in ("temperature", "us_aqi", "humidity", "uv_index", "wind_speed"):
        if metric in f:
            name, unit = common.METRICS[metric]
            low, high = f[metric].min(), f[metric].max()
            facts.append(f"{name}: lowest {low:.0f}{unit} around {common.clock(f[metric].idxmin())}, "
                         f"highest {high:.0f}{unit} around {common.clock(f[metric].idxmax())}")
    if "wind_direction" in f:
        rad = np.radians(f["wind_direction"].dropna())   # average on a circle
        mean = np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean()))
        facts.append(f"Wind: mostly from the {common.compass(mean)}")
    if "precipitation" in f:
        facts.append(f"Total rain: {f['precipitation'].sum():.1f} mm")
    if "precipitation_probability" in f:
        facts.append(f"Highest chance of rain: {f['precipitation_probability'].max():.0f}%")
    facts += [f"Alert ({h['level']}): {describe(h)}" for h in hazards] or ["Alerts: none"]
    return facts


def run(state):
    reason = why_now(state)
    if state["forecasts"].empty:
        return {"decisions": [common.decision(AGENT, "no report", "there are no forecasts")]}

    facts = build_facts(state["forecasts"], state["active_hazards"])
    prompt = (
        "You are a weather news presenter in Karachi, Pakistan.\n"
        "Write one report for the next 24 hours in 90 to 150 words. The first line is a short headline, "
        "then an empty line, then 2 short paragraphs. Friendly, clear, simple English. No markdown and no lists.\n"
        "Cover temperature, air quality, rain, humidity, UV and wind, and mention every alert.\n"
        "Use only these facts. Do not add any other numbers. Say when something happens only if a fact gives the time.\n\nFACTS:\n- " + "\n- ".join(facts)
    )

    def check(text):
        text = text.strip().replace("**", "")
        if not 40 <= len(text.split()) <= 260 or "\n" not in text:
            raise ValueError("the report has the wrong length or no headline")
        check_numbers(text, prompt)
        return text

    text, calls, failures = call_llm(AGENT, prompt, check)
    decisions = [common.decision(AGENT, f"wrote a report ({reason})")]
    source = "llm"
    if text is None:
        # Fallback: a plain report from the same facts
        source = "template"
        text = "Karachi weather for the next 24 hours\n\n" + ". ".join(f.rstrip(".") for f in facts) + "."
        decisions.append(common.decision(AGENT, "used the fixed report text", "the LLM was not usable"))

    headline, _, body = text.partition("\n")
    created = common.now()
    report = pd.DataFrame([{
        "report_id": f"{created:%Y%m%d%H%M%S}", "created_at": created, "reason": reason,
        "headline": headline.strip(), "body": body.strip(), "source": source,
    }])
    save_table("weather_reports", report)
    return {"report": f"{headline.strip()}\n\n{body.strip()}", "decisions": decisions,
            "calls": calls, "failures": failures}
