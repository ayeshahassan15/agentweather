# AgentWeather dashboard. Run it with:  streamlit run dashboard/app.py
# It shows the data file that the hourly job makes from Hopsworks (see export_web.py).
# So it opens fast and needs no keys.
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent))

import charts

DATA_URL = os.getenv(
    "DATA_URL", "https://raw.githubusercontent.com/ayeshahassan15/agentweather/dashboard-data/data.json")

st.set_page_config(page_title="AgentWeather Karachi", page_icon="⛅", layout="wide")

METRICS = {   # column: (name, unit, decimals)
    "temperature": ("Temperature", "°C", 1),
    "us_aqi": ("Air quality (US AQI)", "", 0),
    "precipitation": ("Rain", "mm", 1),
    "precipitation_probability": ("Chance of rain", "%", 0),
    "humidity": ("Humidity", "%", 0),
    "uv_index": ("UV index", "", 1),
    "wind_speed": ("Wind speed", "m/s", 1),
    "wind_direction": ("Wind direction", "°", 0),
}
LEVEL_ICONS = {"advisory": "🟡 Advisory", "warning": "🟠 Warning", "severe": "🔴 Severe"}
COMPASS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]


def label(metric):
    return METRICS[metric][0]


def now():
    return pd.Timestamp.now(tz="Asia/Karachi").tz_localize(None)


@st.cache_data(ttl=10 * 60, show_spinner="Loading the newest forecasts...")
def download():
    """The data file, kept in memory for 10 minutes."""
    reply = requests.get(DATA_URL, timeout=30)
    reply.raise_for_status()
    return reply.json()


def load():
    try:
        return download()
    except Exception as e:
        st.error(f"The forecasts cannot be loaded right now ({type(e).__name__}). Please try again in a few minutes.")
        st.stop()


def table(name):
    """One list from the data file as a table, with real dates in the time columns."""
    df = pd.DataFrame(load()[name])
    for col in ("time", "created_at", "starts_at", "ends_at"):
        if col in df:
            df[col] = pd.to_datetime(df[col])
    return df


def curve(points):
    """{"x": [...], "y": [...]} from the data file as a pandas Series."""
    x = pd.to_datetime(points["x"]) if points["x"] and isinstance(points["x"][0], str) else points["x"]
    return pd.Series(points["y"], index=x, dtype=float)


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def show_alert(a):
    with st.container(border=True):
        st.markdown(f"**{LEVEL_ICONS[a.level]}: {label(a.metric)}**")
        st.caption(f"{a.starts_at:%a %d %b, %H:%M} to {a.ends_at:%a %d %b, %H:%M} (Karachi time)")
        for column, title, text in zip(st.columns(3),
                                       ("General public", "Sensitive groups", "Outdoor workers"),
                                       (a.general_public, a.sensitive_groups, a.outdoor_workers)):
            column.markdown(f"**{title}**")
            column.write(text)


# ---------------------------------------------------------------- pages

def page_forecast():
    data = load()
    latest = pd.Timestamp(data["latest"])
    st.title("Karachi: the next 24 hours")
    age = (now() - latest) / pd.Timedelta(hours=1)
    st.caption(f"Newest data: {latest:%a %d %b %Y, %H:%M} (Karachi time). Values are Open-Meteo estimates for the city, not one weather station.")
    if age > 4:
        st.warning(f"The newest data is {age:.0f} hours old. The hourly job may be delayed.")

    reports = table("report")
    if len(reports):
        report = reports.iloc[0]
        with st.container(border=True):
            st.subheader(report.headline)
            st.write(report.body)
            writer = "the Weather Report Agent (LLM)" if report.source == "llm" else "the fixed backup text"
            st.caption(f"Written by {writer}, {report.created_at:%a %d %b, %H:%M}")

    ahead = pd.DataFrame({m: curve(points) for m, points in data["forecast"].items()})
    if ahead.empty:
        st.info("There are no forecasts yet. They appear after the agents have run.")
        return
    past = pd.DataFrame({m: curve(points) for m, points in data["past"].items()})

    # one card per brief metric
    cards = st.columns(6)
    for card, metric in zip(cards, ("temperature", "us_aqi", "precipitation_probability",
                                    "humidity", "uv_index", "wind_speed")):
        if metric not in ahead:
            continue
        name, unit, digits = METRICS[metric]
        low, high = ahead[metric].min(), ahead[metric].max()
        with card.container(border=True):
            st.metric(name, f"{past[metric].iloc[-1]:.{digits}f} {unit}",
                      help="Now. The line below shows the range for the next 24 hours.")
            st.caption(f"Next 24 h: {low:.{digits}f} to {high:.{digits}f} {unit}")
    notes = []
    if "precipitation" in ahead:
        notes.append(f"Total rain expected: **{ahead['precipitation'].sum():.1f} mm**.")
    if "wind_direction" in ahead:
        rad = np.radians(ahead["wind_direction"].dropna())
        mean = np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360
        notes.append(f"Wind mostly from the **{COMPASS[int(mean / 45 + 0.5) % 8]}**.")
    st.markdown(" ".join(notes))

    alerts = table("alerts")
    active = alerts[alerts["ends_at"] >= latest] if len(alerts) else alerts
    if len(active):
        # one line per metric: only its worst level
        order = active["level"].map(list(LEVEL_ICONS).index)
        active = active.assign(order=order).sort_values("order", ascending=False).drop_duplicates("metric")
        st.warning(f"{len(active)} active alert(s): "
                   + ", ".join(f"{LEVEL_ICONS[a.level]} {label(a.metric)}" for a in active.itertuples())
                   + ". Details are on the Alerts page.")
    else:
        st.success("No hazard alerts for the next 24 hours.")

    for pair in np.array_split([m for m in METRICS if m in ahead], 4):
        for column, metric in zip(st.columns(2), pair):
            with column:
                show(charts.past_and_forecast(past[metric], ahead[metric].dropna(), label(metric),
                                              METRICS[metric][1], metric == "wind_direction"))
    with st.expander("Show the forecasts as a table"):
        st.dataframe(ahead[[m for m in METRICS if m in ahead]].round(1).rename(columns=label), width="stretch")


def page_agents():
    st.title("Alerts and agent activity")
    alerts, decisions = table("alerts"), table("decisions")
    st.subheader("Alerts")
    if alerts.empty:
        st.info("No alerts have been written yet.")
    else:
        alerts = alerts.sort_values("created_at", ascending=False)
        current = alerts["ends_at"] >= now()
        for a in alerts[current].itertuples():
            show_alert(a)
        if not current.any():
            st.success("No active alerts right now.")
        if (~current).any():
            with st.expander(f"Past alerts ({(~current).sum()})"):
                st.dataframe(alerts[~current].drop(columns=["alert_id", "side"]), hide_index=True, width="stretch")

    st.subheader("What the agents decided")
    if decisions.empty:
        st.info("The agents have not run yet.")
        return
    names = ["all"] + sorted(decisions["agent"].unique())
    chosen = st.segmented_control("Agent", names, default="all")
    if chosen and chosen != "all":
        decisions = decisions[decisions["agent"] == chosen]
    st.dataframe(decisions[["time", "agent", "decision", "detail"]],
                 hide_index=True, width="stretch")


def page_monitoring():
    st.title("Drift and failures")
    drift = table("drift")
    if drift.empty:
        st.info("No drift checks have been saved yet.")
    else:
        drift = drift.assign(name=drift["metric"].map(label))
        for column, kind, title in zip(st.columns(2), ("data", "model"),
                                       ("Data drift: last 7 days against the same season in the training data",
                                        "Model drift: recent error against the usual error")):
            part = drift[drift["drift_type"] == kind]
            with column:
                if len(part):
                    show(charts.drift_bars(part, title.split(":")[0]))
                    st.caption(title.split(": ")[1].capitalize() + f". Checked {part['time'].max():%d %b, %H:%M}.")
                else:
                    st.info(title.split(":")[0] + " needs about 2 days of finished forecasts first.")
        st.subheader("Drift events")
        events = table("drift_events")
        if len(events):
            events["name"] = events["metric"].map(label)
            st.dataframe(events[["time", "name", "drift_type", "score", "threshold", "action"]].round(2),
                         hide_index=True, width="stretch")
        else:
            st.success("No drift has been detected.")

    st.subheader("LLM calls")
    calls = load()["calls"]
    if not calls["count"]:
        st.info("No LLM calls yet.")
    else:
        a, b, c = st.columns(3)
        a.metric("Calls", calls["count"])
        b.metric("Successful", f"{calls['success']:.0%}")
        c.metric("Typical time", f"{calls['seconds']:.1f} s")
        with st.expander("Newest calls with prompt and response"):
            st.dataframe(pd.DataFrame(calls["newest"]), hide_index=True, width="stretch")
    st.subheader("Failed calls")
    failures = table("failures")
    if failures.empty:
        st.success("No failures.")
    else:
        st.dataframe(failures[["time", "agent", "kind", "error"]],
                     hide_index=True, width="stretch")


def page_models():
    st.title("Models")
    scores = table("scores")
    if scores.empty:
        st.info("No training run has been saved yet.")
        return
    st.caption(f"Training run of {scores['time'].max():%d %b %Y, %H:%M}. "
               "Scores are for the newest 30 days, which the models did not learn from.")
    metric = st.selectbox("Metric", list(METRICS), format_func=label)
    mine = scores[scores["metric"] == metric].sort_values("rmse")
    left, right = st.columns(2)
    with left:
        show(charts.bars(mine["model"], mine["rmse"], "RMSE per model (lower is better)", METRICS[metric][1],
                         horizontal=True))
        st.dataframe(mine[["model", "rmse", "mae", "r2"]].round(3), hide_index=True, width="stretch")
        st.caption(f"Best in this run: {mine['model'].iloc[0]}. Naive means: same value as 24 hours before."
                   + (" R² has no meaning for an angle." if metric == "wind_direction" else ""))
    with right:
        shap = table("shap")
        shap = shap[shap["metric"] == metric] if len(shap) else shap
        if len(shap):
            shap = shap.sort_values("importance", ascending=False)
            show(charts.bars(shap["feature"], shap["importance"],
                             f"What drives the forecast (SHAP, {shap['model'].iloc[0]})", height=400, horizontal=True))
            st.caption("Longer bar: this feature moves the forecast more. If SARIMAX or naive wins, "
                       "we explain the best model that uses features.")

    history = load()["history"].get(metric)
    if history and metric != "wind_direction":
        show(charts.lines({"What happened": curve(history["actual"]),
                           "What we forecast 24 h before": curve(history["forecast"])},
                          "Forecast against reality, last 7 days", METRICS[metric][1]))


def page_data():
    data = load()
    st.title("Explore the data")
    st.caption(f"{data['hours']:,} hours of data since {pd.Timestamp(data['first']):%d %b %Y}")
    metric = st.selectbox("Metric", list(data["eda"]), format_func=label)
    name, unit, _ = METRICS[metric]
    eda = data["eda"][metric]
    show(charts.lines({name: curve(eda["daily"])}, f"{name}: average per day", unit))
    a, b, c = st.columns(3)
    with a:
        show(charts.bars(eda["hour"]["x"], eda["hour"]["y"], "By hour of the day", unit))
    with b:
        names = [pd.Timestamp(2024, int(m), 1).strftime("%b") for m in eda["month"]["x"]]
        show(charts.bars(names, eda["month"]["y"], "By month", unit))
    with c:
        show(charts.bars(eda["values"]["x"], eda["values"]["y"], "How often each value happens (hours)"))
    names = ["PM2.5" if m == "pm2_5" else label(m) for m in data["correlation"]["names"]]
    corr = pd.DataFrame(data["correlation"]["z"], index=names, columns=names)
    show(charts.correlation(corr, "Which values move together (correlation)"))
    st.caption("1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link.")


st.navigation([
    st.Page(page_forecast, title="Forecast", icon="⛅", default=True),
    st.Page(page_agents, title="Alerts and agents", icon="🚨", url_path="agents"),
    st.Page(page_monitoring, title="Drift and failures", icon="📉", url_path="monitoring"),
    st.Page(page_models, title="Models", icon="🧠", url_path="models"),
    st.Page(page_data, title="Explore the data", icon="🔎", url_path="data"),
], position="top").run()
