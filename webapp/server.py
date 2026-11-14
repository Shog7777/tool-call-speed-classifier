"""FastAPI bonus: a web version of the tool-call speed predictor, with a space-themed page.

Run from the project root with:
    python -m uvicorn webapp.server:app --reload
then open http://127.0.0.1:8000
"""
import math
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from Helper.helper import CATEGORICAL, CLASS_NAMES, FEATURES, NUMERIC, RECENT_SPEED
from webapp import agent_tools

STATIC_DIR = Path(__file__).resolve().parent / "static"
OPTIONAL = {"last_done_latency_ms", "secs_since_last_done", "median_last5_done_ms", "seconds_since_prev_call"}   # empty for the first calls of a session
state = agent_tools.state          # the same dictionary the agent tools use


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the saved pipelines and the example calls once at start-up."""
    agent_tools.get_state()
    yield
    state.clear()


app = FastAPI(title="Tool-call speed API", version="1.0", lifespan=lifespan)


class CallInputs(BaseModel):
    inputs: dict[str, str | float | None]
    model: str | None = None

    @field_validator("inputs")
    @classmethod
    def check_inputs(cls, value):
        missing = [f for f in FEATURES if f not in value and f not in OPTIONAL]
        if missing:
            raise ValueError(f"Missing inputs: {missing}")
        for name in CATEGORICAL:
            if not isinstance(value[name], str) or not value[name] or len(value[name]) > 80:
                raise ValueError(f"{name} must be a short, non-empty text")
        for name in NUMERIC:
            v = value.get(name)
            if v is None:
                if name not in OPTIONAL:
                    raise ValueError(f"{name} is required")
                continue
            if isinstance(v, str) or not math.isfinite(v):
                raise ValueError(f"{name} must be a finite number")
            if v < 0:
                raise ValueError(f"{name} cannot be negative")
        return value


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    """Return a clean 422 (the default handler echoes the bad input, and NaN cannot be written as JSON)."""
    errors = [{"loc": list(e["loc"]), "msg": str(e["msg"])} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def to_frame(inputs):
    row = {f: inputs.get(f) for f in FEATURES}
    for name in OPTIONAL:
        if row[name] is None:
            row[name] = np.nan
    return pd.DataFrame([row], columns=FEATURES)


def class_probabilities(model, frame):
    proba = model.predict_proba(frame)[0]
    return {c: float(p) for c, p in zip(model.classes_, proba)}


@app.get("/api/meta")
def meta():
    """Names of tools, models and providers, typical ranges, and every saved result table."""
    m = state["meta"]
    return {"classes": CLASS_NAMES, "models": list(state["models"]), "tools": m["tools"], "providers": m["providers"],
            "model_names": m["models"], "ranges": m["ranges"], "features": FEATURES, "recent_speed": RECENT_SPEED,
            "test_calls": m["test_calls"], "test_sessions": m["test_sessions"], "facts": m["facts"], "results": state["results"]}


@app.get("/api/examples")
def examples():
    """300 real calls from the held-out test sessions, with what really happened."""
    return state["examples"]


@app.post("/api/predict")
def predict(request: CallInputs):
    """Probability of fast, medium and slow from every saved model."""
    frame = to_frame(request.inputs)
    probabilities = {name: class_probabilities(m, frame) for name, m in state["models"].items()}
    ranges = state["meta"]["ranges"]
    outside = []
    for name in NUMERIC:
        v = request.inputs.get(name)
        if v is None:
            continue
        span = ranges[name]["max"] - ranges[name]["min"]
        if not (ranges[name]["min"] - 0.05 * span <= v <= ranges[name]["max"] + 0.05 * span):
            outside.append(name)
    known = set(state["meta"]["tools"])
    return {"probabilities": probabilities,
            "predicted": {n: max(p, key=p.get) for n, p in probabilities.items()},
            "outside_training_range": outside,
            "rare_names": [n for n in ("tool_name", "prev_tool_name") if request.inputs[n] not in known and request.inputs[n] != "none"]}


@app.post("/api/whatif")
def whatif(request: CallInputs):
    """Change only the latency of the last finished call (10 ms to 100 s) and see the class probabilities."""
    model_name = request.model or "Gradient Boosting"
    if model_name not in state["models"]:
        raise HTTPException(status_code=422, detail=f"Unknown model: {model_name}")
    inputs = dict(request.inputs)
    if inputs.get("last_done_latency_ms") is None:
        inputs.update({"last_done_latency_ms": 100.0, "median_last5_done_ms": 100.0, "secs_since_last_done": 5.0,
                       "n_done_before": max(1, inputs.get("n_done_before") or 1)})
    grid = np.logspace(1, 5, 30)
    frames = []
    for ms in grid:
        row = dict(inputs)
        row.update({"last_done_latency_ms": float(ms), "median_last5_done_ms": float(ms)})
        frames.append(to_frame(row))
    model = state["models"][model_name]
    proba = model.predict_proba(pd.concat(frames, ignore_index=True))
    order = list(model.classes_)
    return {"model": model_name, "latency_ms": [float(v) for v in grid],
            "probabilities": {c: [float(v) for v in proba[:, order.index(c)]] for c in CLASS_NAMES}}


class ToolCall(BaseModel):
    name: str
    arguments: dict = {}


@app.get("/api/agent/tools")
def agent_tools_list():
    """Tool definitions (JSON Schema) that an LLM agent can call."""
    return agent_tools.TOOL_SCHEMAS


@app.post("/api/agent/call")
def agent_call(call: ToolCall):
    """Run one tool the way an agent's tool runner would."""
    return {"tool": call.name, "arguments": call.arguments, "result": agent_tools.call_tool(call.name, call.arguments)}


app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
