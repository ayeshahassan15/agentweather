# Shared test setup: a pretend Hopsworks, a pretend internet with made-up weather.
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp())
os.environ["FAKE_HOPSWORKS_DIR"] = str(WORK)
os.environ.update(HOPSWORKS_API_KEY="x", OPENWEATHER_API_KEY="x", GROQ_API_KEY="x")
for name in ("GITHUB_TOKEN", "GITHUB_REPOSITORY"):
    os.environ.pop(name, None)
sys.path[:0] = [str(ROOT / "tests" / "fakes")] + [
    str(ROOT / f) for f in ("feature_pipeline", "training_pipeline", "agents")]

import requests

NOW = pd.Timestamp.now(tz="Asia/Karachi").tz_localize(None).floor("h")


def made_up_weather(times):
    """The same hour always gets the same value, like a real weather archive."""
    t = pd.DatetimeIndex(times)
    n = t.as_unit("ns").asi8 // (3600 * 10**9)
    day, year = 2 * np.pi * t.hour / 24, 2 * np.pi * t.dayofyear / 365

    def noise(k):   # smooth pseudo-random signal
        return sum(np.sin(n / p + k * p) for p in (7.3, 19.1, 53.7, 131.0)) / 2

    sun = np.clip(np.sin(day - np.pi / 2), 0, None)
    chance = np.clip(20 * noise(4), 0, 100).round()
    return pd.DataFrame({
        "temperature_2m": 26 - 6 * np.cos(year) + 4 * np.sin(day - 2) + noise(1),
        "relative_humidity_2m": np.clip(60 - 15 * np.sin(day - 2) + 5 * noise(2), 5, 100).round(),
        "precipitation": np.where(chance > 25, (chance - 25) / 5, 0.0),
        "precipitation_probability": chance,
        "wind_speed_10m": np.clip(3 + np.sin(day) + noise(3), 0, None),
        "wind_direction_10m": ((240 + 40 * noise(5)) % 360).round(),
        "uv_index": 7 * sun,
        "us_aqi": (90 + 20 * np.cos(year) + 10 * noise(6)).round(),
        "pm2_5": 30 + 5 * noise(6), "pm10": 60 + 9 * noise(6), "nitrogen_dioxide": 20 + 3 * noise(7),
        "ozone": 50 + 9 * noise(8), "sulphur_dioxide": 9 + noise(9), "carbon_monoxide": 300 + 30 * noise(7),
    }, index=t)


class Web:
    """Settings the tests can change: which services are down, what the LLM says."""
    openweather_down = False
    holes = {}          # {column: [times]} values missing from the API
    llm = None          # function(prompt) -> text, or raises
    github_calls = []
    aqicn = {}          # {station: (aqi, hours ago)}
    busy = 0            # how many times Open-Meteo answers "too many requests" first


def _reply(data, status=200):
    def check():
        if status >= 400:
            raise requests.HTTPError(str(status))
    return SimpleNamespace(json=lambda: data, status_code=status, text=str(data), raise_for_status=check)


def fake_get(url, params=None, **_):
    if "waqi.info" in url:
        aqi, age = Web.aqicn[url.split("/")[-2]]
        return _reply({"status": "ok", "data": {"aqi": aqi, "iaqi": {"pm25": {"v": aqi}},
                                                "time": {"iso": f"{NOW - pd.Timedelta(hours=age):%Y-%m-%dT%H:%M:%S}+05:00"}}})
    if "open-meteo" in url:
        if Web.busy:
            Web.busy -= 1
            return _reply({}, 429)
        if "start_date" in params:
            start, end = pd.Timestamp(params["start_date"]), pd.Timestamp(params["end_date"])
        else:
            start = NOW.normalize() - pd.Timedelta(days=params["past_days"])
            end = NOW.normalize() + pd.Timedelta(days=params["forecast_days"] - 1)
        times = pd.date_range(start, end + pd.Timedelta(hours=23), freq="h")
        table = made_up_weather(times)[params["hourly"].split(",")]
        for column, missing in Web.holes.items():
            if column in table:
                table.loc[table.index.isin(missing), column] = np.nan
        whole = ["relative_humidity_2m", "precipitation_probability", "wind_direction_10m", "us_aqi"]
        data = {c: [None if pd.isna(v) else int(v) if c in whole else float(v) for v in table[c]] for c in table}
        return _reply({"hourly": {"time": [f"{t:%Y-%m-%dT%H:%M}" for t in times], **data}})

    if Web.openweather_down:
        return _reply({}, 401)
    gases = dict(pm2_5=30.5, pm10=60.5, no2=20.5, o3=50.5, so2=9.5, co=300.5)
    now = int(NOW.tz_localize("Asia/Karachi").timestamp())
    if "history" in url:
        hours = range(params["start"], min(params["end"], now) + 1, 3600)
        return _reply({"list": [{"dt": h, "main": {"aqi": 3}, "components": gases} for h in hours]})
    if "air_pollution" in url:
        return _reply({"list": [{"dt": now, "main": {"aqi": 3}, "components": gases}]})
    return _reply({"dt": now, "main": {"temp": 25.5, "humidity": 50}, "wind": {"speed": 3.5, "deg": 200}})


def fake_post(url, json=None, **_):
    assert "groq" in url
    return _reply({"choices": [{"message": {"content": Web.llm(json["messages"][0]["content"])}}]})


def fake_request(method, url, **kwargs):
    Web.github_calls.append((method, url.split("/repos/")[1], kwargs.get("json")))
    return _reply([])


@pytest.fixture(scope="session")
def web():
    requests.get, requests.post, requests.request = fake_get, fake_post, fake_request
    os.chdir(WORK)   # models_local/ goes to the temporary folder
    return Web


@pytest.fixture(scope="session")
def backfilled(web):
    """130 days of history that stop 6 days ago, uploaded with the real backfill script."""
    import run_backfill
    run_backfill.START = f"{NOW - pd.Timedelta(days=136):%Y-%m-%d}"
    run_backfill.END = f"{NOW - pd.Timedelta(days=6):%Y-%m-%d}"
    for table in ("targets", "raw", "features"):
        run_backfill.run(table)
    return web
