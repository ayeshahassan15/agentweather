# AgentWeather dashboard. Run it with:  streamlit run dashboard/app.py
# It only reads tables from Hopsworks. All the work is done by the hourly and daily jobs.
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
for folder in ("feature_pipeline", "dashboard"):
    if str(ROOT / folder) not in sys.path:
        sys.path.append(str(ROOT / folder))

import charts
import store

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


@st.cache_data(ttl=20 * 60, show_spinner="Reading data from Hopsworks (this can take a minute)...")
def table(name):
    """One table from the Feature Store, kept in memory for 20 minutes."""
    if name != "weather_features":
        return store.read_table(name)
    try:
        return store.read_table(name, required=True)
    except Exception:
        store.forget_connection()   # maybe the connection got old: try once more
        return store.read_table(name, required=True)


def features():
    try:
        return table("weather_features").sort_values("time").reset_index(drop=True)
    except Exception as e:
        st.error(f"The data store cannot be reached right now ({type(e).__name__}). Please try again in a few minutes.")
        st.stop()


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
    data = features()
    latest = data["time"].max()
    st.title("Karachi: the next 24 hours")
    age = (now() - latest) / pd.Timedelta(hours=1)
    st.caption(f"Newest data: {latest:%a %d %b %Y, %H:%M} (Karachi time). Values are Open-Meteo estimates for the city, not one weather station.")
    if age > 4:
        st.warning(f"The newest data is {age:.0f} hours old. The hourly job may be delayed.")

    reports = table("weather_reports")
    if len(reports):
        report = reports.sort_values("created_at").iloc[-1]
        with st.container(border=True):
            st.subheader(report.headline)
            st.write(report.body)
            writer = "the Weather Report Agent (LLM)" if report.source == "llm" else "the fixed backup text"
            st.caption(f"Written by {writer}, {report.created_at:%a %d %b, %H:%M}")

    ledger = table("forecast_ledger")
    coming = ledger[ledger["target_time"] > latest] if len(ledger) else ledger
    if coming.empty:
        st.info("There are no forecasts yet. They appear after the agents have run.")
        return
    ahead = coming.pivot_table(index="target_time", columns="metric", values="forecast")
    past = data.set_index("time").loc[latest - pd.Timedelta(hours=24):]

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
    alerts, decisions = table("alerts"), table("agent_decision_log")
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
    st.dataframe(decisions.sort_values("time", ascending=False).head(200)[["time", "agent", "decision", "detail"]],
                 hide_index=True, width="stretch")


def page_monitoring():
    st.title("Drift and failures")
    drift = table("drift_log")
    if drift.empty:
        st.info("No drift checks have been saved yet.")
    else:
        drift = drift.sort_values("time").assign(name=lambda d: d["metric"].map(label))
        newest = drift.drop_duplicates(["metric", "drift_type"], keep="last")
        for column, kind, title in zip(st.columns(2), ("data", "model"),
                                       ("Data drift: last 7 days against the same season in the training data",
                                        "Model drift: recent error against the usual error")):
            part = newest[newest["drift_type"] == kind]
            with column:
                if len(part):
                    show(charts.drift_bars(part, title.split(":")[0]))
                    st.caption(title.split(": ")[1].capitalize() + f". Checked {part['time'].max():%d %b, %H:%M}.")
                else:
                    st.info(title.split(":")[0] + " needs about 2 days of finished forecasts first.")
        st.subheader("Drift events")
        events = drift[drift["drift_detected"] == 1].sort_values("time", ascending=False)
        if len(events):
            st.dataframe(events[["time", "name", "drift_type", "score", "threshold", "action"]].round(2),
                         hide_index=True, width="stretch")
        else:
            st.success("No drift has been detected.")

    st.subheader("LLM calls")
    calls = table("agent_call_log")
    if calls.empty:
        st.info("No LLM calls yet.")
    else:
        a, b, c = st.columns(3)
        a.metric("Calls", len(calls))
        b.metric("Successful", f"{(calls['status'] == 'success').mean():.0%}")
        c.metric("Typical time", f"{calls['latency_ms'].median() / 1000:.1f} s")
        with st.expander("Newest calls with prompt and response"):
            st.dataframe(calls.sort_values("time", ascending=False).head(50).drop(columns="call_id"),
                         hide_index=True, width="stretch")
    st.subheader("Failed calls")
    failures = table("agent_failure_log")
    if failures.empty:
        st.success("No failures.")
    else:
        st.dataframe(failures.sort_values("time", ascending=False).head(100)[["time", "agent", "kind", "error"]],
                     hide_index=True, width="stretch")


def page_models():
    st.title("Models")
    scores = table("model_scores")
    if scores.empty:
        st.info("No training run has been saved yet.")
        return
    scores = scores[scores["time"] == scores["time"].max()]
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
        shap = table("model_explanations")
        shap = shap[(shap["metric"] == metric) & (shap["time"] == shap["time"].max())] if len(shap) else shap
        if len(shap):
            shap = shap.sort_values("importance", ascending=False)
            show(charts.bars(shap["feature"], shap["importance"],
                             f"What drives the forecast (SHAP, {shap['model'].iloc[0]})", height=400, horizontal=True))
            st.caption("Longer bar: this feature moves the forecast more. If SARIMAX or naive wins, "
                       "we explain the best model that uses features.")

    ledger = table("forecast_ledger")
    if len(ledger):
        actual = features().set_index("time")[metric]
        done = ledger[(ledger["metric"] == metric) & ledger["target_time"].isin(actual.index)]
        done = done.set_index("target_time")["forecast"].sort_index().iloc[-168:]
        if len(done) > 1 and metric != "wind_direction":
            show(charts.lines({"What happened": actual.loc[done.index], "What we forecast 24 h before": done},
                              "Forecast against reality, last 7 days", METRICS[metric][1]))


def page_data():
    data = features()
    st.title("Explore the data")
    st.caption(f"{len(data):,} hours, {data['time'].min():%d %b %Y} to {data['time'].max():%d %b %Y}")
    metric = st.selectbox("Metric", [m for m in METRICS if m != "wind_direction"], format_func=label)
    name, unit, _ = METRICS[metric]
    daily = data.set_index("time")[metric].resample("D").mean()
    show(charts.lines({name: daily}, f"{name}: average per day", unit))
    a, b, c = st.columns(3)
    with a:
        by_hour = data.groupby("hour")[metric].mean()
        show(charts.bars(by_hour.index, by_hour, "By hour of the day", unit))
    with b:
        by_month = data.groupby("month")[metric].mean()
        names = [pd.Timestamp(2024, m, 1).strftime("%b") for m in by_month.index]
        show(charts.bars(names, by_month, "By month", unit))
    with c:
        counts, edges = np.histogram(data[metric].dropna(), bins=20)
        show(charts.bars((edges[:-1] + edges[1:]) / 2, counts, "How often each value happens (hours)"))
    numbers = [m for m in METRICS if m != "wind_direction"] + ["pm2_5"]
    corr = data[numbers].rename(columns={**{m: label(m) for m in METRICS}, "pm2_5": "PM2.5"}).corr()
    show(charts.correlation(corr, "Which values move together (correlation)"))
    st.caption("1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link.")


st.navigation([
    st.Page(page_forecast, title="Forecast", icon="⛅", default=True),
    st.Page(page_agents, title="Alerts and agents", icon="🚨", url_path="agents"),
    st.Page(page_monitoring, title="Drift and failures", icon="📉", url_path="monitoring"),
    st.Page(page_models, title="Models", icon="🧠", url_path="models"),
    st.Page(page_data, title="Explore the data", icon="🔎", url_path="data"),
], position="top").run()
