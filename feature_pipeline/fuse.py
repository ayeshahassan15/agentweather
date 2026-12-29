import pandas as pd
import config
from fetch_data import (
    fetch_openmeteo_weather,
    fetch_openmeteo_air_quality,
    fetch_openweather_weather,
    fetch_openweather_pollution,
)


OW_WEATHER_COLUMNS = ["ow_temperature", "ow_humidity", "ow_wind_speed",
                      "ow_wind_direction", "ow_rain_mm"]
OW_POLLUTION_COLUMNS = ["ow_aqi_level", "ow_pm2_5", "ow_pm10", "ow_no2",
                        "ow_o3", "ow_so2", "ow_co"]


def _optional(fetch, columns):
    """OpenWeather is only our second source. If it is down, we continue without it
    and leave its columns empty, so one failing API cannot stop the pipeline."""
    try:
        return fetch()
    except Exception as e:
        # print only the error type: the full message can contain the API key
        print(f"OpenWeather call failed ({type(e).__name__}), its columns stay empty")
        empty = pd.DataFrame(columns=["time"] + columns, dtype=float)
        empty["time"] = pd.to_datetime(empty["time"])
        return empty


def get_raw_table(past_days=1):
    """Fetch all four sources and join them as they are (no averaging, no filling)."""
    now = pd.Timestamp.now(tz=config.TIMEZONE).tz_localize(None).floor("h")

    om_weather = fetch_openmeteo_weather(past_days)
    om_air = fetch_openmeteo_air_quality(past_days)
    ow_weather = _optional(fetch_openweather_weather, OW_WEATHER_COLUMNS)

    if past_days > 3:
        # We are catching up after a break: OpenWeather pollution has a free history
        from backfill import fetch_history_pollution
        start = (now - pd.Timedelta(days=past_days)).strftime("%Y-%m-%d")
        end = now.strftime("%Y-%m-%d")
        ow_pollution = _optional(lambda: fetch_history_pollution(start, end), OW_POLLUTION_COLUMNS)
    else:
        ow_pollution = _optional(fetch_openweather_pollution, OW_POLLUTION_COLUMNS)

    # Join the tables side by side, matching rows that have the same time
    table = om_weather.merge(om_air, on="time", how="outer")
    table = table.merge(ow_weather, on="time", how="left")
    table = table.merge(ow_pollution, on="time", how="left")

    # Open-Meteo also lists hours that have not happened yet (predictions).
    # Keep only hours up to now.
    return table[table["time"] <= now].copy()


def fuse_sources(raw=None):
    """Combine the raw table into one record per hour."""
    table = get_raw_table() if raw is None else raw.copy()

    # Rule: Open-Meteo is the main source for these columns.
    # History (backfill) only has Open-Meteo, so using it everywhere keeps
    # training rows and live rows identical in how they are built.
    # The OpenWeather values stay in the table as separate ow_ columns.
    table["temperature"] = table["temperature_2m"]
    table["humidity"] = table["relative_humidity_2m"].astype(float)
    table["wind_speed"] = table["wind_speed_10m"]
    table["wind_direction"] = table["wind_direction_10m"].astype(float)
    
    return table


# This part only runs when we run this file directly, as a quick test
if __name__ == "__main__":
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)

    fused = fuse_sources()
    print("Size (rows, columns):", fused.shape)
    show = ["time", "temperature_2m", "ow_temperature", "temperature",
            "humidity", "wind_speed", "wind_direction"]
    print(fused[show].tail(4))