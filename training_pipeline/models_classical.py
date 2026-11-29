import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from data import load_data, time_split, feature_columns, target_columns
from evaluate import score, naive_baseline

if __name__ == "__main__":
    df = load_data()
    train, val = time_split(df)
    X_cols = feature_columns(df)

    rows = []
    for target in target_columns(df):
        metric = target.replace("target_", "", 1)
        if metric == "wind_direction":
            continue  # angles need special care, done in a later step

        ridge = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        ridge.fit(train[X_cols], train[target])

        forest = RandomForestRegressor(
            n_estimators=200, min_samples_leaf=5, random_state=42, n_jobs=-1
        )
        forest.fit(train[X_cols], train[target])

        naive = score(val[target], naive_baseline(val, target))
        s_ridge = score(val[target], ridge.predict(val[X_cols]))
        s_forest = score(val[target], forest.predict(val[X_cols]))
        rows.append({
            "metric": metric,
            "RMSE_naive": naive["RMSE"], "RMSE_ridge": s_ridge["RMSE"], "RMSE_rf": s_forest["RMSE"],
            "R2_naive": naive["R2"], "R2_ridge": s_ridge["R2"], "R2_rf": s_forest["R2"],
        })

    print(pd.DataFrame(rows).round(3).to_string(index=False))