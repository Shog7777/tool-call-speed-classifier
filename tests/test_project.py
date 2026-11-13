"""Automated checks for the tool-call speed classifier (data, helper functions, saved models and results)."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupShuffleSplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from Helper.helper import (  # noqa: E402
    CATEGORICAL,
    CLASS_NAMES,
    CLEAN_PATH,
    FEATURES,
    MODEL_FILES,
    NUMERIC,
    RECENT_SPEED,
    SEED,
    add_recent_speed,
    latency_class,
    load_clean,
)

LEAKY = {"tool_call_id", "session_id", "user", "latency_ms", "latency_class", "tool_wall_latency_ms",
         "tool_internal_latency_ms", "result_chars", "is_error", "result_at"}


@pytest.fixture(scope="module")
def clean():
    return load_clean()


@pytest.fixture(scope="module")
def models():
    return {name: joblib.load(ROOT / "Models" / file) for name, file in MODEL_FILES.items()}


@pytest.fixture(scope="module")
def split(clean):
    train, test = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=SEED).split(clean, clean["latency_class"], clean["session_id"]))
    return clean.iloc[train], clean.iloc[test]


# ------------------------------------------------------------------ helper functions
def test_latency_class_boundaries():
    assert latency_class(0) == "fast" and latency_class(99) == "fast"
    assert latency_class(100) == "medium" and latency_class(1000) == "medium"
    assert latency_class(1001) == "slow" and latency_class(154_088_912) == "slow"
    assert latency_class(float("nan")) is None


def _calls(rows):
    frame = pd.DataFrame(rows, columns=["session_id", "emitted_at", "tool_name", "tool_wall_latency_ms"])
    frame["emitted_at"] = pd.to_datetime(frame["emitted_at"])
    frame["round_index"] = range(len(frame))
    frame["tool_index"] = 0
    return frame


def test_recent_speed_uses_only_calls_that_finished_before():
    calls = _calls([
        ("s", "2026-01-01 00:00:00.000", "Read", 500),        # finishes at 00:00:00.500
        ("s", "2026-01-01 00:00:00.200", "Bash", 3000),       # issued while the first call is still running
        ("s", "2026-01-01 00:00:01.000", "Edit", 10),         # the first call has finished, the second has not
        ("s", "2026-01-01 00:00:05.000", "Read", 40),         # now the second has finished too
    ])
    out = add_recent_speed(calls)
    assert out["prev_tool_name"].tolist() == ["none", "Read", "Bash", "Edit"]
    assert out["n_done_before"].tolist() == [0, 0, 1, 3]
    assert np.isnan(out["last_done_latency_ms"][0]) and np.isnan(out["last_done_latency_ms"][1])
    assert out["last_done_latency_ms"][2] == 500            # only the first call had finished
    assert out["last_done_latency_ms"][3] == 3000           # the call that finished last (at 3.2 s)
    assert out["median_last5_done_ms"][3] == np.median([500, 3000, 10])


def test_recent_speed_never_uses_the_current_calls_own_latency():
    calls = _calls([("s", "2026-01-01 00:00:00.000", "Read", 0), ("s", "2026-01-01 00:00:00.000", "Bash", 7777)])
    out = add_recent_speed(calls)
    assert out["n_done_before"].tolist() == [0, 0]           # a call that finishes at the same instant is not "before"
    assert out["last_done_latency_ms"].isna().all()


def test_recent_speed_stays_inside_a_session():
    calls = _calls([("a", "2026-01-01 00:00:00", "Read", 100), ("b", "2026-01-01 00:10:00", "Bash", 100)])
    out = add_recent_speed(calls)
    assert out["n_done_before"].tolist() == [0, 0] and out["prev_tool_name"].tolist() == ["none", "none"]


# ------------------------------------------------------------------ data
def test_cleaned_data_is_consistent(clean):
    assert CLEAN_PATH.exists() and len(clean) > 400_000
    assert clean["tool_call_id"].is_unique, "every call must appear once (copies would leak between train and test)"
    assert clean["latency_ms"].notna().all() and (clean["latency_ms"] >= 0).all()
    expected = np.where(clean["latency_ms"] < 100, "fast", np.where(clean["latency_ms"] <= 1000, "medium", "slow"))
    assert (expected == clean["latency_class"]).all()
    assert set(clean["latency_class"]) == set(CLASS_NAMES)
    shares = clean["latency_class"].value_counts(normalize=True)
    assert shares.max() < 0.40 and shares.min() > 0.30, "classes should stay balanced"


def test_recent_speed_columns_are_in_the_cleaned_file(clean):
    assert set(RECENT_SPEED + ["prev_tool_name"]) <= set(clean.columns)
    assert (clean["secs_since_last_done"].dropna() >= 0).all()


def test_inputs_never_include_the_answer_or_anything_known_only_afterwards(clean):
    assert not LEAKY & set(FEATURES)
    assert set(FEATURES) == set(CATEGORICAL) | set(NUMERIC)
    assert set(FEATURES) <= set(clean.columns)


def test_split_keeps_sessions_apart(split):
    train, test = split
    assert not set(train["session_id"]) & set(test["session_id"])


# ------------------------------------------------------------------ saved models and results
def test_three_models_saved_with_their_preprocessing(models):
    assert set(models) == {"Logistic Regression", "Random Forest", "Gradient Boosting"}
    for model in models.values():
        assert "prep" in model.named_steps, "the encoder and scaler must be saved inside the model"
        assert list(model.classes_) == sorted(CLASS_NAMES)


def test_saved_results_match_recomputed_test_metrics(models, split):
    _, test = split
    saved = pd.read_csv(ROOT / "Models" / "test_results.csv").set_index("Model")
    for name, model in models.items():
        pred = model.predict(test[FEATURES])
        assert accuracy_score(test["latency_class"], pred) == pytest.approx(saved.loc[name, "Accuracy"], abs=1e-9)
        assert f1_score(test["latency_class"], pred, average="macro") == pytest.approx(saved.loc[name, "Macro F1"], abs=1e-9)


def test_models_beat_the_baselines(split):
    saved = pd.read_csv(ROOT / "Models" / "test_results.csv").set_index("Model")
    best = saved.loc[["Logistic Regression", "Random Forest", "Gradient Boosting"], "Macro F1"].max()
    assert best > saved.loc["Tool name only", "Macro F1"] > saved.loc["Always the majority class", "Macro F1"]


def test_predictions_are_valid_for_every_tool_even_unseen_ones(models, split):
    _, test = split
    row = test[FEATURES].iloc[:1].copy()
    row["tool_name"] = "a_tool_the_model_has_never_seen"
    row["model"] = "a_new_model_name"
    for model in models.values():
        assert model.predict(row)[0] in CLASS_NAMES


def test_model_info_matches_the_code():
    info = json.loads((ROOT / "Models" / "model_info.json").read_text())
    assert info["features"] == FEATURES and info["classes"] == CLASS_NAMES
