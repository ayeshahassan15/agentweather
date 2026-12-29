# SHAP: how much did each feature push the forecast up or down, on average?
import numpy as np
import pandas as pd
import shap

from lstm_data import SEQ_LEN
from models_wind import add_circle_features

SAMPLE = 200   # hours we explain (more is slower and changes little)


def _sklearn_importance(model, X_train, X_val):
    if hasattr(model, "named_steps"):   # Ridge sits behind a scaler
        scaler, ridge = model.named_steps["standardscaler"], model.named_steps["ridge"]
        explainer = shap.LinearExplainer(ridge, scaler.transform(X_train))
        values = explainer.shap_values(scaler.transform(X_val))
    else:                               # Random Forest
        values = shap.TreeExplainer(model).shap_values(X_val)
    return np.abs(values).mean(axis=0)


def _lstm_importance(saved, x_cols, metric, df, train, val):
    import torch
    from lstm_model import WeatherLSTM

    X = saved["x_scaler"].transform(add_circle_features(df)[x_cols]).astype("float32")

    def windows(index):
        return torch.from_numpy(np.stack([X[i - SEQ_LEN + 1: i + 1] for i in index if i >= SEQ_LEN - 1]))

    model = WeatherLSTM(len(x_cols), len(saved["y_cols"]))
    model.load_state_dict(saved["state"])
    model.eval()
    rng = np.random.default_rng(42)
    background = windows(rng.choice(train.index, 100, replace=False))
    explained = windows(rng.choice(val.index, 100, replace=False))
    values = shap.GradientExplainer(model, background).shap_values(explained, nsamples=100, rseed=42)
    values = np.asarray(values)   # (hours explained, 24 past hours, features, outputs)

    # scaled importance -> real units, then add up over the 24 past hours
    outputs = (["target_wind_dir_sin", "target_wind_dir_cos"] if metric == "wind_direction"
               else ["target_" + metric])
    total = np.zeros(len(x_cols))
    for output in outputs:
        k = saved["y_cols"].index(output)
        total += np.abs(values[..., k].sum(axis=1)).mean(axis=0) * saved["y_scaler"].scale_[k]
    return total


def explain(name, entry, metric, df, train, val):
    """Mean |SHAP| per feature, biggest first."""
    features = entry["features"]
    if name == "lstm":
        importance = _lstm_importance(entry["model"], features, metric, df, train, val)
    else:
        X_train = add_circle_features(train)[features].sample(SAMPLE, random_state=42)
        X_val = add_circle_features(val)[features].sample(SAMPLE, random_state=42)
        models = entry["model"] if metric == "wind_direction" else [entry["model"]]
        importance = sum(_sklearn_importance(m, X_train, X_val) for m in models)
    table = pd.DataFrame({"feature": features, "importance": importance})
    return table.sort_values("importance", ascending=False).reset_index(drop=True)
