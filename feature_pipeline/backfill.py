# Backfill: get PAST data so the models have a full year to learn from.
# These functions do the same job as the ones in fetch_data.py,
# but they ask for a date range (start to end) instead of "now".

import requests
import pandas as pd
import config
from fetch_data import _to_local_hour


def fetch_history_weather(start_date, end_date):
    """Hourly weather for a past date range, from Open-Meteo (historical forecast)."""
    response = requests.get(
        "https://historical-forecast-api.open-meteo.com/v1/forecast",
        params={
            "latitude": config.LAT,
            "longitude": config.LON,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": (
                "temperature_2m,relative_humidity_2m,precipitation,"
                "precipitation_probability,wind_speed_10m,"
                "wind_direction_10m,uv_index"
            ),
            "wind_speed_unit": "ms",
            "timezone": config.TIMEZONE,
        },
        timeout=60,
    )
    response.raise_for_status()

    table = pd.DataFrame(response.json()["hourly"])
    table["time"] = pd.to_datetime(table["time"])
    return table


def fetch_history_air_quality(start_date, end_date):
    """Hourly air quality for a past date range, from Open-Meteo."""
    response = requests.get(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={
            "latitude": config.LAT,
            "longitude": config.LON,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": (
                "us_aqi,pm2_5,pm10,nitrogen_dioxide,"
                "ozone,sulphur_dioxide,carbon_monoxide"
            ),
            "timezone": config.TIMEZONE,
        },
        timeout=60,
    )
    response.raise_for_status()

    table = pd.DataFrame(response.json()["hourly"])
    table["time"] = pd.to_datetime(table["time"])
    return table

def fetch_history_pollution(start_date, end_date):
    """Hourly OpenWeather pollution for a past date range (free plan)."""
    # OpenWeather wants start and end as Unix seconds (a number of seconds since 1970).
    start = int(pd.Timestamp(start_date, tz=config.TIMEZONE).timestamp())
    end = int(pd.Timestamp(end_date, tz=config.TIMEZONE).timestamp()) + 86399  # to the end of that day

    response = requests.get(
        "http://api.openweathermap.org/data/2.5/air_pollution/history",
        params={
            "lat": config.LAT,
            "lon": config.LON,
            "start": start,
            "end": end,
            "appid": config.OPENWEATHER_API_KEY,
        },
        timeout=60,
    )
    response.raise_for_status()

    rows = []
    for item in response.json()["list"]:
        gases = item["components"]
        rows.append({
            "time": _to_local_hour(item["dt"]),
            "ow_aqi_level": item["main"]["aqi"],
            "ow_pm2_5": gases["pm2_5"],
            "ow_pm10": gases["pm10"],
            "ow_no2": gases["no2"],
            "ow_o3": gases["o3"],
            "ow_so2": gases["so2"],
            "ow_co": gases["co"],
        })

    table = pd.DataFrame(rows)
    table = table.drop_duplicates(subset="time")  # keep one row per hour
    return table

def build_raw_history(start_date, end_date):
    """Join the three history tables into one raw table, same layout as the live one."""
    weather = fetch_history_weather(start_date, end_date)
    air = fetch_history_air_quality(start_date, end_date)
    pollution = fetch_history_pollution(start_date, end_date)

    table = weather.merge(air, on="time", how="outer")

    # OpenWeather has no free weather history, so these stay empty.
    # We still create them so the columns match the live table.
    for col in ["ow_temperature", "ow_humidity", "ow_wind_speed",
                "ow_wind_direction", "ow_rain_mm"]:
        table[col] = float("nan")

    table = table.merge(pollution, on="time", how="left")
    return table

# Quick test: only runs when we run this file directly
if __name__ == "__main__":
    from fuse import fuse_sources
    from impute import impute
    from features import add_features
    from targets import make_targets

    raw = build_raw_history("2025-11-27", "2026-11-26")
    table = add_features(impute(fuse_sources(raw)))
    targets = make_targets(table)

    print("Targets table:", targets.shape)
    print("\nEmpty target values (expect 24 per column):")
    print(targets.isna().sum().to_string())

    # Proof: the target at 2026-06-01 12:00 must equal the real temperature
    # at 2026-06-02 12:00
    a = targets.loc[targets["time"] == "2026-06-01 12:00", "target_temperature"].iloc[0]
    b = table.loc[table["time"] == "2026-06-02 12:00", "temperature"].iloc[0]
    print("\ntarget =", a, "| real temperature next day =", b, "| equal:", a == b)
    print("Last hour that has a target:", targets.dropna()["time"].max())