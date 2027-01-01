# The hourly job: fetch new data, build features, and store only the NEW hours.
#
# Why only new hours?
# 1) The 24h average needs 24 hours of data. The first hours of a short download do not
#    have that, so their averages would be wrong. We never upload those rows.
# 2) Hours that are already stored stay untouched, so a good row (for example from the
#    backfill) can never be overwritten with a partial one.
# If some runs were missed, the next run fetches further back and fills the gap by itself.
import math

import pandas as pd

import config
from aqicn import fetch_aqicn
from features import add_features
from fuse import fuse_sources, get_raw_table
from impute import impute
from store import read_table, save_table, wait_for_jobs
from targets import TARGET_SOURCES, make_targets

WARM_UP_HOURS = 24   # rows needed before the 24h average is complete
MAX_PAST_DAYS = 92   # the furthest back Open-Meteo lets us ask


def days_to_fetch(last_stored, now):
    """How many past days we need: the gap, plus 2 days to warm up and repair small holes."""
    gap_days = math.ceil((now - last_stored) / pd.Timedelta(days=1))
    return min(max(gap_days, 0) + 2, MAX_PAST_DAYS)


def new_rows(table, stored_times):
    """Drop the warm-up rows, rows with holes, and hours we already have."""
    ready = table.iloc[WARM_UP_HOURS:]
    needed = [c for c in ready.columns if not c.startswith("ow_")]
    ready = ready.dropna(subset=needed)
    return ready[~ready["time"].isin(stored_times)]


def run():
    now = pd.Timestamp.now(tz=config.TIMEZONE).tz_localize(None).floor("h")

    # 1) What do we already have?
    stored = read_table("weather_features", required=True)
    past_days = days_to_fetch(stored["time"].max(), now)
    print("Last stored hour:", stored["time"].max(), "| fetching past days:", past_days)

    # 2) Fetch, combine, fill short gaps, add features
    raw = get_raw_table(past_days)
    table = add_features(impute(fuse_sources(raw)))
    new = new_rows(table, stored["time"])
    print("New hours:", len(new))

    # 3) Targets: an hour gets its target once the value 24 hours later is known
    columns = ["time"] + TARGET_SOURCES
    everything = pd.concat([stored[columns], new[columns]]).sort_values("time")
    targets = make_targets(everything).dropna()
    stored_targets = read_table("weather_targets", required=True)
    new_targets = targets[~targets["time"].isin(stored_targets["time"])]

    # 4) Save. We wait for the features, because the agents read them next.
    save_table("raw_observations", raw[raw["time"].isin(new["time"])])
    save_table("weather_targets", new_targets)
    save_table("weather_features", new)
    try:   # an extra source: it must never stop the main one
        save_table("aqicn_observations", fetch_aqicn(now))
    except Exception as e:
        print(f"AQICN: not saved ({type(e).__name__})")
    if "weather_features" in wait_for_jobs():   # this also starts failed jobs again
        raise RuntimeError("the new features are not written, so the agents cannot use them")


if __name__ == "__main__":
    run()
