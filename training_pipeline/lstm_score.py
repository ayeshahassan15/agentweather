import numpy as np
import pandas as pd
import torch

from evaluate import score, naive_baseline
from lstm_data import build_sequences
from lstm_model import WeatherLSTM

BOUNDS = {   # real-world limits only: (lowest, highest), None = no limit
    "us_aqi": (0, None), "temperature": (None, None),
    "precipitation": (0, None), "precipitation_probability": (0, 100),
    "humidity": (0, 100), "uv_index": (0, None), "wind_speed": (0, None),
}

if __name__ == "__main__":
    d = build_sequences()
    val = d["val"]
    X_va = torch.from_numpy(d["X_val"])

    model = WeatherLSTM(X_va.shape[2], len(d["y_cols"]))
    model.load_state_dict(torch.load("training_pipeline/lstm_weights.pt"))
    model.eval()
    with torch.no_grad():
        scaled = model(X_va).numpy()

    # back to real units (degrees C, AQI points, ...)
    pred = pd.DataFrame(d["y_scaler"].inverse_transform(scaled), columns=d["y_cols"])

    rows = []
    for metric, (low, high) in BOUNDS.items():
        target = "target_" + metric
        p = pred[target].to_numpy()
        if low is not None or high is not None:
            p = np.clip(p, low, high)
        naive = score(val[target], naive_baseline(val, target))
        lstm = score(val[target], p)
        rows.append({"metric": metric, "RMSE_naive": naive["RMSE"], "RMSE_lstm": lstm["RMSE"],
                     "R2_naive": naive["R2"], "R2_lstm": lstm["R2"]})

    angle = np.degrees(np.arctan2(pred["target_wind_dir_sin"], pred["target_wind_dir_cos"])) % 360
    target = "target_wind_direction"
    naive = score(val[target], naive_baseline(val, target), is_direction=True)
    lstm = score(val[target], angle, is_direction=True)
    rows.append({"metric": "wind_direction", "RMSE_naive": naive["RMSE"], "RMSE_lstm": lstm["RMSE"],
                 "R2_naive": naive["R2"], "R2_lstm": lstm["R2"]})

    print(pd.DataFrame(rows).round(3).to_string(index=False))