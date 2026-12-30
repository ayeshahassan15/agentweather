# AgentWeather dashboard. Run it with:  streamlit run dashboard/app.py
# It shows the data file that the hourly job makes from Hopsworks (see export_web.py).
# So it opens fast and needs no keys.
import importlib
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

# Streamlit Cloud keeps old copies of these two files in memory after an update, so we load them again
importlib.reload(charts)
importlib.reload(look)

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


def tile(name):
    """A white card (the look is in web/look.css)."""
    return st.container(key=f"tile_{name}")


def page_top(title, text, who):
    """Every page starts the same: a banner with a title, what the page shows and what makes it."""
    st.html(look.banner(title, f"{escape(text)} <b>{escape(who)}</b>"))


def show_alert(a):
    groups = "".join(f"<div><h4>{title}</h4><p>{escape(text)}</p></div>" for title, text in (
        ("General public", a.general_public), ("Sensitive groups", a.sensitive_groups), ("Outdoor workers", a.outdoor_workers)))
    with tile(f"alert_{a.Index}"):
        st.html(look.html(f'<section class="alert">{look.pill(a.level)}<h3>{label(a.metric)}</h3>'
                          f'<div class="small">{look.when(a.starts_at)} to {look.when(a.ends_at)}</div>'
                          f'<div class="three">{groups}</div></section>'))


def air_word(value):
    """The official US EPA word for an air quality number."""
    steps = [(50, "good"), (100, "moderate"), (150, "unhealthy for sensitive groups"), (200, "unhealthy"), (300, "very unhealthy"), (9999, "hazardous")]
    return next(word for limit, word in steps if round(value) <= limit)


def outlook(current, future, rain):
    """The weather of the next hours in a few words, for the banner."""
    sky = f"{rain:.1f} mm of rain expected" if rain >= 0.1 else "Dry"
    big = [(time, word, future[time]) for time, word in ((future.idxmin(), "falling"), (future.idxmax(), "rising")) if abs(future[time] - current) >= 2]
    if not big:
        return sky + ", temperature stays about the same"
    time, word, value = min(big)
    return f"{sky}, {word} to {value:.0f}°C by {time:%H:%M}"


PARTS = ["Night", "Morning", "Afternoon", "Evening"]   # 6 hours each, from midnight


def parts_of_day(ahead):
    """The next four parts of the day: [(name, rows)]. A part with fewer than 3 hours left is not shown."""
    groups = ahead.groupby([ahead.index.date, ahead.index.hour // 6])
    return [(PARTS[part], rows) for (_, part), rows in groups if len(rows) >= 3][:4]


MEANING = {   # one line above the big chart
    "temperature": "The air temperature, 2 metres above the ground.",
    "us_aqi": "A score for dirty air. Up to 50 is good. Above 100 is unhealthy for sensitive people.",
    "precipitation": "How much rain falls in each hour.",
    "precipitation_probability": "How likely it is to rain in each hour.",
    "humidity": "How much water is in the air. Below 30% feels dry.",
    "uv_index": "How strong the sun is on your skin. From 3, use sun protection.",
    "wind_speed": "How fast the wind blows. 10 m/s is 36 km/h.",
    "wind_direction": "Where the wind comes from. Each dot is one hour.",
}


def next_hours(metric, future):
    """The next 24 hours of one measure in a few words."""
    _, unit, digits = METRICS[metric]
    after = unit if unit in ("%", "°C") else f" {unit}"
    if metric == "wind_direction":
        return f"{compass(future)} next"
    if metric == "precipitation":
        return f"{future.sum():.1f} mm in total"
    if metric in ("precipitation_probability", "uv_index"):
        return f"up to {future.max():.{digits}f}{after}".strip()
    shown = 0 if metric == "temperature" else digits
    return f"{future.min():.{shown}f} to {future.max():.{shown}f}{after}".strip()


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
        page_top("Karachi", "There are no forecasts yet.", "They appear after the agents have run.")
        return
    current, latest = past.iloc[-1], pd.Timestamp(data["latest"])
    rain = ahead["precipitation"].sum() if "precipitation" in ahead else 0
    future = ahead["temperature"].dropna()
    error = lambda metric: (data.get("in_use", {}).get(metric) or {}).get("error")
    facts = []
    if "us_aqi" in ahead:
        facts.append(("Air quality now", f"{current['us_aqi']:.0f}", air_word(current["us_aqi"])))
    if "precipitation_probability" in ahead:
        facts.append(("Highest chance of rain", f"{ahead['precipitation_probability'].max():.0f}%", "in the next 24 hours"))
    if "humidity" in ahead:
        facts.append(("Humidity now", f"{current['humidity']:.0f}%", f"{ahead['humidity'].min():.0f} to {ahead['humidity'].max():.0f}% ahead"))
    with st.container(key="stage"):
        st.html(look.stage(f"{latest:%A}, {latest.day} {latest:%B %Y, %H:%M}", current["temperature"], outlook(current["temperature"], future, rain), facts))
        show(charts.stage(past["temperature"], future, error("temperature")))

    alerts = table("alerts")
    active = alerts[is_active(alerts)] if len(alerts) else alerts
    if len(active):   # the worst alert of each measure
        active = active.assign(order=active["level"].map(LEVELS.index)).sort_values("order", ascending=False).drop_duplicates("metric")
        for a in active.itertuples():
            show_alert(a)

    st.html(look.section("Every measure, hour by hour", "Choose a measure to see its chart. Under each name is the next 24 hours. "
                         "Grey is what was measured, blue is the forecast."))
    metrics = [m for m in METRICS if m in ahead]

    def row(metric):   # the name and the newest value. The style in look.py puts the value at the right.
        _, unit, digits = METRICS[metric]
        value = compass(past[metric].tail(1)).capitalize() if metric == "wind_direction" else f"{current[metric]:.{digits}f} {unit}".strip()
        return f"{'Air quality' if metric == 'us_aqi' else label(metric)} `{value}`"

    with tile("detail"):
        left, right = st.columns([0.36, 0.64], gap="large")
        with left, st.container(key="measures"):
            metric = st.radio("Measure", metrics, format_func=row, captions=[next_hours(m, ahead[m].dropna()) for m in metrics],
                              index=metrics.index("us_aqi") if "us_aqi" in metrics else 0, label_visibility="collapsed")
        with right:
            name, unit, digits = METRICS[metric]
            angle = metric == "wind_direction"
            usual, model = None if angle else error(metric), (data.get("in_use", {}).get(metric) or {}).get("model")
            st.html(look.html(f'<h3>{name}</h3><p class="small">{MEANING[metric]}</p>'))
            show(charts.past_and_forecast(past[metric], ahead[metric].dropna(), unit, metric == "precipitation", usual, 100 if unit == "%" else None, angle))
            size = f"{usual:.{2 if usual < 0.1 else 1}f} {'points' if metric == 'us_aqi' else unit}".strip().replace(" %", "%") if usual else ""
            st.html(look.html('<p class="small">' + (f"The blue area shows the usual error of the forecast, about {size}. " if usual else "")
                              + (f"Model in use: {MODELS[model]}." if model in MODELS else "") + "</p>"))

    left, right = st.columns([1.35, 1], gap="medium")
    reports = table("report")
    if len(reports):
        report = reports.iloc[0]
        writer = "Weather Report Agent" if report.source == "llm" else "backup text"
        body = "".join(f"<p>{escape(part)}</p>" for part in report.body.split("\n") if part.strip())
        with left, tile("report"):
            st.html(look.html(f'<div class="story"><h2>{escape(report.headline)}</h2>{body}<p class="small">Written by the {writer}, {look.when(report.created_at)}</p></div>'))
    with right:
        parts = []
        for name, rows in parts_of_day(ahead):
            more = [f"Air quality {rows['us_aqi'].mean():.0f}"] if "us_aqi" in ahead else []
            more += [f"rain {rows['precipitation_probability'].max():.0f}%"] if "precipitation_probability" in ahead else []
            parts.append((name, f"{rows.index[0]:%A}", rows["temperature"].min(), rows["temperature"].max(), ", ".join(more)))
        with tile("parts"):
            st.html(look.day_parts(parts, future.min(), future.max()))
        if active.empty:
            with tile("calm"):
                last = f' The last alert was for {label(alerts["metric"].iloc[0]).lower()}, {look.when(alerts["starts_at"].iloc[0])}.' if len(alerts) else ""
                st.html(look.html(f"<h3>No active alerts</h3><p>The Alert Agent checks every forecast, every hour.{last}</p>"))
    with tile("table"), st.expander("Show the forecasts as a table"):
        rows = ahead[metrics].round(1).reset_index(names="time")
        st.html(look.table(rows, {"time": ("Time", "time")} | {m: (label(m), "num") for m in metrics}))
    st.html(look.html('<p class="small">Values are Open-Meteo estimates for the city, not one weather station. Times are Karachi time.</p>'))


def page_agents():
    page_top("Agent activity", "Fixed rules check every forecast for danger, and the LLM writes the advice for three groups of people.",
             "Made by the Alert Agent, every hour.")
    alerts, decisions = table("alerts"), table("decisions")
    current = is_active(alerts) if len(alerts) else pd.Series(dtype=bool)
    if current.any():
        for a in alerts[current].sort_values("created_at", ascending=False).itertuples():
            show_alert(a)
    else:
        with tile("calm"):
            st.html(look.html("<p>No active alerts right now.</p>"))
    if (~current).any():
        with tile("past"), st.expander(f"Past alerts ({(~current).sum()})"):
            old = alerts[~current].assign(metric=alerts["metric"].map(label))
            st.html(look.table(old, {"starts_at": ("From", "time"), "ends_at": ("To", "time"), "metric": ("Metric", ""),
                                     "level": ("Level", ""), "general_public": ("Message", "long")}))

    with tile("decisions"):
        st.header("What the agents decided")
        if decisions.empty:
            st.html(look.html('<p class="fine">The agents have not run yet.</p>'))
            return
        st.html(look.made("The four agents work one after the other: Forecast, Alert, Weather Report, Drift. Each choice they make is saved here.",
                          "Saved in the agent decision log in Hopsworks."))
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
    page_top("Drift and failures", "Drift means the world has changed and the models may get worse. When a bar passes the limit, the agent warns "
             "the team on GitHub and starts a new training.", "Made by the Drift Agent, once a day.")
    drift = table("drift")
    if len(drift):
        drift = drift.assign(name=drift["metric"].map(label))
    for column, kind, title, text in zip(
            st.columns(2), ("data", "model"), ("Data drift", "Model drift"),
            ("Is the weather of the last 7 days unusual for the season? The training data is the comparison.",
             "Are recent forecasts worse than usual? The validation error is the comparison.")):
        part = drift[drift["drift_type"] == kind] if len(drift) else drift
        with column, tile(f"{kind}_drift"):
            st.header(title)
            st.html(look.html(f"<p>{text}</p>"))
            if len(part):
                show(charts.drift_bars(part))
                st.html(look.html(f'<p class="small">Checked {look.when(part["time"].max())}. A bar past the line means drift.</p>'))
            else:
                st.html(look.html('<p class="fine">This check starts after about 2 days of finished forecasts.</p>'))
    with tile("events"):
        st.header("Drift events")
        events = table("drift_events")
        if len(events):
            events["metric"] = events["metric"].map(label)
            st.html(look.table(events, {"time": ("Time", "time"), "metric": ("Metric", ""), "drift_type": ("Type", ""),
                                        "score": ("Score", "num"), "threshold": ("Limit", "num"), "action": ("What the agent did", "")}))
        else:
            st.html(look.html('<p class="fine">No drift has been detected.</p>'))

    calls, failures = load()["calls"], table("failures")
    with tile("calls"):
        st.header("LLM calls")
        st.html(look.made("The Alert Agent and the Weather Report Agent ask a language model (Groq) to write. If it fails, a fixed text is used.",
                          "Every call is saved."))
        if not calls["count"]:
            st.html(look.html('<p class="fine">No LLM calls yet.</p>'))
        else:
            st.html(look.figures([("calls", calls["count"]), ("successful", f"{calls['success']:.0%}"),
                                  ("typical time", f"{calls['seconds']:.1f} s"), ("failed calls", len(failures))]))
            with st.expander("Newest calls with prompt and response"):
                newest = pd.DataFrame(calls["newest"])
                newest["time"] = pd.to_datetime(newest["time"])
                st.html(look.table(newest, {"time": ("Time", "time"), "agent": ("Agent", ""), "status": ("Status", ""),
                                            "prompt": ("Prompt", "long"), "response": ("Response", "long")}))
    with tile("failures"):
        st.header("Failed calls")
        if failures.empty:
            st.html(look.html('<p class="fine">No failures so far.</p>'))
        else:
            st.html(look.table(failures, {"time": ("Time", "time"), "agent": ("Agent", ""), "kind": ("Kind", ""), "error": ("Error", "long")}))


def page_models():
    scores = table("scores")
    if scores.empty:
        page_top("Models", "No training run has been saved yet.", "")
        return
    page_top("Models", "Every day five models compete on the newest 30 days, which they did not learn from. A new model replaces the "
             f"current one only when it is better. This run: {look.when(scores['time'].max())}.",
             "Made by the training pipeline, every day and after drift.")
    scores = scores.assign(model=scores["model"].map(lambda m: MODELS.get(m, m)))
    with tile("pick"):
        metric = st.pills("Metric", [m for m in METRICS if m in set(scores["metric"])], format_func=label,
                          default="temperature", label_visibility="collapsed") or "temperature"
    mine = scores[scores["metric"] == metric].sort_values("rmse")
    left, right = st.columns(2)
    with left, tile("scores"):
        st.header(f"{mine['model'].iloc[0]} had the smallest error")
        show(charts.bars(mine["model"], mine["rmse"], METRICS[metric][1], height=60 + 40 * len(mine), horizontal=True, best=0))
        st.html(look.table(mine, {"model": ("Model", ""), "rmse": ("RMSE", "num"), "mae": ("MAE", "num"), "r2": ("R²", "num")}))
        st.html(look.html("<p class='small'>The bars show RMSE, the typical error: shorter is better. Yesterday's value means: the same value as "
                          "24 hours before." + (" R² has no meaning for an angle." if metric == "wind_direction" else "") + "</p>"))
    shap = table("shap")
    shap = shap[shap["metric"] == metric] if len(shap) else shap
    if len(shap):
        with right, tile("shap"):
            shap = shap.sort_values("importance", ascending=False)
            st.header("What drives the forecast")
            names = [look.readable(f, FEATURES).replace("_", " ") for f in shap["feature"]]
            show(charts.bars([n[:1].upper() + n[1:] for n in names], shap["importance"], height=400, horizontal=True))
            st.html(look.html(f"<p class='small'>SHAP values of the {MODELS.get(shap['model'].iloc[0], '')} model. A longer bar moves the forecast "
                              "more. If SARIMAX or yesterday's value wins, we explain the best model that uses features.</p>"))

    history = load()["history"].get(metric)
    if history and metric != "wind_direction":
        with tile("history"):
            st.header("Forecast against reality")
            st.html(look.made("Each forecast here used only data from 24 hours before that hour. It fills up to 7 days as the system runs.",
                              "Made from the Forecast Ledger."))
            st.html(look.html('<div class="key"><span><i></i>What happened</span><span><i class="ahead"></i>Forecast</span></div>'))
            show(charts.lines({"What happened": curve(history["actual"]), "Forecast": curve(history["forecast"])}, METRICS[metric][1]))


def page_data():
    data = load()
    page_top("Explore the data", f"What a year of Karachi weather looks like: {data['hours']:,} hours since {pd.Timestamp(data['first']):%d %b %Y}. "
             "We looked at this before we chose the models.", "Made by the feature pipeline.")
    with tile("pick"):
        metric = st.pills("Metric", list(data["eda"]), format_func=label, default="temperature",
                          label_visibility="collapsed") or "temperature"
    name, unit, _ = METRICS[metric]
    eda = data["eda"][metric]
    with tile("daily"):
        st.header(f"{name}, average of each day")
        show(charts.lines({name: curve(eda["daily"])}, unit))
    a, b, c = st.columns(3)
    with a, tile("hour"):
        st.header("By hour of the day")
        show(charts.bars(eda["hour"]["x"], eda["hour"]["y"], unit))
    with b, tile("month"):
        st.header("By month")
        names = [pd.Timestamp(2024, int(m), 1).strftime("%b") for m in eda["month"]["x"]]
        show(charts.bars(names, eda["month"]["y"], unit))
    with c, tile("values"):
        st.header("Hours at each value")
        show(charts.bars(eda["values"]["x"], eda["values"]["y"]))
    with tile("correlation"):
        st.header("Which values move together")
        names = ["PM2.5" if m == "pm2_5" else label(m) for m in data["correlation"]["names"]]
        show(charts.correlation(pd.DataFrame(data["correlation"]["z"], index=names, columns=names)))
        st.html(look.html('<p class="small">Correlation: 1 means they rise together, -1 means one rises when the other falls, '
                          "0 means no straight-line link.</p>"))


def page_how():
    data = load()
    page_top("How it works", "AgentWeather runs by itself. Each part below hands its result to the next one.",
             "All of it runs on GitHub Actions and Hopsworks.")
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
             "Every hour. Code: agents/alert_agent.py. See it on: Agent activity"),
            ("Weather Report Agent", newest("report", "created_at"), 27, "Writes the news report. A check blocks any number that is not in the forecast.",
             "Every day and after a new alert. Code: agents/report_agent.py. See it on: Forecast"),
            ("Drift Agent", newest("drift", "time"), 27, "Checks if the weather or the errors have changed, warns the team and asks for training.",
             "Every day. Code: agents/drift_agent.py. See it on: Drift and failures"),
            ("Model training", newest("scores", "time"), 27, "Trains Ridge, Random forest, SARIMAX and LSTM, compares them with yesterday's value and keeps the best.",
             "Every day and after drift. Code: training_pipeline. See it on: Models")]
    with tile("steps"):
        st.html(look.html("".join(look.step(name, *state(time, hours), does, where) for name, time, hours, does, where in rows)))
    use = pd.DataFrame([{"metric": label(m), "model": MODELS.get(u["model"], "Backup: yesterday's value"), "version": u["version"], "error": u["error"]}
                        for m, u in data.get("in_use", {}).items()])
    with tile("use"):
        st.header("Which model makes which forecast")
        if len(use):
            st.html(look.table(use, {"metric": ("Measure", ""), "model": ("Model in use", ""), "version": ("Version", "num"),
                                     "error": ("Usual error", "num")}))
        else:
            st.html(look.html('<p class="fine">This list appears after the next hourly run.</p>'))


st.html(f"<style>{look.CSS}</style>")
latest = pd.Timestamp(load()["latest"])
late = " late" if now() - latest > pd.Timedelta(hours=3) else ""
st.sidebar.html(look.html(f'<p class="state{late}">Data from {look.when(latest)}</p><p>Weather data from Open-Meteo and OpenWeather. Times are Karachi time.</p>'))
st.navigation([
    st.Page(page_forecast, title="Forecast", default=True),
    st.Page(page_agents, title="Agent activity", url_path="agents"),
    st.Page(page_monitoring, title="Drift and failures", url_path="monitoring"),
    st.Page(page_models, title="Models", url_path="models"),
    st.Page(page_data, title="Explore the data", url_path="data"),
    st.Page(page_how, title="How it works", url_path="how"),
], position="sidebar").run()
