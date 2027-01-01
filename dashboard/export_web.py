# Write everything the web dashboard (folder web/, hosted on Vercel) shows into one JSON file.
# The hourly job runs this. The website only downloads the file, so it never needs our keys.
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[1] / "feature_pipeline"))

from store import read_table

METRICS = ["temperature", "us_aqi", "precipitation", "precipitation_probability",
           "humidity", "uv_index", "wind_speed", "wind_direction"]
HOUR = pd.Timedelta(hours=1)


def rows(table, columns=None):
    """A table as a list of dictionaries that JSON can store."""
    if table.empty:
        return []
    table = table[columns].copy() if columns else table.copy()
    for col in table.columns:
        if pd.api.types.is_datetime64_any_dtype(table[col]):
            table[col] = table[col].dt.strftime("%Y-%m-%dT%H:%M")
        elif pd.api.types.is_float_dtype(table[col]):
            table[col] = table[col].round(4)
    return json.loads(table.to_json(orient="records"))


def series(s, digits=2):
    x = s.index.strftime("%Y-%m-%dT%H:%M") if isinstance(s.index, pd.DatetimeIndex) else s.index
    return {"x": [v if isinstance(v, str) else float(v) for v in x],
            "y": [None if pd.isna(v) else round(float(v), digits) for v in s]}


def newest(table, column, count):
    return table.sort_values(column, ascending=False).head(count) if len(table) else table


def last_run(table):
    return table[table["time"] == table["time"].max()] if len(table) else table


COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def wind_eda(data):
    """Wind direction is a circle, so an average has no meaning. We count the hours of each of 8 directions."""
    data = data.dropna(subset=["wind_direction"])
    side = pd.Series(((data["wind_direction"] + 22.5) // 45 % 8).astype(int), index=data.index)
    month = pd.crosstab(side, data["month"], normalize="columns").reindex(range(8), fill_value=0) * 100
    return {
        "share": {"x": COMPASS, "y": (side.value_counts(normalize=True).reindex(range(8), fill_value=0) * 100).round(1).tolist()},
        "speed": {"x": COMPASS, "y": [None if pd.isna(v) else round(float(v), 2) for v in data["wind_speed"].groupby(side).mean().reindex(range(8))]},
        "month": {"x": [int(m) for m in month.columns], "y": COMPASS, "z": month.round(0).astype(int).values.tolist()},
    }


def build():
    features = read_table("weather_features", required=True).sort_values("time")
    data = features.set_index("time")
    latest = data.index.max()
    ledger = read_table("forecast_ledger")
    calls, drift = read_table("agent_call_log"), read_table("drift_log")

    forecast, history, in_use = {}, {}, {}
    if len(ledger):
        for metric in METRICS:
            mine = ledger[ledger["metric"] == metric].set_index("target_time").sort_index()
            if len(mine):   # the model behind the newest forecast, and its usual error
                last = mine.iloc[-1]
                in_use[metric] = {"model": last["model_name"], "version": int(last["model_version"]),
                                  "error": None if pd.isna(last["validation_rmse"]) else round(float(last["validation_rmse"]), 2)}
            mine = mine["forecast"]
            forecast[metric] = series(mine[mine.index > latest])
            done = mine[mine.index.isin(data.index)].iloc[-168:]
            if len(done) > 1:
                history[metric] = {"forecast": series(done), "actual": series(data[metric].loc[done.index])}

    eda = {}
    for metric in METRICS[:-1]:   # wind direction has its own charts, see wind_eda
        counts, edges = np.histogram(data[metric].dropna(), bins=20)
        eda[metric] = {
            "daily": series(data[metric].resample("D").mean()),
            "hour": series(data.groupby("hour")[metric].mean()),
            "month": series(data.groupby("month")[metric].mean()),
            "values": {"x": ((edges[:-1] + edges[1:]) / 2).round(3).tolist(), "y": counts.tolist()},
        }
    eda["wind_direction"] = wind_eda(data)
    corr = data[METRICS[:-1] + ["pm2_5"]].corr().round(2)

    if len(drift):
        drift = drift.sort_values("time")
    return {
        "latest": f"{latest:%Y-%m-%dT%H:%M}",
        "hours": len(data), "first": f"{data.index.min():%Y-%m-%d}",
        "past": {m: series(data[m].loc[latest - 24 * HOUR:]) for m in METRICS},
        "forecast": forecast, "in_use": in_use,
        "report": rows(newest(read_table("weather_reports"), "created_at", 1)),
        "alerts": rows(newest(read_table("alerts"), "created_at", 40)),
        "decisions": rows(newest(read_table("agent_decision_log"), "time", 100),
                          ["time", "agent", "decision", "detail"]),
        "calls": {
            "count": len(calls),
            "success": round(float((calls["status"] == "success").mean()), 3) if len(calls) else None,
            "seconds": round(float(calls["latency_ms"].median()) / 1000, 1) if len(calls) else None,
            "newest": rows(newest(calls, "time", 15),
                           ["time", "agent", "model", "status", "latency_ms", "prompt", "response"]),
        },
        "failures": rows(newest(read_table("agent_failure_log"), "time", 50), ["time", "agent", "kind", "error"]),
        "drift": rows(drift.drop_duplicates(["metric", "drift_type"], keep="last")) if len(drift) else [],
        "drift_events": rows(newest(drift[drift["drift_detected"] == 1], "time", 50)) if len(drift) else [],
        "scores": rows(last_run(read_table("model_scores"))),
        "shap": rows(last_run(read_table("model_explanations"))),
        "history": history,
        "eda": eda,
        "correlation": {"names": list(corr.columns), "z": corr.to_numpy().tolist()},
    }


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "web/data.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(), allow_nan=False, separators=(",", ":")), encoding="utf8")
    print(f"wrote {path} ({path.stat().st_size / 1024:.0f} KB)")
