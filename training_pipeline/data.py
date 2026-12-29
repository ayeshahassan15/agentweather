import sys
from pathlib import Path

# let Python also find the files in feature_pipeline (store.py lives there)
sys.path.append(str(Path(__file__).resolve().parents[1] / "feature_pipeline"))

from store import read_table

VALIDATION_HOURS = 720   # newest 30 days are used for validation
GAP_HOURS = 24           # gap so training targets do not fall inside validation


def load_features():
    """All feature rows, oldest first, ready for the models (also used by the agents)."""
    df = read_table("weather_features", required=True).sort_values("time")

    # the ow_ columns are empty or incomplete in the history, so we drop them
    df = df.drop(columns=[c for c in df.columns if c.startswith("ow_")])

    # the first 3 rows have no 1h/3h change values, so we drop them
    return df.dropna().reset_index(drop=True)


def load_data():
    """Features and targets joined by time."""
    targets = read_table("weather_targets", required=True)
    # inner join keeps only hours that have a target (the newest 24h are dropped)
    df = load_features().merge(targets, on="time", how="inner").sort_values("time")
    return df.dropna().reset_index(drop=True)


def feature_columns(df):
    return [c for c in df.columns if c != "time" and not c.startswith("target_")]


def target_columns(df):
    return [c for c in df.columns if c.startswith("target_")]


def time_split(df):
    train = df.iloc[: -(VALIDATION_HOURS + GAP_HOURS)]
    val = df.iloc[-VALIDATION_HOURS:]
    return train, val


if __name__ == "__main__":
    df = load_data()
    train, val = time_split(df)
    print("all rows:", df.shape)
    print("features:", len(feature_columns(df)), "| targets:", len(target_columns(df)))
    print("train:", train.shape, train["time"].min(), "->", train["time"].max())
    print("val:  ", val.shape, val["time"].min(), "->", val["time"].max())
