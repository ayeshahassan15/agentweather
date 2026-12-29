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
from lstm_data import build_sequences
from lstm_model import train_lstm
from predict import clip_to_bounds, lstm_predict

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
            pred = clip_to_bounds(model.predict(val[cols]), metric)
            out[metric][name] = {"pred": pred, "model": model, "features": cols}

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


def lstm_candidates(df, val, results):
    """Train one LSTM for all metrics and add its forecasts to the results."""
    d = build_sequences(df)
    state, val_loss, epoch = train_lstm(d, verbose=False)
    print(f"lstm: best epoch {epoch}, val loss {val_loss:.4f}")

    # everything needed to use this LSTM again later
    saved = {"type": "lstm", "state": state, "x_scaler": d["x_scaler"],
             "y_scaler": d["y_scaler"], "y_cols": d["y_cols"]}
    for metric in results:
        results[metric]["lstm"] = {
            "pred": lstm_predict(saved, d["x_cols"], metric, df, val["time"]),
            "model": saved,
            "features": d["x_cols"],
        }
    return results


def naive_candidates(val, results):
    """The naive baseline competes too. If no model beats it, we should use it."""
    for metric in results:
        results[metric]["naive"] = {
            "pred": naive_baseline(val, "target_" + metric),
            "model": {"type": "naive"},
            "features": [metric],
        }
    return results


def all_candidates(df, train, val):
    results = classical_candidates(df, train, val)
    results = lstm_candidates(df, val, results)
    results = sarimax_candidates(df, train, val, results)
    return naive_candidates(val, results)


def score_table(results, val):
    """RMSE, MAE and R2 of every model for every metric."""
    rows = []
    for metric, models in results.items():
        for name, r in models.items():
            s = score(val["target_" + metric], r["pred"], metric == "wind_direction")
            rows.append({"metric": metric, "model": name,
                         "rmse": s["RMSE"], "mae": s["MAE"], "r2": s["R2"]})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    # compare only, without registering anything (train.py does both)
    df = load_data()
    train, val = time_split(df)
    table = score_table(all_candidates(df, train, val), val)
    print(table.pivot(index="metric", columns="model", values="rmse").round(3).to_string())
