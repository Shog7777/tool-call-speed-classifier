"""Shared helpers for the tool-call speed classifier (used by the notebooks and the apps)."""
from pathlib import Path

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
    import duckdb     # only Notebook 01 needs it, so the apps and the tests do not have to install it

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
RECENT_SPEED = ["last_done_latency_ms", "secs_since_last_done", "median_last5_done_ms", "n_done_before"]
CATEGORICAL = ["tool_name", "prev_tool_name", "provider", "model"]
NUMERIC = ["tool_index", "calls_in_round", "round_index", "input_chars", "input_tokens_total", "prefix_tokens",
           "newly_append_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens",
           "seconds_since_prev_call", "hour", "weekday"] + RECENT_SPEED
FEATURES = CATEGORICAL + NUMERIC
HEAVY_TAIL = ["input_chars", "input_tokens_total", "prefix_tokens", "newly_append_tokens", "output_tokens",
              "reasoning_tokens", "cache_read_tokens", "seconds_since_prev_call", "round_index",
              "last_done_latency_ms", "secs_since_last_done", "median_last5_done_ms", "n_done_before"]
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


def add_recent_speed(calls):
    """Adds what a monitor would already know when each call is issued: what happened just before it in the same session.

    `calls` needs the columns session_id, emitted_at, tool_name and tool_wall_latency_ms (NaN allowed), and must be
    sorted by session_id, emitted_at, round_index, tool_index. A call counts as finished only if it finished
    strictly before the current call was issued (emitted_at + latency < emitted_at of the current call), so the
    current call's own latency can never leak in. New columns:
      prev_tool_name        tool of the call issued just before ('none' for the first call of a session)
      last_done_latency_ms  latency of the most recently finished call
      secs_since_last_done  seconds between that call finishing and the current call being issued
      median_last5_done_ms  median latency of the last 5 finished calls
      n_done_before         how many calls of the session had finished
    """
    import numpy as np

    out = calls.copy()
    n = len(out)
    last_lat = np.full(n, np.nan)
    since = np.full(n, np.nan)
    med5 = np.full(n, np.nan)
    n_done = np.zeros(n)
    prev_tool = np.full(n, "none", dtype=object)
    emitted = out["emitted_at"].values.astype("datetime64[ns]").astype("int64")
    latency = out["tool_wall_latency_ms"].astype("float64").values
    tools = out["tool_name"].values
    for _, idx in out.groupby("session_id").indices.items():
        e, lat = emitted[idx], latency[idx]
        known = np.where(~np.isnan(lat))[0]
        done_at = e + np.nan_to_num(lat).astype("int64") * 1_000_000     # exact integer nanoseconds, no float rounding
        # finished-first order; calls that finish in the same instant keep the order in which they were issued
        order = known[np.lexsort((known, done_at[known]))]
        done_sorted, lat_sorted = done_at[order], lat[order]
        count = np.searchsorted(done_sorted, e, side="left")     # finished strictly before each call was issued
        n_done[idx] = count
        for k in np.where(count > 0)[0]:
            c = count[k]
            last_lat[idx[k]] = lat_sorted[c - 1]
            since[idx[k]] = (e[k] - done_sorted[c - 1]) / 1e9
            med5[idx[k]] = np.median(lat_sorted[max(0, c - 5):c])
        prev_tool[idx[1:]] = tools[idx[:-1]]
    out["prev_tool_name"] = prev_tool
    out["last_done_latency_ms"] = last_lat
    out["secs_since_last_done"] = since
    out["median_last5_done_ms"] = med5
    out["n_done_before"] = n_done
    return out
