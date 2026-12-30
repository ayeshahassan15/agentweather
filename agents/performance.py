# How well do the agents work? Compares alerts and forecasts with what really happened. It only reads.
import common
import numpy as np
import pandas as pd

from rules import HIGH, LOW
from store import read_table

LIMITS = {(m, "high"): x[0] for m, x in HIGH.items()} | {(m, "low"): x[0] for m, x in LOW.items()}


def in_danger(values, metric, side):
    limit = LIMITS[metric, side]
    return values >= limit if side == "high" else values <= limit


def alert_quality(alerts, history, since):
    """Returns (alerts that came true, false alarms, hazards without an alert).
    An alert came true when at least one hour of its period really passed the lowest limit."""
    real = history[history["time"] >= since].set_index("time")
    right, wrong, warned = [], [], set()
    for a in alerts.itertuples():
        warned |= {(a.metric, a.side, day.date()) for day in pd.date_range(a.starts_at.normalize(), a.ends_at, freq="D")}
        if a.ends_at > real.index.max():
            continue   # not finished yet
        (right if in_danger(real.loc[a.starts_at:a.ends_at, a.metric], a.metric, a.side).any() else wrong).append(a)
    missed = []
    for metric, side in LIMITS:
        if metric not in real:
            continue
        for day in sorted(set(real.index[in_danger(real[metric], metric, side)].date)):
            if (metric, side, day) not in warned:
                missed.append(f"{metric} {side} on {day}")
    return right, wrong, missed


def forecast_quality(ledger, history):
    """RMSE of the live forecasts, next to the naive forecast (the value 24 hours before) for the same hours."""
    real, rows = history.set_index("time"), []
    for metric in common.METRICS:
        done = ledger[(ledger["metric"] == metric) & ledger["target_time"].isin(real.index) & ledger["base_time"].isin(real.index)]
        if done.empty:
            continue
        truth = real.loc[done["target_time"], metric].to_numpy()
        errors = {"live": done["forecast"].to_numpy() - truth, "naive": real.loc[done["base_time"], metric].to_numpy() - truth}
        if metric == "wind_direction":
            errors = {k: (e + 180) % 360 - 180 for k, e in errors.items()}
        rows.append({"metric": metric, "hours": len(done), **{f"rmse_{k}": float(np.sqrt(np.mean(e ** 2))) for k, e in errors.items()},
                     "rmse_validation": float(done["validation_rmse"].mean())})
    return pd.DataFrame(rows)


def run():
    history = read_table("weather_features", required=True).sort_values("time")
    ledger, alerts, reports = read_table("forecast_ledger"), read_table("alerts"), read_table("weather_reports")
    calls, drift = read_table("agent_call_log"), read_table("drift_log")
    if ledger.empty:
        return print("The agents have not run yet.")

    print("\nFORECASTS AGAINST REALITY")
    print(forecast_quality(ledger, history).round(3).to_string(index=False))
    print("\nALERTS")
    right, wrong, missed = alert_quality(alerts, history, ledger["target_time"].min())
    print(f"written: {len(alerts)}, came true: {len(right)}, false alarms: {len(wrong)}, hazards without an alert: {len(missed)} {missed}")
    print("\nTEXTS")
    for name, table in (("alerts", alerts), ("reports", reports)):
        print(name, table["source"].value_counts().to_dict() if len(table) else "none")
    print("\nLLM CALLS")
    if len(calls):
        print(calls.groupby(["agent", "status"]).size().to_dict(), f"typical time {calls['latency_ms'].median() / 1000:.1f} s")
    print("\nDRIFT")
    if len(drift):
        print(drift.groupby(["drift_type", "drift_detected"]).size().to_dict())
        print(drift[drift["drift_detected"] == 1][["time", "metric", "drift_type", "score", "threshold", "action"]].round(3).to_string(index=False))


if __name__ == "__main__":
    run()
