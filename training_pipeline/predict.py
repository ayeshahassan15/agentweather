# Use a saved model again. The training script and the Forecast Agent both use this file,
# so a model behaves the same in testing and in real life.
import numpy as np
import pandas as pd

from lstm_data import SEQ_LEN
from models_sarimax import BOUNDS, sarimax_forecast
from models_wind import add_circle_features


def clip_to_bounds(values, metric):
    """Keep forecasts inside real-world limits (no negative rain, humidity 0 to 100...)."""
    values = np.asarray(values, dtype=float)
    low, high = BOUNDS.get(metric, (None, None))
    if low is None and high is None:
        return values
    return np.clip(values, low, high)


def lstm_predict(saved, x_cols, metric, history, base_times):
    import torch   # imported here because it is slow and only the LSTM needs it
    from lstm_model import WeatherLSTM

    table = add_circle_features(history).reset_index(drop=True)
    X = saved["x_scaler"].transform(table[x_cols])
    position = pd.Series(table.index, index=table["time"])
    windows = np.stack([X[position[t] - SEQ_LEN + 1: position[t] + 1] for t in base_times])

    model = WeatherLSTM(len(x_cols), len(saved["y_cols"]))
    model.load_state_dict(saved["state"])
    model.eval()
    with torch.no_grad():
        scaled = model(torch.from_numpy(windows.astype("float32"))).numpy()

    # back to real units (degrees C, AQI points, ...)
    pred = pd.DataFrame(saved["y_scaler"].inverse_transform(scaled), columns=saved["y_cols"])
    if metric == "wind_direction":
        angle = np.arctan2(pred["target_wind_dir_sin"], pred["target_wind_dir_cos"])
        return (np.degrees(angle) % 360).to_numpy()
    return clip_to_bounds(pred["target_" + metric], metric)


def predict(bundle, metric, history, base_times, train_end=None):
    """Forecast the value 24 hours after each base time.
    history: feature rows up to (at least) the last base time.
    train_end: SARIMAX learns only from hours up to here (default: just before the first base time)."""
    model, features = bundle["model"], bundle["features"]
    base_times = pd.DatetimeIndex(base_times)
    kind = model.get("type") if isinstance(model, dict) else "sklearn"

    if kind == "lstm":
        return lstm_predict(model, features, metric, history, base_times)

    if kind == "sarimax":
        # SARIMAX is stored as a recipe: it learns from the newest hours each time
        series = history.set_index(history["time"])[metric].asfreq("h")
        if train_end is None:
            train_end = base_times[0] - pd.Timedelta(hours=1)
        preds, _ = sarimax_forecast(series, pd.Timestamp(train_end), list(base_times), metric)
        return np.asarray(preds, dtype=float)

    rows = history.set_index("time").loc[base_times]
    if kind == "naive":
        return rows[metric].to_numpy(dtype=float)

    if metric == "wind_direction":
        rows = add_circle_features(rows)[features]
        m_sin, m_cos = model
        return np.degrees(np.arctan2(m_sin.predict(rows), m_cos.predict(rows))) % 360
    return clip_to_bounds(model.predict(rows[features]), metric)
