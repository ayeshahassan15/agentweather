# AgentWeather dashboard. Run it with:  streamlit run dashboard/app.py
# It shows the data file that the hourly job makes from Hopsworks (see export_web.py).
# So it opens fast and needs no keys.
import os
import sys
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent))

import charts
import look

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
LEVELS = ["advisory", "warning", "severe"]
MODELS = {"naive": "Yesterday's value", "ridge": "Ridge", "random_forest": "Random forest", "sarimax": "SARIMAX", "lstm": "LSTM"}
FEATURES = {m: name for m, (name, _, _) in METRICS.items()} | {"pm2_5": "PM2.5", "pm10": "PM10"}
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
    groups = "".join(f"<div><h4>{title}</h4><p>{escape(text)}</p></div>" for title, text in (
        ("General public", a.general_public), ("Sensitive groups", a.sensitive_groups), ("Outdoor workers", a.outdoor_workers)))
    st.html(look.html(f'<section class="alert">{look.pill(a.level)}<h3>{label(a.metric)}</h3>'
                      f'<div class="small">{look.when(a.starts_at)} to {look.when(a.ends_at)}</div>'
                      f'<div class="three">{groups}</div></section>'))


def level_word(metric, value):
    """The official word for an air quality (US EPA) or UV (WHO) number."""
    if metric == "us_aqi":
        steps = [(50, "Good"), (100, "Moderate"), (150, "Unhealthy for sensitive groups"), (200, "Unhealthy"),
                 (300, "Very unhealthy"), (9999, "Hazardous")]
    elif metric == "uv_index":
        steps = [(2, "Low"), (5, "Moderate"), (7, "High"), (10, "Very high"), (99, "Extreme")]
    else:
        return ""
    return next(word for limit, word in steps if round(value) <= limit)


def compass(angles):
    rad = np.radians(angles.dropna())
    mean = np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360
    return COMPASS[int(mean / 45 + 0.5) % 8]


# ---------------------------------------------------------------- pages

def is_active(alerts):
    """An alert counts until the end of its last hour."""
    return alerts["ends_at"] + pd.Timedelta(hours=1) > now()


def page_forecast():
    data = load()
    past = pd.DataFrame({m: curve(points) for m, points in data["past"].items()})
    ahead = pd.DataFrame({m: curve(points) for m, points in data["forecast"].items()})
    if "temperature" not in ahead:
        st.title("Karachi")
        st.info("There are no forecasts yet. They appear after the agents have run.")
        return
    SKY(data={key: data[key] for key in ("latest", "past", "forecast", "alerts")}, key="sky")

    reports = table("report")
    if len(reports):
        report = reports.iloc[0]
        writer = "the Weather Report Agent" if report.source == "llm" else "the fixed backup text"
        body = "".join(f"<p>{escape(part)}</p>" for part in report.body.split("\n") if part.strip())
        st.html(look.html(f'<article class="report"><div><h2>{escape(report.headline)}</h2>'
                          f'<p class="small">By {writer}, {look.when(report.created_at)}</p></div><div>{body}</div></article>'))

    # one panel per metric: the number now, the range ahead, and the curve
    st.header("Every measure, hour by hour")
    st.html(look.made(f"The big number is the last measurement, {look.when(pd.Timestamp(data['latest']))}. The orange line is the forecast, "
                      "and the light orange area shows how far off it usually is.", "Made by the Forecast Agent, every hour."))
    st.html(look.html('<div class="key"><span><i></i>Last 24 hours</span><span><i class="sun"></i>Forecast</span></div>'))
    metrics = [m for m in METRICS if m in ahead]
    for pair in zip(metrics[::2], metrics[1::2] + [None]):
        for column, metric in zip(st.columns(2, gap="large"), pair):
            if metric is None:
                continue
            name, unit, digits = METRICS[metric]
            current, future = past[metric].iloc[-1], ahead[metric].dropna()
            is_angle = metric == "wind_direction"
            if is_angle:
                big = "From the " + compass(past[metric].tail(1))
            else:
                big = f"{current:.{digits}f} {unit}"
                if metric == "precipitation":
                    ahead_text = f"{future.sum():.1f} mm in total"
                else:
                    ahead_text = f"{future.min():.{digits}f} to {future.max():.{digits}f} {unit}"
            word = f"<span>{level_word(metric, current)}</span>" if level_word(metric, current) else ""
            with column:
                side = look.compass(current) if is_angle else f'<div class="range">Next 24 hours<b>{ahead_text}</b></div>'
                st.html(look.html(f'<div class="metric"><div><h3>{name}</h3><div class="big">{big}{word}</div></div>{side}</div>'
                                  + look.scale(metric, current)))
                error = (data.get("in_use", {}).get(metric) or {}).get("error")
                show(charts.past_and_forecast(past[metric], future, unit, is_angle, metric == "precipitation",
                                              error, 100 if unit == "%" else None))
    with st.expander("Show the forecasts as a table"):
        rows = ahead[metrics].round(1).reset_index(names="time")
        st.html(look.table(rows, {"time": ("Time", "time")} | {m: (label(m), "num") for m in metrics}))
    st.caption("Values are Open-Meteo estimates for the city, not one weather station. Times are Karachi time.")


def page_agents():
    st.title("Alerts and agents")
    st.html(look.made("Fixed rules check every forecast for danger, and the LLM writes the advice for three groups of people.",
                      "Made by the Alert Agent, every hour."))
    alerts, decisions = table("alerts"), table("decisions")
    if alerts.empty:
        st.html(look.html('<p class="fine">No alerts have been written yet.</p>'))
    else:
        alerts = alerts.sort_values("created_at", ascending=False)
        current = is_active(alerts)
        for a in alerts[current].itertuples():
            show_alert(a)
        if not current.any():
            st.html(look.html('<p class="fine">No active alerts right now.</p>'))
        if (~current).any():
            with st.expander(f"Past alerts ({(~current).sum()})"):
                old = alerts[~current].assign(metric=alerts["metric"].map(label))
                st.html(look.table(old, {"starts_at": ("From", "time"), "ends_at": ("To", "time"), "metric": ("Metric", ""),
                                         "level": ("Level", ""), "general_public": ("Message", "long")}))

    st.header("What the agents decided")
    st.html(look.made("The four agents work one after the other: Forecast, Alert, Weather Report, Drift. Each choice they make is saved here.",
                      "Saved in the agent decision log in Hopsworks."))
    if decisions.empty:
        st.info("The agents have not run yet.")
        return
    chosen = st.segmented_control("Agent", ["all"] + sorted(decisions["agent"].unique()), default="all",
                                  format_func=str.capitalize, label_visibility="collapsed")
    if chosen and chosen != "all":
        decisions = decisions[decisions["agent"] == chosen]
    names = {m: label(m) for m in METRICS}
    decisions = decisions.assign(agent=decisions["agent"].str.capitalize(),
                                 decision=[look.readable(d, names).replace("_", " ") for d in decisions["decision"]])
    st.html(look.table(decisions, {"time": ("Time", "time"), "agent": ("Agent", ""), "decision": ("Decision", ""),
                                   "detail": ("Detail", "")}))


def page_monitoring():
    st.title("Drift and failures")
    st.html(look.made("Drift means the world has changed and the models may get worse. When a bar passes the limit, the agent warns the team "
                      "on GitHub and starts a new training.", "Made by the Drift Agent, once a day."))
    drift = table("drift")
    if drift.empty:
        st.info("No drift checks have been saved yet.")
    else:
        drift = drift.assign(name=drift["metric"].map(label))
        for column, kind, title, text in zip(
                st.columns(2, gap="large"), ("data", "model"), ("Data drift", "Model drift"),
                ("Is the weather of the last 7 days unusual for the season? The training data is the comparison.",
                 "Are recent forecasts worse than usual? The validation error is the comparison.")):
            part = drift[drift["drift_type"] == kind]
            with column:
                st.header(title)
                st.write(text)
                if len(part):
                    show(charts.drift_bars(part))
                    st.caption(f"Checked {look.when(part['time'].max())}. A bar past the line means drift.")
                else:
                    st.html(look.html('<p class="fine">This check starts after about 2 days of finished forecasts.</p>'))
        st.header("Drift events")
        events = table("drift_events")
        if len(events):
            events["metric"] = events["metric"].map(label)
            st.html(look.table(events, {"time": ("Time", "time"), "metric": ("Metric", ""), "drift_type": ("Type", ""),
                                        "score": ("Score", "num"), "threshold": ("Limit", "num"), "action": ("What the agent did", "")}))
        else:
            st.html(look.html('<p class="fine">No drift has been detected.</p>'))

    st.header("LLM calls")
    st.html(look.made("The Alert Agent and the Weather Report Agent ask a language model (Groq) to write. If it fails, a fixed text is used.",
                      "Every call is saved."))
    calls = load()["calls"]
    if not calls["count"]:
        st.info("No LLM calls yet.")
    else:
        st.html(look.figures([("calls", calls["count"]), ("successful", f"{calls['success']:.0%}"),
                              ("typical time", f"{calls['seconds']:.1f} s"), ("failed calls", len(load()["failures"]))]))
        with st.expander("Newest calls with prompt and response"):
            newest = pd.DataFrame(calls["newest"])
            newest["time"] = pd.to_datetime(newest["time"])
            st.html(look.table(newest, {"time": ("Time", "time"), "agent": ("Agent", ""), "status": ("Status", ""),
                                        "prompt": ("Prompt", "long"), "response": ("Response", "long")}))
    st.header("Failed calls")
    failures = table("failures")
    if failures.empty:
        st.html(look.html('<p class="fine">No failures so far.</p>'))
    else:
        st.html(look.table(failures, {"time": ("Time", "time"), "agent": ("Agent", ""), "kind": ("Kind", ""),
                                      "error": ("Error", "long")}))


def page_models():
    st.title("Models")
    scores = table("scores")
    if scores.empty:
        st.info("No training run has been saved yet.")
        return
    st.html(look.made("Every day five models compete on the newest 30 days, which they did not learn from. A new model replaces the "
                      f"current one only when it is better. This run: {look.when(scores['time'].max())}.",
                      "Made by the training pipeline, every day and after drift."))
    scores = scores.assign(model=scores["model"].map(lambda m: MODELS.get(m, m)))
    metric = st.pills("Metric", [m for m in METRICS if m in set(scores["metric"])], format_func=label,
                      default="temperature", label_visibility="collapsed") or "temperature"
    mine = scores[scores["metric"] == metric].sort_values("rmse")
    left, right = st.columns(2, gap="large")
    with left:
        st.header(f"{mine['model'].iloc[0]} had the smallest error")
        show(charts.bars(mine["model"], mine["rmse"], METRICS[metric][1], height=60 + 40 * len(mine), horizontal=True, best=0))
        st.html(look.table(mine, {"model": ("Model", ""), "rmse": ("RMSE", "num"), "mae": ("MAE", "num"), "r2": ("R²", "num")}))
        st.caption("The bars show RMSE, the typical error: shorter is better. Yesterday's value means: "
                   "the same value as 24 hours before." + (" R² has no meaning for an angle." if metric == "wind_direction" else ""))
    with right:
        shap = table("shap")
        shap = shap[shap["metric"] == metric] if len(shap) else shap
        if len(shap):
            shap = shap.sort_values("importance", ascending=False)
            st.header("What drives the forecast")
            show(charts.bars([(name := look.readable(f, FEATURES).replace("_", " "))[:1].upper() + name[1:] for f in shap["feature"]], shap["importance"], height=400, horizontal=True))
            st.caption(f"SHAP values of the {MODELS.get(shap['model'].iloc[0], '')} model. A longer bar moves the forecast more. "
                       "If SARIMAX or yesterday's value wins, we explain the best model that uses features.")

    history = load()["history"].get(metric)
    if history and metric != "wind_direction":
        st.header("Forecast against reality")
        st.html(look.made("Each forecast here used only data from 24 hours before that hour. It fills up to 7 days as the system runs.",
                          "Made from the Forecast Ledger."))
        show(charts.lines({"What happened": curve(history["actual"]), "Forecast": curve(history["forecast"])},
                          METRICS[metric][1]))


def page_data():
    data = load()
    st.title("Explore the data")
    st.html(look.made(f"What a year of Karachi weather looks like: {data['hours']:,} hours since {pd.Timestamp(data['first']):%d %b %Y}. "
                      "We looked at this before we chose the models.", "Made by the feature pipeline."))
    metric = st.pills("Metric", list(data["eda"]), format_func=label, default="temperature",
                      label_visibility="collapsed") or "temperature"
    name, unit, _ = METRICS[metric]
    eda = data["eda"][metric]
    st.header(f"{name}, average of each day")
    show(charts.lines({name: curve(eda["daily"])}, unit))
    a, b, c = st.columns(3, gap="large")
    with a:
        st.subheader("By hour of the day")
        show(charts.bars(eda["hour"]["x"], eda["hour"]["y"], unit))
    with b:
        st.subheader("By month")
        names = [pd.Timestamp(2024, int(m), 1).strftime("%b") for m in eda["month"]["x"]]
        show(charts.bars(names, eda["month"]["y"], unit))
    with c:
        st.subheader("Hours at each value")
        show(charts.bars(eda["values"]["x"], eda["values"]["y"]))
    st.header("Which values move together")
    names = ["PM2.5" if m == "pm2_5" else label(m) for m in data["correlation"]["names"]]
    show(charts.correlation(pd.DataFrame(data["correlation"]["z"], index=names, columns=names)))
    st.caption("Correlation: 1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link.")


def page_how():
    data = load()
    st.title("How it works")
    st.html(look.made("AgentWeather runs by itself. Each part below hands its result to the next one.", "All of it runs on GitHub Actions and Hopsworks."))
    decisions = table("decisions")

    def state(time, hours):
        """Working, late or not started, from the last time a part ran."""
        if time is None or pd.isna(time):
            return "wait", ""
        return "late" if now() - time > pd.Timedelta(hours=hours) else "", f"Last: {look.when(time)}"

    def agent(name):
        return decisions.loc[decisions["agent"] == name, "time"].max() if len(decisions) else None

    def newest(name, column):
        rows = table(name)
        return rows[column].max() if len(rows) else None

    rows = [("Data collection", pd.Timestamp(data["latest"]), 3, "Gets the newest weather and air quality from Open-Meteo and OpenWeather, fills gaps and calculates features.",
             "Every hour. Code: feature_pipeline. See it on: Explore the data"),
            ("Forecast Agent", agent("forecast"), 3, "Takes the best model of each measure and forecasts the next 24 hours.",
             "Every hour. Code: agents/forecast_agent.py. See it on: Forecast"),
            ("Alert Agent", agent("alert"), 3, "Checks the forecasts for danger with fixed rules and writes advice.",
             "Every hour. Code: agents/alert_agent.py. See it on: Alerts and agents"),
            ("Weather Report Agent", newest("report", "created_at"), 27, "Writes the news report. A check blocks any number that is not in the forecast.",
             "Every day and after a new alert. Code: agents/report_agent.py. See it on: Forecast"),
            ("Drift Agent", newest("drift", "time"), 27, "Checks if the weather or the errors have changed, warns the team and asks for training.",
             "Every day. Code: agents/drift_agent.py. See it on: Drift and failures"),
            ("Model training", newest("scores", "time"), 27, "Trains Ridge, Random forest, SARIMAX and LSTM, compares them with yesterday's value and keeps the best.",
             "Every day and after drift. Code: training_pipeline. See it on: Models")]
    st.html(look.html("".join(look.step(name, *state(time, hours), does, where) for name, time, hours, does, where in rows)))
    st.header("Which model makes which forecast")
    use = pd.DataFrame([{"metric": label(m), "model": MODELS.get(u["model"], "Backup: yesterday's value"), "version": u["version"], "error": u["error"]}
                        for m, u in data.get("in_use", {}).items()])
    if len(use):
        st.html(look.table(use, {"metric": ("Measure", ""), "model": ("Model in use", ""), "version": ("Version", "num"), "error": ("Usual error", "num")}))
    else:
        st.info("This list appears after the next hourly run.")


SKY = st.components.v2.component("sky", js=(look.WEB / "sky.js").read_text(encoding="utf8"), isolate_styles=False)
st.html(f"<style>{look.CSS}</style>")
st.navigation([
    st.Page(page_forecast, title="Forecast", default=True),
    st.Page(page_agents, title="Alerts and agents", url_path="agents"),
    st.Page(page_monitoring, title="Drift and failures", url_path="monitoring"),
    st.Page(page_models, title="Models", url_path="models"),
    st.Page(page_data, title="Explore the data", url_path="data"),
    st.Page(page_how, title="How it works", url_path="how"),
], position="top").run()
