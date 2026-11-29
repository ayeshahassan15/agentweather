import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from data import load_data, time_split, target_columns


def score(y_true, y_pred, is_direction=False):
    """Return RMSE, MAE and R2. Wind direction uses the shortest angle."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)

    if is_direction:
        diff = (y_pred - y_true + 180) % 360 - 180   # shortest way around the circle
        return {
            "RMSE": float(np.sqrt(np.mean(diff ** 2))),
            "MAE": float(np.mean(np.abs(diff))),
            "R2": float("nan"),                      # R2 is not meaningful for angles
        }

    return {
        "RMSE": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "MAE": float(mean_absolute_error(y_true, y_pred)),
        "R2": float(r2_score(y_true, y_pred)),
    }


def naive_baseline(val, target):
    """Predict that tomorrow's value equals the value now."""
    base = target.replace("target_", "", 1)
    return val[base].to_numpy()


if __name__ == "__main__":
    df = load_data()
    train, val = time_split(df)

    rows = []
    for target in target_columns(df):
        metric = target.replace("target_", "", 1)
        result = score(val[target], naive_baseline(val, target),
                       is_direction=(metric == "wind_direction"))
        rows.append({"metric": metric, **result})

    print(pd.DataFrame(rows).round(3).to_string(index=False))