# Everything about the Hopsworks Model Registry: load the current model, save a better one.
import os
import sys
from pathlib import Path

import joblib

sys.path.append(str(Path(__file__).resolve().parents[1] / "feature_pipeline"))

from store import get_project


def get_registry():
    return get_project().get_model_registry()


def registry_name(metric):
    return "aw_" + metric


def load_current(mr, metric):
    """Return (bundle, version) of the model in use, or (None, None) if there is none.
    We only register a model when it is better, so the newest version is the one in use."""
    versions = mr.get_models(registry_name(metric))
    if not versions:
        return None, None
    newest = max(versions, key=lambda m: m.version)
    bundle = joblib.load(Path(newest.download()) / "model.joblib")
    bundle.setdefault("name", "ridge")   # version 1 of aw_temperature has no name inside
    bundle.setdefault("rmse", float(newest.training_metrics["rmse"]))
    return bundle, newest.version


def register_model(mr, metric, bundle):
    """Upload a model with its validation RMSE. Returns the new version number."""
    folder = f"models_local/{metric}"
    os.makedirs(folder, exist_ok=True)
    joblib.dump(bundle, f"{folder}/model.joblib", compress=3)
    model = mr.python.create_model(
        name=registry_name(metric),
        metrics={"rmse": float(bundle["rmse"])},
        description=f"{bundle['name']}, 24h-ahead {metric}",
    )
    model.save(folder, keep_original_files=True)
    return model.version
