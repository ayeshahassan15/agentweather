# Drift Agent: are our models still trustworthy? It checks two things.
# Data drift:  do the last 7 days look different from the training data for this season?
# Model drift: are our recent forecast errors bigger than the usual validation error?
# If a score crosses its threshold, it alerts the team and asks for an extra training run.
import os

import common
import numpy as np
import pandas as pd
import requests

from store import save_table

AGENT = "drift"
LIVE_HOURS = 24 * 7
SEASON_DAYS = 21           # compare with training days at most this far away in the calendar
MIN_DATA_THRESHOLD = 0.35  # never call a smaller difference "drift"
MODEL_THRESHOLD = 1.5      # recent error is 1.5 times the usual error
MIN_FORECASTS = 48         # we need at least this many finished forecasts per metric

# Very small usual errors (for example rain in a dry month) would make the ratio explode,
# so the usual error is never taken smaller than this.
SMALLEST_ERROR = {"us_aqi": 5, "temperature": 1, "precipitation": 0.3, "precipitation_probability": 5,
                  "humidity": 5, "uv_index": 0.5, "wind_speed": 0.5, "wind_direction": 20}


def ks_distance(a, b):
    """Kolmogorov-Smirnov distance: the biggest gap between the two cumulative curves.
    0 = same distribution, 1 = completely different."""
    a, b = np.sort(a), np.sort(b)
    points = np.concatenate([a, b])
    return float(np.max(np.abs(np.searchsorted(a, points, side="right") / len(a)
                               - np.searchsorted(b, points, side="right") / len(b))))


def _season_rows(history, times):
    """Training rows from the same season as `times`, without those times themselves."""
    middle = times.min() + (times.max() - times.min()) / 2
    gap = (history["time"].dt.dayofyear - middle.dayofyear).abs()
    same_season = np.minimum(gap, 365 - gap) <= SEASON_DAYS
    outside = (history["time"] < times.min()) | (history["time"] > times.max())
    return history[same_season & outside]


def data_drift(history):
    """KS distance per metric. The threshold is learned: it is the distance that only
    1 in 20 normal weeks of the past goes above."""
    history = history.reset_index(drop=True)
    live, past = history.iloc[-LIVE_HOURS:], history.iloc[:-LIVE_HOURS]

    normal = {m: [] for m in common.METRICS}
    for start in range(0, len(past) - LIVE_HOURS + 1, LIVE_HOURS):
        week = past.iloc[start: start + LIVE_HOURS]
        season = _season_rows(past, week["time"])
        if len(season) < LIVE_HOURS:
            continue
        for m in common.METRICS:
            normal[m].append(ks_distance(week[m].to_numpy(), season[m].to_numpy()))

    season, rows = _season_rows(past, live["time"]), []
    for m in common.METRICS:
        if len(season) < LIVE_HOURS or not normal[m]:
            continue
        rows.append({"metric": m, "drift_type": "data",
                     "score": ks_distance(live[m].to_numpy(), season[m].to_numpy()),
                     "threshold": max(float(np.quantile(normal[m], 0.95)), MIN_DATA_THRESHOLD)})
    return rows


def model_drift(ledger, history):
    """Recent forecast error divided by the validation error of the model that made the forecast."""
    if ledger.empty:
        return []
    actual = history.set_index("time")
    latest = history["time"].max()
    rows = []
    for m in common.METRICS:
        done = ledger[(ledger["metric"] == m) & ledger["target_time"].isin(actual.index)
                      & (ledger["target_time"] > latest - pd.Timedelta(hours=LIVE_HOURS))
                      & ledger["validation_rmse"].notna()]
        if len(done) < MIN_FORECASTS:
            continue
        error = done["forecast"].to_numpy() - actual.loc[done["target_time"], m].to_numpy()
        if m == "wind_direction":
            error = (error + 180) % 360 - 180
        usual = max(float(np.sqrt((done["validation_rmse"] ** 2).mean())), SMALLEST_ERROR[m])
        rows.append({"metric": m, "drift_type": "model",
                     "score": float(np.sqrt(np.mean(error ** 2))) / usual,
                     "threshold": MODEL_THRESHOLD})
    return rows


def _github(method, path, **kwargs):
    reply = requests.request(
        method, f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}", timeout=20,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"}, **kwargs)
    reply.raise_for_status()
    return reply


def request_training():
    """Start the training workflow on GitHub Actions."""
    _github("POST", "actions/workflows/train.yml/dispatches",
            json={"ref": os.getenv("GITHUB_REF_NAME", "main")})


def alert_team(events):
    """Open a GitHub issue. If one is already open, add a comment to it. GitHub emails the repo owner both times."""
    title = "Drift detected"
    body = "The Drift Agent found drift.\n\n" + "\n".join(
        f"- {e['drift_type']} drift in {e['metric']}: score {e['score']:.2f}, threshold {e['threshold']:.2f}" for e in events)
    issues = _github("GET", "issues", params={"state": "open", "per_page": 100}).json()
    number = next((i["number"] for i in issues if i["title"] == title), None)
    if number:
        _github("POST", f"issues/{number}/comments", json={"body": body})
    else:
        _github("POST", "issues", json={"title": title, "body": body})


def run(state):
    now, log = common.now(), state["drift_log"]
    checks = data_drift(state["history"]) + model_drift(state["ledger"], state["history"])

    # One row per metric, type and day. During the day we only add a row again if drift starts.
    events, rows = [], []
    for c in checks:
        c["event_id"] = f"{c['drift_type']}-{c['metric']}-{now:%Y%m%d}"
        c["drift_detected"] = int(c["score"] > c["threshold"])
        old = log[log["event_id"] == c["event_id"]] if len(log) else log
        if len(old) and (old["drift_detected"].max() == 1 or not c["drift_detected"]):
            continue
        c["time"], c["action"] = now, "none"
        rows.append(c)
        if c["drift_detected"]:
            events.append(c)

    decisions, failures = [], []
    decisions.append(common.decision(AGENT, f"{len(checks)} checks, {len(events)} new drift events",
                                     ", ".join(f"{e['drift_type']} {e['metric']}" for e in events)))
    if not any(c["drift_type"] == "model" for c in checks):
        decisions.append(common.decision(AGENT, "model drift not checked yet",
                                         f"needs {MIN_FORECASTS} finished forecasts per metric"))

    if events:
        asked_today = len(log) and ((log["action"].str.contains("training requested"))
                                    & (log["time"] > now - pd.Timedelta(hours=24))).any()
        actions = []
        if not (os.getenv("GITHUB_TOKEN") and os.getenv("GITHUB_REPOSITORY")):
            actions.append("logged only (not running on GitHub Actions)")
        else:
            steps = [("team alerted", lambda: alert_team(events))]
            if not asked_today:
                steps.append(("training requested", request_training))
            for name, step in steps:
                try:
                    step()
                    actions.append(name)
                except Exception as e:
                    failures.append(common.failure(AGENT, name, f"{type(e).__name__}: {e}"))
        for e in events:
            e["action"] = ", ".join(actions) or "logged only"
        decisions.append(common.decision(AGENT, "action", events[0]["action"]))

    save_table("drift_log", pd.DataFrame(rows))
    return {"decisions": decisions, "failures": failures}
