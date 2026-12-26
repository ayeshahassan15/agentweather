import numpy as np
from sklearn.preprocessing import StandardScaler

from data import load_data, time_split, feature_columns, target_columns

SEQ_LEN = 24   # the network reads the last 24 hours

def build_sequences(df=None):
    df = load_data() if df is None else df.copy()
    train, val = time_split(df)

    # wind direction as sine/cosine, for inputs and for the target
    # wind direction as sine/cosine, for inputs and for the target
    rad = np.radians(df["wind_direction"])
    df["wind_dir_sin"], df["wind_dir_cos"] = np.sin(rad), np.cos(rad)
    t_rad = np.radians(df["target_wind_direction"])
    df["target_wind_dir_sin"], df["target_wind_dir_cos"] = np.sin(t_rad), np.cos(t_rad)

    x_cols = feature_columns(df)
    y_cols = [c for c in target_columns(df) if c != "target_wind_direction"]

    # scalers learn their numbers from the training rows only (no leakage)
    x_scaler = StandardScaler().fit(df.loc[train.index, x_cols])
    y_scaler = StandardScaler().fit(df.loc[train.index, y_cols])
    X = x_scaler.transform(df[x_cols])
    Y = y_scaler.transform(df[y_cols])

    def windows(idx):
        idx = [i for i in idx if i >= SEQ_LEN - 1]
        xw = np.stack([X[i - SEQ_LEN + 1: i + 1] for i in idx])
        return xw.astype("float32"), Y[idx].astype("float32")

    X_train, Y_train = windows(train.index)
    X_val, Y_val = windows(val.index)
    return {
        "X_train": X_train, "Y_train": Y_train, "X_val": X_val, "Y_val": Y_val,
        "x_cols": x_cols, "y_cols": y_cols,
        "x_scaler": x_scaler, "y_scaler": y_scaler, "df": df, "train": train, "val": val,
    }


if __name__ == "__main__":
    d = build_sequences()
    print("X_train:", d["X_train"].shape, "| Y_train:", d["Y_train"].shape)
    print("X_val:  ", d["X_val"].shape, "| Y_val:  ", d["Y_val"].shape)
    print("outputs:", d["y_cols"])