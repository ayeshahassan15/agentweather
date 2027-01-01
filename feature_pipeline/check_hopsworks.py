# Show what is really stored in Hopsworks: every table of the Feature Store and every model. It only reads.
import sys
from pathlib import Path

import pandas as pd

for folder in ("training_pipeline", "dashboard"):
    sys.path.append(str(Path(__file__).resolve().parents[1] / folder))

from export_web import wind_eda
from registry import get_registry, registry_name
from store import TABLES, read_table
from targets import TARGET_SOURCES


def run():
    print("FEATURE STORE")
    for name, (version, key, time_column, _) in TABLES.items():
        df = read_table(name)
        if df.empty:
            print(f"{name}: no rows yet")
            continue
        print(f"{name} (version {version}): {len(df)} rows, {df[time_column].min()} to {df[time_column].max()}, "
              f"{df.duplicated(key).sum()} double keys")
        if name == "weather_features":
            hours = pd.date_range(df["time"].min(), df["time"].max(), freq="h")
            print(f"  missing hours: {len(hours.difference(df['time']))}")
            print("  wind direction:", wind_eda(df))

    print("\nMODEL REGISTRY")
    registry = get_registry()
    for metric in TARGET_SOURCES:
        models = sorted(registry.get_models(registry_name(metric)) or [], key=lambda m: m.version)
        print(f"{registry_name(metric)}: " + (", ".join(f"version {m.version} (RMSE {float(m.training_metrics['rmse']):.3f})" for m in models) or "none"))


if __name__ == "__main__":
    run()
