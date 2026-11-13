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
