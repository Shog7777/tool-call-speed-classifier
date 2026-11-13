"""Loads what the web app needs: saved pipelines, example calls, names and result tables."""
import json

import joblib
import pandas as pd

from Helper.helper import MODEL_FILES, PROJECT_ROOT

MODELS_DIR = PROJECT_ROOT / "Models"


def _table(name):
    return json.loads(pd.read_csv(MODELS_DIR / name).to_json(orient="records"))


def load_state():
    importance = pd.read_csv(MODELS_DIR / "permutation_importance.csv").rename(columns={"Unnamed: 0": "feature"})
    return {
        "models": {name: joblib.load(MODELS_DIR / file) for name, file in MODEL_FILES.items()},
        "examples": json.loads((MODELS_DIR / "app_examples.json").read_text(encoding="utf8")),
        "meta": json.loads((MODELS_DIR / "app_meta.json").read_text(encoding="utf8")),
        "results": {
            "test": _table("test_results.csv"),
            "unseen_users": _table("unseen_users_results.csv"),
            "time_split": _table("time_split_results.csv"),
            "ablation": _table("ablation_results.csv"),
            "per_tool": _table("per_tool_results.csv"),
            "importance": json.loads(importance.to_json(orient="records")),
        },
    }
