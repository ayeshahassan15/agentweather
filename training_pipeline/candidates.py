import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from data import load_data, time_split, feature_columns
from evaluate import score, naive_baseline
from models_wind import add_circle_features
from models_sarimax import sarimax_forecast

METRICS = [
    "us_aqi", "temperature", "precipitation", "precipitation_probability",
    "humidity", "uv_index", "wind_speed",
]


def new_models():
    """Fresh, untrained copies of the classical models."""
    return {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "random_forest": RandomForestRegressor(
            n_estimators=200, min_samples_leaf=5, random_state=42, n_jobs=-1
        ),
    }


def classical_candidates(df, train, val):
    """Train Ridge and Random Forest for every metric.
    Returns {metric: {model_name: {"pred", "model", "features"}}}."""
    cols = feature_columns(df)
    out = {}

    for metric in METRICS:
        target = "target_" + metric
        out[metric] = {}
        for name, model in new_models().items():
            model.fit(train[cols], train[target])
            out[metric][name] = {"pred": model.predict(val[cols]), "model": model, "features": cols}

    # wind direction: predict sine and cosine, then turn them back into an angle
    train_w, val_w = add_circle_features(train), add_circle_features(val)
    cols_w = cols + ["wind_dir_sin", "wind_dir_cos"]
    y = np.radians(train_w["target_wind_direction"])
    out["wind_direction"] = {}
    for name in new_models():
        m_sin, m_cos = new_models()[name], new_models()[name]
        m_sin.fit(train_w[cols_w], np.sin(y))
        m_cos.fit(train_w[cols_w], np.cos(y))
        angle = np.degrees(np.arctan2(m_sin.predict(val_w[cols_w]),
                                      m_cos.predict(val_w[cols_w]))) % 360
        out["wind_direction"][name] = {"pred": angle, "model": (m_sin, m_cos), "features": cols_w}
    return out

def sarimax_candidates(df, train, val, results):
    """Add SARIMAX to the results for every metric except wind direction."""
    time_index = df["time"].astype("datetime64[ns]")
    train_end = pd.Timestamp(train["time"].max())
    val_times = list(val["time"].astype("datetime64[ns]"))

    for metric in METRICS:
        series = df.set_index(time_index)[metric].asfreq("h")
        preds, warned = sarimax_forecast(series, train_end, val_times, metric)
        results[metric]["sarimax"] = {
            "pred": preds,
            # the "recipe": same settings as in models_sarimax.py
            "model": {"type": "sarimax", "order": (1, 0, 1), "seasonal_order": (1, 0, 0, 24),
                      "fit_hours": 2000, "fit_warning": warned},
            "features": [metric],
        }
    return results


if __name__ == "__main__":
    
    df = load_data()
    train, val = time_split(df)
    results = classical_candidates(df, train, val)
    results = sarimax_candidates(df, train, val, results)
    
    rows = []
    for metric, models in results.items():
        target = "target_" + metric
        is_dir = metric == "wind_direction"
        row = {"metric": metric,
               "naive": score(val[target], naive_baseline(val, target), is_dir)["RMSE"]}
        for name, r in models.items():
            row[name] = score(val[target], r["pred"], is_dir)["RMSE"]
        rows.append(row)
    print(pd.DataFrame(rows).round(3).to_string(index=False))

