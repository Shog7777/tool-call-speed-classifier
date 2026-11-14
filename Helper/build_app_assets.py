"""Builds the small files the two apps need (run once after Notebook 02):  python Helper/build_app_assets.py

  Models/app_examples.json  300 random calls from the held-out test sessions, with the true class
  Models/app_meta.json      tool, model and provider names, typical ranges of the numeric inputs, test-set size
Nothing here is used for training or evaluation.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from Helper.helper import CATEGORICAL, FEATURES, NUMERIC, PROJECT_ROOT, SEED, load_clean  # noqa: E402

MODELS = PROJECT_ROOT / "Models"


def main():
    df = load_clean()
    train_idx, test_idx = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=SEED).split(df, df["latency_class"], df["session_id"]))
    train, test = df.iloc[train_idx], df.iloc[test_idx]

    rng = np.random.default_rng(SEED)
    picked = test.iloc[rng.choice(len(test), size=300, replace=False)].reset_index(drop=True)
    examples = []
    for i, row in picked.iterrows():
        item = {"id": int(i), "true_class": row["latency_class"], "true_latency_ms": int(row["latency_ms"]), "inputs": {}}
        for col in FEATURES:
            value = row[col]
            item["inputs"][col] = None if pd.isna(value) else (str(value) if col in CATEGORICAL else float(value))
        examples.append(item)
    (MODELS / "app_examples.json").write_text(json.dumps(examples), encoding="utf8")

    tools = train["tool_name"].value_counts()
    meta = {
        "features": FEATURES, "categorical": CATEGORICAL, "numeric": NUMERIC,
        "tools": [t for t, n in tools.items() if n >= 200],
        "providers": sorted(train["provider"].unique()),
        "models": [m for m, n in train["model"].value_counts().items() if n >= 200],
        "ranges": {c: {"min": float(train[c].min()), "p01": float(train[c].quantile(0.01)), "median": float(train[c].median()),
                       "p99": float(train[c].quantile(0.99)), "max": float(train[c].max())} for c in NUMERIC},
        "test_calls": int(len(test)), "test_sessions": int(test["session_id"].nunique()),
        "facts": {"raw_calls": 432510, "clean_calls": int(len(df)), "users": int(df["user"].nunique()), "sessions": int(df["session_id"].nunique()),
                  "tools": int(df["tool_name"].nunique()), "inputs": len(FEATURES)},
    }
    (MODELS / "app_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf8")
    print("examples:", len(examples), "| tools:", len(meta["tools"]), "| models:", len(meta["models"]))


if __name__ == "__main__":
    main()
