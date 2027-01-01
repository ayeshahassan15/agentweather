# One place for reading from and writing to the Hopsworks Feature Store.
# Every other file uses read_table() and save_table(), so the connection details
# and the table list live here only.
import time

import pandas as pd

from hopsworks_connect import connect

# name: (version, primary key, time column, description)
TABLES = {
    "raw_observations": (1, ["time"], "time", "Raw hourly data from Open-Meteo and OpenWeather for Karachi"),
    "weather_features": (2, ["time"], "time", "Hourly fused weather and air quality features for Karachi"),
    "weather_targets": (1, ["time"], "time", "24-hour-ahead targets for each hour in Karachi"),
    "aqicn_observations": (1, ["station_id", "time"], "time", "Measured AQI from the AQICN stations in Karachi"),
    "forecast_ledger": (1, ["metric", "target_time"], "made_at", "Every forecast the Forecast Agent made"),
    "alerts": (1, ["alert_id"], "created_at", "Hazard alerts for the public, sensitive groups and outdoor workers"),
    "weather_reports": (1, ["report_id"], "created_at", "News-style weather reports"),
    "drift_log": (1, ["event_id"], "time", "Data drift and model drift checks"),
    "agent_call_log": (1, ["call_id"], "time", "Every LLM call: prompt, response, latency, status"),
    "agent_failure_log": (1, ["failure_id"], "time", "Failed LLM calls and agent errors"),
    "agent_decision_log": (1, ["decision_id"], "time", "Every decision made by the agents"),
    "model_scores": (1, ["score_id"], "time", "Validation RMSE, MAE and R2 of every trained model"),
    "model_explanations": (1, ["explanation_id"], "time", "SHAP importance of each feature per metric"),
}

_connection = None
_jobs = {}   # writing jobs we started: {table name: job}


def get_project():
    """Log in once and reuse the same connection."""
    global _connection
    if _connection is None:
        _connection = connect()
    return _connection[0]


def _feature_store():
    get_project()
    return _connection[1]


def read_table(name, required=False):
    """Read a whole table. If it does not exist yet, return an empty table,
    unless required=True (then we stop with an error)."""
    version = TABLES[name][0]
    try:
        group = _feature_store().get_feature_group(name, version=version)
        if group is None:
            raise LookupError("this table does not exist yet")
        df = group.read()
    except Exception as e:
        if required:
            raise
        print(f"{name}: nothing to read ({type(e).__name__})")
        return pd.DataFrame()

    # All our times are Karachi local time without a time zone label
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            if df[col].dt.tz is not None:
                df[col] = df[col].dt.tz_localize(None)
            df[col] = df[col].astype("datetime64[ns]")
    return df


def _match_types(df, group):
    """Hopsworks refuses a table if a column type differs from the stored one.
    Example: one missing AQI value turns whole numbers into decimals."""
    df = df.copy()
    for feature in group.features or []:
        name, kind = feature.name, feature.type
        if name not in df.columns:
            continue
        if kind in ("bigint", "int"):
            missing = df[name].isna()
            if missing.any():
                print(f"{group.name}: skipped {missing.sum()} rows without {name}")
                df = df[~missing]
            df[name] = df[name].round().astype("int64" if kind == "bigint" else "int32")
        elif kind == "double":
            df[name] = df[name].astype("float64")
    return df


def save_table(name, df, tries=3):
    """Add rows to a table. Rows with the same primary key are replaced."""
    if df is None or len(df) == 0:
        print(f"{name}: nothing new to save")
        return
    version, key, time_column, description = TABLES[name]
    group = _feature_store().get_or_create_feature_group(
        name=name,
        version=version,
        description=description,
        primary_key=key,
        event_time=time_column,
        time_travel_format="DELTA",
        stream=True,             # a job inside Hopsworks does the writing
        statistics_config=False,  # no extra statistics jobs (saves free-plan time)
    )
    df = _match_types(df, group)
    if len(df) == 0:
        return
    for attempt in range(1, tries + 1):
        try:
            job, _ = group.insert(df, wait=False)
            break
        except Exception as e:   # the connection to the Hopsworks queue sometimes breaks for a moment
            if attempt == tries:
                raise
            print(f"{name}: could not save ({type(e).__name__}), trying again")
            time.sleep(20 * attempt)
    if job is not None:
        _jobs[name] = job
    print(f"{name}: saved {len(df)} rows")


def _error_tail(execution, lines=15):
    """The last lines of a failed job's log, so we can see the reason on GitHub."""
    try:
        _, path = execution.download_logs()
        with open(path, encoding="utf8", errors="replace") as f:
            return "".join(f.readlines()[-lines:])
    except Exception as e:
        return f"(no log: {type(e).__name__})"


def wait_for_jobs(minutes=15, retries=2):
    """Wait until Hopsworks has finished writing everything we saved.
    The jobs run at the same time, so this takes as long as the slowest one.
    A job can fail when the free plan is busy. Our rows are still safe in the Hopsworks
    queue then, so we start the same job again. Returns the tables that did not finish."""
    deadline = time.time() + minutes * 60
    tries, lost = {}, []
    while _jobs and time.time() < deadline:
        for name, job in list(_jobs.items()):
            execution = job.get_executions()[0]   # the newest one
            state = execution.final_status
            if state == "UNDEFINED":              # still running
                continue
            print(f"{name}: writing job {state}")
            if state in ("SUCCEEDED", "FINISHED"):
                del _jobs[name]
                continue
            print(_error_tail(execution))
            tries[name] = tries.get(name, 0) + 1
            if tries[name] > retries:
                lost.append(name)
                del _jobs[name]
            else:
                job.run(args=execution.args, await_termination=False)
        if _jobs:
            time.sleep(15)
    lost += list(_jobs)
    if lost:
        print("WARNING, not written yet:", ", ".join(lost))
    return lost
