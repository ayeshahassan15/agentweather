# Run the backfill: build a year of data and upload ONE feature group to Hopsworks.
# Usage:
#   python feature_pipeline\run_backfill.py targets
#   python feature_pipeline\run_backfill.py raw
#   python feature_pipeline\run_backfill.py features
import sys

from backfill import build_raw_history
from fuse import fuse_sources
from impute import impute
from features import add_features
from targets import make_targets
from hopsworks_connect import connect

START, END = "2025-11-27", "2026-11-26"


def run(which):
    if which not in ("targets", "raw", "features"):
        print("Please type one of: targets, raw, features")
        return

    # Build the year of data with the same recipe as the live pipeline
    raw = build_raw_history(START, END)
    table = add_features(impute(fuse_sources(raw)))
    project, fs = connect()

    if which == "targets":
        name, version, data = "weather_targets", 1, make_targets(table).dropna()
        description = "24-hour-ahead targets for each hour in Karachi"
    elif which == "raw":
        name, version, data = "raw_observations", 1, raw
        description = "Raw hourly data from Open-Meteo and OpenWeather for Karachi"
    else:
        name, version, data = "weather_features", 2, table
        description = "Hourly fused weather and air quality features for Karachi"

    group = fs.get_or_create_feature_group(
        name=name,
        version=version,
        description=description,
        primary_key=["time"],
        event_time="time",
        time_travel_format="DELTA",
        stream=True,
    )
    group.insert(data, wait=True)
    print("Uploaded", len(data), "rows to", name)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "")