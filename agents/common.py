# Small things all four agents share.
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in ("feature_pipeline", "training_pipeline"):
    sys.path.append(str(ROOT / folder))

import pandas as pd

import config

# name in our tables: (name for people, unit)
METRICS = {
    "us_aqi": ("Air quality (US AQI)", ""),
    "temperature": ("Temperature", "°C"),
    "precipitation": ("Rain", "mm"),
    "precipitation_probability": ("Chance of rain", "%"),
    "humidity": ("Humidity", "%"),
    "uv_index": ("UV index", ""),
    "wind_speed": ("Wind speed", "m/s"),
    "wind_direction": ("Wind direction", "°"),
}


def now():
    """The time in Karachi, without a time zone label (like all our tables)."""
    return pd.Timestamp.now(tz=config.TIMEZONE).tz_localize(None).floor("s")


def clock(t):
    """2026-12-29 15:00 -> '3 PM'"""
    return t.strftime("%I %p").lstrip("0")


def compass(degrees):
    names = ["north", "north-east", "east", "south-east",
             "south", "south-west", "west", "north-west"]
    return names[int((degrees % 360) / 45 + 0.5) % 8]


def new_id():
    return uuid.uuid4().hex


def decision(agent, what, detail=""):
    """One row for the agent decision log."""
    print(f"[{agent}] {what} {detail}".rstrip())
    return {"decision_id": new_id(), "time": now(), "agent": agent,
            "decision": what, "detail": str(detail)[:1000]}


def failure(agent, kind, error):
    """One row for the failure log."""
    print(f"[{agent}] FAILED {kind}: {error}")
    return {"failure_id": new_id(), "time": now(), "agent": agent,
            "kind": kind, "error": str(error)[:1000]}
