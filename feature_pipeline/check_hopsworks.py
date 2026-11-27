from hopsworks_connect import connect

project, fs = connect()

for name, version in [("raw_observations", 1),
                      ("weather_features", 2),
                      ("weather_targets", 1)]:
    df = fs.get_feature_group(name, version=version).read()
    print(name, "| rows:", len(df),
          "| first:", df["time"].min(),
          "| last:", df["time"].max(),
          "| duplicate hours:", df["time"].duplicated().sum())