# The daily training job:
# 1) train every model family, 2) score them on the newest 30 days,
# 3) pick the best model per metric, 4) register it only if it beats the model in use,
# 5) save the scores and the SHAP explanations.
import pandas as pd

from candidates import all_candidates, score_table
from data import load_data, time_split
from evaluate import score
from explain import explain
from predict import predict
from registry import get_registry, load_current, register_model
from store import save_table, wait_for_jobs

TOP_FEATURES = 10


def current_model_rmse(mr, metric, df, train, val):
    """Score the model in use on the SAME validation hours as the new models.
    Comparing with its old stored RMSE would be unfair: that came from other days."""
    try:
        bundle, version = load_current(mr, metric)
        if bundle is None:
            return None, None
        pred = predict(bundle, metric, df, val["time"], train_end=train["time"].max())
        rmse = score(val["target_" + metric], pred, metric == "wind_direction")["RMSE"]
        return rmse, version
    except Exception as e:
        print(f"{metric}: the current model could not be scored ({type(e).__name__}: {e})")
        return None, None


def run():
    now = pd.Timestamp.now(tz="Asia/Karachi").tz_localize(None).floor("s")
    day = now.strftime("%Y%m%d%H%M")

    df = load_data()
    train, val = time_split(df)
    print("train rows:", len(train), "| validation rows:", len(val), "until", val["time"].max())

    results = all_candidates(df, train, val)
    scores = score_table(results, val)
    print(scores.pivot(index="metric", columns="model", values="rmse").round(3).to_string())

    mr = get_registry()
    winners, explanations = {}, []
    for metric, models in results.items():
        mine = scores[scores["metric"] == metric].set_index("model")
        best = mine["rmse"].idxmin()
        rmse = float(mine.loc[best, "rmse"])
        winners[metric] = best

        # champion vs challenger
        old_rmse, version = current_model_rmse(mr, metric, df, train, val)
        if old_rmse is None or rmse < old_rmse - 1e-6:
            entry = models[best]
            bundle = {"name": best, "metric": metric, "model": entry["model"],
                      "features": entry["features"], "rmse": rmse}
            version = register_model(mr, metric, bundle)
            old = "none" if old_rmse is None else f"{old_rmse:.3f}"
            print(f"{metric}: registered {best} as version {version} (rmse {rmse:.3f}, before: {old})")
        else:
            print(f"{metric}: kept version {version} (rmse {old_rmse:.3f}, best new model {rmse:.3f})")

        # SARIMAX and naive use no features, so there we explain the best feature-based model
        explained = mine.drop(index=["naive", "sarimax"], errors="ignore")["rmse"].idxmin()
        try:
            top = explain(explained, models[explained], metric, df, train, val).head(TOP_FEATURES)
            explanations.append(top.assign(metric=metric, model=explained))
        except Exception as e:
            print(f"{metric}: SHAP failed ({type(e).__name__}: {e})")

    scores["is_winner"] = [int(winners[m] == n) for m, n in zip(scores["metric"], scores["model"])]
    scores["time"] = now
    scores["score_id"] = day + "-" + scores["metric"] + "-" + scores["model"]
    save_table("model_scores", scores)

    if explanations:
        table = pd.concat(explanations, ignore_index=True)
        table["time"] = now
        table["explanation_id"] = day + "-" + table["metric"] + "-" + table["feature"]
        save_table("model_explanations", table)
    wait_for_jobs()


if __name__ == "__main__":
    run()
