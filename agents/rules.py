# Fixed hazard rules. No AI here: the same forecast always gives the same alert.
# AQI follows the US EPA groups, UV follows the WHO groups, wind follows the Beaufort scale,
# rain follows the usual moderate / heavy limits (mm per hour).
# Temperature and humidity limits are our own choice for Karachi.

LEVELS = ["advisory", "warning", "severe"]

# metric: limits for advisory, warning, severe
HIGH = {
    "us_aqi": (101, 151, 201),
    "temperature": (37, 40, 43),
    "precipitation": (2.5, 7.6, 20),
    "precipitation_probability": (60, 80, 95),
    "humidity": (90, 95, 99),
    "uv_index": (6, 8, 11),
    "wind_speed": (10.8, 17.2, 24.5),
}
LOW = {
    "temperature": (8, 5, 2),
    "humidity": (15, 10, 6),
}

# (metric, side): what it is, and advice for each audience
ADVICE = {
    ("us_aqi", "high"): (
        "Unhealthy air",
        "Limit long outdoor activity and keep windows closed when the air looks hazy.",
        "Children, older people and anyone with asthma or heart disease should stay indoors and keep medicine close.",
        "Wear an N95 mask and take breaks indoors."),
    ("temperature", "high"): (
        "Extreme heat",
        "Drink water often and avoid the afternoon sun.",
        "Older people, children and pregnant women should stay in a cool room and not go out in the afternoon.",
        "Move heavy work to the early morning, rest in the shade and drink water every 20 minutes."),
    ("temperature", "low"): (
        "Cold weather",
        "Wear warm layers, mainly at night and in the early morning.",
        "Keep babies and older people warm, and never burn coal or gas in a closed room.",
        "Wear warm, dry clothes and take breaks in a warm place."),
    ("precipitation", "high"): (
        "Heavy rain",
        "Avoid low roads and underpasses, and stay away from electric poles.",
        "Stay indoors and keep medicine and a charged phone ready.",
        "Stop work near open drains, electric wires and on high places."),
    ("precipitation_probability", "high"): (
        "Rain is likely",
        "Carry an umbrella and allow extra time for travel.",
        "Plan trips outside the wet hours, because floors and roads get slippery.",
        "Cover tools and materials, and check electric equipment before use."),
    ("humidity", "high"): (
        "Very humid air",
        "It will feel sticky, and fog is possible. Drive carefully.",
        "People with asthma may find breathing harder, so keep inhalers close.",
        "Sweat dries slowly, so rest more often and drink more water."),
    ("humidity", "low"): (
        "Very dry air",
        "Drink more water and use a moisturiser.",
        "Dry air can irritate asthma and eyes, so keep medicine close.",
        "Drink water often and protect your eyes and nose from dust."),
    ("uv_index", "high"): (
        "Strong sun",
        "Use sunscreen, sunglasses and a hat around midday.",
        "Children and people with sensitive skin should stay in the shade around midday.",
        "Wear long sleeves and a wide hat, and take breaks in the shade."),
    ("wind_speed", "high"): (
        "Strong wind",
        "Secure loose items and stay away from trees and billboards.",
        "Stay indoors, because wind carries dust that makes breathing harder.",
        "Stop crane, roof and scaffolding work. Fishermen should check sea warnings first."),
}


def _level(value, limits, high):
    """Index of the highest limit that is crossed: 0, 1, 2, or -1 for none."""
    crossed = [value >= x if high else value <= x for x in limits]
    return sum(crossed) - 1


def find_hazards(forecasts):
    """forecasts: table with metric, target_time, forecast (the next 24 hours).
    Returns one hazard per metric and side, at its worst level."""
    hazards = []
    for side, table in (("high", HIGH), ("low", LOW)):
        for metric, limits in table.items():
            rows = forecasts[forecasts["metric"] == metric].sort_values("target_time")
            if rows.empty:
                continue
            levels = rows["forecast"].map(lambda v: _level(v, limits, side == "high"))
            if levels.max() < 0:
                continue
            in_danger = rows[levels >= 0]
            worst = in_danger["forecast"].max() if side == "high" else in_danger["forecast"].min()
            hazards.append({
                "metric": metric, "side": side,
                "level": LEVELS[levels.max()],
                "starts_at": in_danger["target_time"].min(),
                "ends_at": in_danger["target_time"].max(),
                "peak_value": float(worst),
                "threshold": float(limits[levels.max()]),
            })
    return hazards
