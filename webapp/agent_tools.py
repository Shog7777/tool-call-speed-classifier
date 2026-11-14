"""Tools that let an LLM agent use the tool-call speed models.

The same functions are exposed three ways:
* as an MCP server (`python -m webapp.mcp_server`) for agents such as Claude Code,
* as JSON tool definitions (`GET /api/agent/tools`) for function-calling APIs,
* as an HTTP tool runner (`POST /api/agent/call`) used by the demo in the web page.

An agent refers to a call by its example number (0 to 299): real calls from the held-out test sessions,
so the answer can be compared with what really happened.
"""
import pandas as pd

from Helper.helper import FEATURES
from webapp.data import load_state

DEFAULT_MODEL = "Gradient Boosting"
state = {}          # filled once by get_state(); the web server shares this same dictionary

ADVICE = {
    "fast": "Run it in the foreground: it should come back almost at once (under 100 ms).",
    "medium": "Run it normally and expect up to a second before the result arrives.",
    "slow": "Start it in the background and keep working: it will probably take more than a second.",
}


def get_state():
    if not state:
        state.update(load_state())
    return state


def _top(probabilities):
    return max(probabilities, key=probabilities.get)


def _example(example_id):
    examples = get_state()["examples"]
    if not isinstance(example_id, int) or not 0 <= example_id < len(examples):
        return None
    return examples[example_id]


def _probabilities(model_name, inputs):
    model = get_state()["models"][model_name]
    row = {f: (float("nan") if inputs.get(f) is None else inputs[f]) for f in FEATURES}
    proba = model.predict_proba(pd.DataFrame([row], columns=FEATURES))[0]
    return {c: round(float(p), 4) for c, p in zip(model.classes_, proba)}


# ------------------------------------------------------------------ tools
def list_examples(limit: int = 10) -> dict:
    """List example tool calls (numbered 0 to 299) from sessions the models never saw."""
    rows = [{"example_id": e["id"], "tool": e["inputs"]["tool_name"], "provider": e["inputs"]["provider"]}
            for e in get_state()["examples"][: max(1, min(int(limit), 50))]]
    return {"total": len(get_state()["examples"]), "examples": rows}


def predict_tool_speed(example_id: int, model: str = DEFAULT_MODEL) -> dict:
    """Predict whether one example call will be fast (under 100 ms), medium (up to 1 s) or slow (over 1 s)."""
    example = _example(example_id)
    if example is None:
        return {"error": f"example_id must be a whole number from 0 to {len(get_state()['examples']) - 1}"}
    models = get_state()["models"]
    if model not in models:
        return {"error": f"Unknown model. Choose one of: {', '.join(models)}"}
    probabilities = _probabilities(model, example["inputs"])
    top = _top(probabilities)
    return {
        "example_id": example_id, "tool": example["inputs"]["tool_name"], "previous_tool": example["inputs"]["prev_tool_name"],
        "model": model, "predicted_class": top, "confidence": probabilities[top], "probabilities": probabilities,
        "all_models": {n: _top(_probabilities(n, example["inputs"])) for n in models},
        "what_really_happened": {"class": example["true_class"], "latency_ms": example["true_latency_ms"]},
    }


def scheduling_advice(example_id: int) -> dict:
    """Short advice for an agent: run this call in the foreground or in the background."""
    prediction = predict_tool_speed(example_id)
    if "error" in prediction:
        return prediction
    accuracy = max(r["Accuracy"] for r in get_state()["results"]["test"] if r["Model"] in get_state()["models"])
    cls = prediction["predicted_class"]
    return {"example_id": example_id, "predicted_class": cls, "confidence": prediction["confidence"], "advice": ADVICE[cls],
            "caution": f"On sessions it never saw the best model is right about {round(accuracy * 10)} times in 10, so treat this as a hint, not a promise."}


def compare_models() -> dict:
    """Accuracy and macro F1 on the held-out test sessions for the three models and the two baselines."""
    return {"test_sessions": get_state()["meta"]["test_sessions"], "results": get_state()["results"]["test"]}


TOOLS = {"list_examples": list_examples, "predict_tool_speed": predict_tool_speed,
         "scheduling_advice": scheduling_advice, "compare_models": compare_models}

TOOL_SCHEMAS = [
    {"name": "list_examples", "description": list_examples.__doc__,
     "input_schema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10}}}},
    {"name": "predict_tool_speed", "description": predict_tool_speed.__doc__,
     "input_schema": {"type": "object", "required": ["example_id"], "properties": {
         "example_id": {"type": "integer", "minimum": 0, "maximum": 299},
         "model": {"type": "string", "enum": ["Logistic Regression", "Random Forest", "Gradient Boosting"], "default": DEFAULT_MODEL}}}},
    {"name": "scheduling_advice", "description": scheduling_advice.__doc__,
     "input_schema": {"type": "object", "required": ["example_id"], "properties": {"example_id": {"type": "integer", "minimum": 0, "maximum": 299}}}},
    {"name": "compare_models", "description": compare_models.__doc__, "input_schema": {"type": "object", "properties": {}}},
]


def call_tool(name, arguments):
    """Run one tool by name, the way an agent's tool runner would."""
    if name not in TOOLS:
        return {"error": f"Unknown tool. Choose one of: {', '.join(TOOLS)}"}
    try:
        return TOOLS[name](**(arguments or {}))
    except TypeError as error:
        return {"error": f"Bad arguments: {error}"}
