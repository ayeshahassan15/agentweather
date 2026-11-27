# Targets: the answer the model must predict = the value 24 hours later.
import pandas as pd

HORIZON_HOURS = 24

# The six metrics we forecast (precipitation and wind each have two parts)
TARGET_SOURCES = [
    "us_aqi", "temperature", "precipitation", "precipitation_probability",
    "humidity", "uv_index", "wind_speed", "wind_direction",
]


def make_targets(table):
    """For every hour, add the value 24 hours later as target_<name>.
    The newest 24 hours have no target yet (it is in the future)."""
    future = table[["time"] + TARGET_SOURCES].copy()
    future["time"] = future["time"] - pd.Timedelta(hours=HORIZON_HOURS)
    future = future.rename(columns={c: "target_" + c for c in TARGET_SOURCES})

    # Match by time (not by row position), so missing hours cannot shift things
    return table[["time"]].merge(future, on="time", how="left")