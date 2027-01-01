# Measured air quality from the AQICN stations in Karachi: a check on the Open-Meteo estimates.
# It has no free hourly history, so models cannot learn from it. We keep it in its own table.
# It can never stop the pipeline: no token, no answer or an old value only means no row.
import pandas as pd
import requests

import config

STATIONS = {"A471613": "Saddar Town (DHA Phase 5)", "A401143": "University of Karachi (Gulshan-e-Iqbal)", "A544948": "Keamari Town"}
MAX_AGE = pd.Timedelta(hours=3)   # an older value is not "now"


def _number(value):
    """AQICN writes "-" when a station has no value."""
    return float(value) if isinstance(value, (int, float)) else float("nan")


def read_station(station):
    reply = requests.get(f"https://api.waqi.info/feed/{station}/", params={"token": config.AQICN_TOKEN}, timeout=15)
    reply.raise_for_status()
    answer = reply.json()
    if answer.get("status") != "ok":
        raise ValueError("AQICN refused the question")
    data = answer["data"]
    measured = pd.Timestamp(data["time"]["iso"]).tz_convert(config.TIMEZONE).tz_localize(None)
    parts = data.get("iaqi", {})   # these are AQI numbers too, not micrograms
    return {"station_id": station, "station": STATIONS[station], "time": measured.floor("h"), "aqi": _number(data.get("aqi")),
            "pm2_5_aqi": _number(parts.get("pm25", {}).get("v")), "pm10_aqi": _number(parts.get("pm10", {}).get("v"))}


def fetch_aqicn(now):
    """One row for every station with a fresh value."""
    if not config.AQICN_TOKEN:
        print("AQICN: no token, skipped")
        return pd.DataFrame()
    rows = []
    for station, name in STATIONS.items():
        try:
            row = read_station(station)
        except Exception as e:   # only the type of the error: its text can contain the token
            print(f"AQICN {name}: failed ({type(e).__name__})")
            continue
        if pd.isna(row["aqi"]) or now - row["time"] > MAX_AGE:
            print(f"AQICN {name}: no fresh value (last: {row['time']})")
            continue
        rows.append(row)
        print(f"AQICN {name}: AQI {row['aqi']:.0f} at {row['time']}")
    return pd.DataFrame(rows)
