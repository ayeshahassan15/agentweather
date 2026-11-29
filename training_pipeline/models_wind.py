import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from data import load_data, time_split, feature_columns
from evaluate import score, naive_baseline


def add_circle_features(d):
    d = d.copy()
    rad = np.radians(d["wind_direction"])
    d["wind_dir_sin"] = np.sin(rad)
    d["wind_dir_cos"] = np.cos(rad)
    return d


def make_models():
    return {
        "ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "rf": lambda: RandomForestRegressor(
            n_estimators=200, min_samples_leaf=5, random_state=42, n_jobs=-1
        ),
    }


if __name__ == "__main__":
    df = load_data()
    train, val = time_split(df)
    train, val = add_circle_features(train), add_circle_features(val)
    X_cols = feature_columns(df) + ["wind_dir_sin", "wind_dir_cos"]

    target = "target_wind_direction"
    y_sin = np.sin(np.radians(train[target]))
    y_cos = np.cos(np.radians(train[target]))

    rows = []
    naive = score(val[target], naive_baseline(val, target), is_direction=True)
    rows.append({"model": "naive", "RMSE": naive["RMSE"], "MAE": naive["MAE"]})

    for name, build in make_models().items():
        m_sin, m_cos = build(), build()
        m_sin.fit(train[X_cols], y_sin)
        m_cos.fit(train[X_cols], y_cos)
        angle = np.degrees(np.arctan2(m_sin.predict(val[X_cols]),
                                      m_cos.predict(val[X_cols]))) % 360
        s = score(val[target], angle, is_direction=True)
        rows.append({"model": name, "RMSE": s["RMSE"], "MAE": s["MAE"]})

    print(pd.DataFrame(rows).round(2).to_string(index=False))