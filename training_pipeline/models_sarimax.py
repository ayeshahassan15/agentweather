import time
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

from data import load_data, time_split
from evaluate import score, naive_baseline

FIT_HOURS = 2000   # last ~83 days of training data
METRICS = [
    "us_aqi", "temperature", "precipitation", "precipitation_probability",
    "humidity", "uv_index", "wind_speed",
]

BOUNDS = {   # real-world limits only: (lowest, highest), None = no limit
    "us_aqi": (0, None), "temperature": (None, None),
    "precipitation": (0, None), "precipitation_probability": (0, 100),
    "humidity": (0, 100), "uv_index": (0, None), "wind_speed": (0, None),
}
def sarimax_forecast(series, train_end, val_times, metric):
    """Fit on the past, then forecast 24 hours ahead from every validation hour."""
    fit_series = series.loc[:train_end].iloc[-FIT_HOURS:]
    model = SARIMAX(fit_series, order=(1, 0, 1), seasonal_order=(1, 0, 0, 24), trend="c")

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = model.fit(disp=False, maxiter=200)
    warned = len(caught) > 0

    res = res.extend(series.loc[train_end + pd.Timedelta(hours=1): val_times[0]])
    preds = []
    for i, t in enumerate(val_times):
        if i > 0:
            res = res.extend(series.loc[[t]])
        preds.append(res.forecast(24).iloc[-1])   # step 24 = the value 24 hours later

    low, high = BOUNDS[metric]
    if low is not None or high is not None:
        preds = np.clip(preds, low, high)
    return preds, warned


if __name__ == "__main__":
    df = load_data()
    train, val = time_split(df)
    time_index = df["time"].astype("datetime64[ns]")
    train_end = train["time"].max()
    val_times = list(val["time"].astype("datetime64[ns]"))

    rows = []
    for metric in METRICS:
        t0 = time.time()
        try:
            series = df.set_index(time_index)[metric].asfreq("h")
            preds, warned = sarimax_forecast(series, pd.Timestamp(train_end), val_times, metric)
            target = "target_" + metric
            naive = score(val[target], naive_baseline(val, target))
            sar = score(val[target], preds)
            rows.append({
                "metric": metric,
                "RMSE_naive": naive["RMSE"], "RMSE_sarimax": sar["RMSE"],
                "R2_naive": naive["R2"], "R2_sarimax": sar["R2"],
                "fit_warning": warned,
            })
            print(f"{metric} done in {time.time() - t0:.0f}s")
        except Exception as e:
            print(f"{metric} FAILED: {e}")

    print(pd.DataFrame(rows).round(3).to_string(index=False))