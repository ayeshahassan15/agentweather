# A pretend Hopsworks that keeps its tables in a local folder, so the tests need no
# internet and no keys. Like the real one, it refuses a table whose column types changed.
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

ROOT = Path(os.environ["FAKE_HOPSWORKS_DIR"])
TYPES = {"float64": "double", "int64": "bigint", "int32": "int", "object": "string",
         "datetime64[ns]": "timestamp", "datetime64[us]": "timestamp"}


class Group:
    def __init__(self, name, primary_key):
        self.name, self.key = name, primary_key
        self.path = ROOT / f"{name}.pkl"

    @property
    def features(self):
        if not self.path.exists():
            return []
        return [SimpleNamespace(name=c, type=TYPES[str(t)]) for c, t in self.read().dtypes.items()]

    def read(self):
        return pd.read_pickle(self.path)

    def insert(self, df, wait=False):
        assert len(df) and not df[self.key].duplicated().any(), f"{self.name}: bad primary key"
        new = {c: TYPES[str(t)] for c, t in df.dtypes.items()}
        if self.path.exists():
            old = {f.name: f.type for f in self.features}
            assert new == old, f"{self.name}: types changed: {set(new.items()) ^ set(old.items())}"
            df = pd.concat([self.read(), df]).drop_duplicates(self.key, keep="last")
        (self.path.with_suffix(".key")).write_text(json.dumps(self.key))
        df.reset_index(drop=True).to_pickle(self.path)
        return None, None


class Store:
    def get_feature_group(self, name, version):
        path = ROOT / f"{name}.pkl"
        return Group(name, json.loads(path.with_suffix(".key").read_text())) if path.exists() else None

    def get_or_create_feature_group(self, name, primary_key, **_):
        return Group(name, primary_key)


class Model:
    def __init__(self, folder):
        self.folder, self.version = folder, int(folder.name)

    @property
    def training_metrics(self):
        return json.loads((self.folder / "metrics.json").read_text())

    def download(self):
        return str(self.folder)


class Registry:
    def __init__(self):
        self.python = SimpleNamespace(create_model=self._create)

    def get_models(self, name):
        folder = ROOT / "models" / name
        return [Model(f) for f in folder.iterdir()] if folder.exists() else []

    def _create(self, name, metrics, description):
        folder = ROOT / "models" / name / str(len(self.get_models(name)) + 1)
        model = SimpleNamespace(version=int(folder.name))

        def save(source, keep_original_files):
            shutil.copytree(source, folder)
            (folder / "metrics.json").write_text(json.dumps(metrics))
        model.save = save
        return model


def login(**_):
    return SimpleNamespace(name="fake", get_feature_store=Store, get_model_registry=Registry)
