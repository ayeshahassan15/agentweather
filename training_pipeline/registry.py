import os

import hopsworks
import joblib
from dotenv import load_dotenv

load_dotenv()


def get_registry():
    project = hopsworks.login(
        host="eu-west.cloud.hopsworks.ai",
        project="agentweather_ayesha15",
        api_key_value=os.getenv("HOPSWORKS_API_KEY"),
    )
    return project.get_model_registry()


def register_model(mr, name, folder, rmse, description):
    """Upload a model folder to the registry, with its validation RMSE."""
    model = mr.python.create_model(
        name=name,
        metrics={"rmse": float(rmse)},
        description=description,
    )
    model.save(folder, keep_original_files=True)
    return model
def best_rmse(mr, name):
    """Lowest validation RMSE stored under this model name, or None if there is none."""
    try:
        best = mr.get_best_model(name, "rmse", "min")
    except Exception as e:
        print(f"{name}: no existing model found ({type(e).__name__})")
        return None
    if best is None:
        return None
    return best.training_metrics["rmse"]


def register_if_better(mr, name, folder, rmse, description):
    """Upload only if the new model beats the stored one (champion vs challenger)."""
    old = best_rmse(mr, name)
    if old is not None and rmse >= old - 1e-6:
        print(f"{name}: kept current model (rmse {old:.3f}); new rmse {rmse:.3f} is not better")
        return None
    model = register_model(mr, name, folder, rmse, description)
    print(f"{name}: registered version {model.version} (rmse {rmse:.3f}, previous {old})")
    return model

if __name__ == "__main__":
    # TEMPORARY demo: train Ridge for temperature and register it (removed in 5.7d)
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from data import load_data, time_split, feature_columns
    from evaluate import score

    df = load_data()
    train, val = time_split(df)
    cols = feature_columns(df)

    model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    model.fit(train[cols], train["target_temperature"])
    rmse = score(val["target_temperature"], model.predict(val[cols]))["RMSE"]

    os.makedirs("models_local/temperature", exist_ok=True)
    joblib.dump({"model": model, "features": cols}, "models_local/temperature/model.joblib")

    mr = get_registry()
    register_if_better(mr, "aw_temperature", "models_local/temperature", rmse,
                       "Ridge, 24h-ahead temperature")