# Forecast Agent: load the newest features and the best model of each metric,
# and forecast 24 hours ahead. Runs every hour.
import common
import pandas as pd

from predict import predict
from registry import get_registry, load_current
from store import save_table

AGENT = "forecast"
HOURS = 24


def run(state):
    history, ledger = state["history"], state["ledger"]
    latest = history["time"].max()
    decisions, failures, rows = [], [], []

    age = (common.now() - latest) / pd.Timedelta(hours=1)
    if age > 3:
        decisions.append(common.decision(AGENT, "warning: the newest features are old", f"{age:.0f} hours"))

    # A forecast made from hour X is for hour X + 24. So the last 24 hours of features
    # together give every hour of the next 24. Normally only one hour is new.
    base_times = history["time"][history["time"] > latest - pd.Timedelta(hours=HOURS)]
    done = set()
    if len(ledger):
        real = ledger[ledger["model_name"] != "naive_fallback"]   # replace fallbacks when the model works again
        done = set(zip(real["metric"], real["target_time"]))

    mr = get_registry()
    for metric in common.METRICS:
        todo = [t for t in base_times if (metric, t + pd.Timedelta(hours=HOURS)) not in done]
        if not todo:
            continue
        try:
            bundle, version = load_current(mr, metric)
            if bundle is None:
                raise LookupError("no model is registered yet")
            values = predict(bundle, metric, history, todo)
            if pd.isna(values).any():
                raise ValueError("the model returned empty values")
            name, rmse = bundle["name"], float(bundle["rmse"])
        except Exception as e:
            # Fallback: the naive forecast (same value as 24 hours before)
            failures.append(common.failure(AGENT, "model", f"{metric}: {type(e).__name__}: {e}"))
            values = history.set_index("time").loc[todo, metric].to_numpy(dtype=float)
            name, version, rmse = "naive_fallback", 0, float("nan")

        for t, value in zip(todo, values):
            rows.append({
                "metric": metric, "target_time": t + pd.Timedelta(hours=HOURS), "base_time": t,
                "made_at": common.now(), "forecast": float(value), "model_name": name,
                "model_version": int(version), "validation_rmse": rmse,
            })
        decisions.append(common.decision(AGENT, f"forecast {metric} with {name} v{version}",
                                         f"{len(todo)} new hours"))

    new = pd.DataFrame(rows)
    save_table("forecast_ledger", new)

    ledger = pd.concat([t for t in (ledger, new) if len(t)], ignore_index=True)
    ledger = ledger.drop_duplicates(["metric", "target_time"], keep="last")
    upcoming = ledger[ledger["target_time"] > latest]
    return {"ledger": ledger, "forecasts": upcoming, "decisions": decisions, "failures": failures}
