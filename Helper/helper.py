"""Shared helpers for the tool-call speed classifier (used by the notebooks and the apps)."""
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "Data" / "Original" / "syfi_coding_trace.duckdb"
CLEAN_PATH = PROJECT_ROOT / "Data" / "Cleaned" / "tool_calls_cleaned.csv.gz"

SEED = 42
CLASS_NAMES = ["fast", "medium", "slow"]
FAST_MS, SLOW_MS = 100, 1000     # fast < 100 ms, medium 100 to 1000 ms, slow > 1000 ms


def latency_class(ms):
    """Turn a latency in milliseconds into 'fast', 'medium' or 'slow'."""
    if pd.isna(ms):
        return None
    if ms < FAST_MS:
        return "fast"
    return "medium" if ms <= SLOW_MS else "slow"


def connect(path=DB_PATH):
    """Open the TraceLab DuckDB file read-only."""
    return duckdb.connect(str(path), read_only=True)


def load_tool_calls(path=DB_PATH):
    """One row per tool call, with the columns of the round (the model turn) that issued it."""
    query = """
        SELECT t.round_pk, t.tool_index, t.tool_name, t.tool_call_id, t.emitted_at,
               t.tool_wall_latency_ms, t.tool_internal_latency_ms, t.is_error,
               t.input_chars, t.result_chars,
               r.provider, r.model, r.session_id, r.user, r.round_index,
               r.input_tokens_total, r.prefix_tokens, r.newly_append_tokens,
               r.claude_cache_read_input_tokens, r.output_tokens, r.reasoning_output_tokens
        FROM tool_calls t JOIN rounds r USING (round_pk)
    """
    with connect(path) as con:
        return con.execute(query).df()


# ---------------------------------------------------------------- modelling
CATEGORICAL = ["tool_name", "provider", "model"]
NUMERIC = ["tool_index", "calls_in_round", "round_index", "input_chars", "input_tokens_total", "prefix_tokens",
           "newly_append_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens",
           "seconds_since_prev_call", "hour", "weekday"]
FEATURES = CATEGORICAL + NUMERIC
HEAVY_TAIL = ["input_chars", "input_tokens_total", "prefix_tokens", "newly_append_tokens", "output_tokens",
              "reasoning_tokens", "cache_read_tokens", "seconds_since_prev_call", "round_index"]
MODEL_FILES = {
    "Logistic Regression": "logistic_regression.joblib",
    "Random Forest": "random_forest.joblib",
    "Gradient Boosting": "gradient_boosting.joblib",
}


def load_clean(path=CLEAN_PATH):
    """The cleaned tool-call table written by Notebook 01."""
    return pd.read_csv(path)


def build_preprocessor(scale=False):
    """Turns the raw columns into numbers, inside the pipeline (so it is fitted on training rows only).

    scale=True is for the linear model: heavy-tailed counts go through log1p, then everything is standardised.
    Rare tools and models are grouped into one 'infrequent' column. The first call of a session has no gap,
    so that gap is filled with the training median and flagged with an extra column.
    """
    import numpy as np
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

    cat = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=200, sparse_output=False)
    steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    heavy_steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        heavy_steps += [("log", FunctionTransformer(np.log1p, validate=False)), ("scale", StandardScaler())]
        steps += [("scale", StandardScaler())]
    plain_numeric = [c for c in NUMERIC if c not in HEAVY_TAIL]
    return ColumnTransformer([
        ("cat", cat, CATEGORICAL),
        ("heavy", Pipeline(heavy_steps), HEAVY_TAIL),
        ("plain", Pipeline(steps), plain_numeric),
    ])
