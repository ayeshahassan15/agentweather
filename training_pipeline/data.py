import os

import hopsworks
from dotenv import load_dotenv

load_dotenv()

VALIDATION_HOURS = 720   # newest 30 days are used for validation
GAP_HOURS = 24           # gap so training targets do not fall inside validation


def load_data():
    """Load features and targets from Hopsworks and join them by time."""
    project = hopsworks.login(
        host="eu-west.cloud.hopsworks.ai",
        project="agentweather_ayesha15",
        api_key_value=os.getenv("HOPSWORKS_API_KEY"),
    )
    fs = project.get_feature_store()

    features = fs.get_feature_group("weather_features", version=2).read()
    targets = fs.get_feature_group("weather_targets", version=1).read()

    # inner join keeps only hours that have a target (the newest 24h are dropped)
    df = features.merge(targets, on="time", how="inner").sort_values("time")

    # the ow_ columns are empty or incomplete in the history, so we drop them
    df = df.drop(columns=[c for c in df.columns if c.startswith("ow_")])

    # the first 3 rows have no 1h/3h change values, so we drop them
    df = df.dropna().reset_index(drop=True)
    return df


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