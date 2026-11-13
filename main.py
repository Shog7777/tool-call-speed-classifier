"""Streamlit app: how fast will this AI-agent tool call run? (fast, medium or slow)

Run from the project root with:  streamlit run main.py
"""
import json

import altair as alt
import joblib
import numpy as np
import pandas as pd
import streamlit as st

from Helper.helper import CLASS_NAMES, FEATURES, MODEL_FILES, PROJECT_ROOT, RECENT_SPEED

MODELS_DIR = PROJECT_ROOT / "Models"
IMAGES_DIR = PROJECT_ROOT / "Images"
DEFAULT_MODEL = "Gradient Boosting"
ICON = {"fast": "🟢", "medium": "🟡", "slow": "🔴"}
MEANING = {"fast": "under 100 ms", "medium": "100 ms to 1 s", "slow": "over 1 s"}

st.set_page_config(page_title="Tool-call speed predictor", page_icon="🪐", layout="wide")


@st.cache_resource
def load_models():
    return {name: joblib.load(MODELS_DIR / file) for name, file in MODEL_FILES.items()}


@st.cache_data
def load_assets():
    examples = json.loads((MODELS_DIR / "app_examples.json").read_text(encoding="utf8"))
    meta = json.loads((MODELS_DIR / "app_meta.json").read_text(encoding="utf8"))
    return examples, meta


def csv(name):
    return pd.read_csv(MODELS_DIR / name)


try:
    models = load_models()
    examples, meta = load_assets()
except FileNotFoundError as error:
    st.error(f"Required file not found: {error.filename}. Run Notebook 02 and Helper/build_app_assets.py first.")
    st.stop()

st.title("🪐 Tool-call speed predictor")
st.write(
    "An AI coding agent (Claude Code, Codex) calls tools all day: read a file, run a command, edit code. "
    "This app predicts, **before the tool runs**, whether the call will be **fast** (under 100 ms), **medium** "
    "(100 ms to 1 s) or **slow** (over 1 s). It is trained on real traces from the public SyFI TraceLab dataset."
)

with st.sidebar:
    st.header("Settings")
    selected = st.selectbox("Choose a model", list(models), index=list(models).index(DEFAULT_MODEL))
    st.caption("The selected model is highlighted; all three models always run.")
    st.divider()
    st.caption("Data: SyFI TraceLab v0.0.1 (Apache-2.0). Educational prototype.")

tab_predict, tab_whatif, tab_compare = st.tabs(["🔧 Predict", "🧪 Why recent speed matters", "📊 Model comparison"])


def probabilities(model, row):
    frame = pd.DataFrame([row], columns=FEATURES)
    proba = model.predict_proba(frame)[0]
    return dict(zip(model.classes_, proba))


# ------------------------------------------------------------------ Predict
with tab_predict:
    st.subheader("1. Choose a starting point")
    labels = [f"#{e['id']}  {e['inputs']['tool_name']}  ({e['inputs']['provider']})" for e in examples]
    choice = st.selectbox("Start from a real call that the models never saw (held-out test sessions)", range(len(examples)),
                          format_func=lambda i: labels[i], help="Values are filled in for you and can be edited below.")
    example = examples[choice]
    inputs = example["inputs"]
    st.caption(f"What really happened: this call took **{example['true_latency_ms']:,} ms**, which is **{example['true_class']}**.")

    st.subheader("2. The call and what had just happened")
    with st.form("prediction_form"):
        c1, c2, c3 = st.columns(3)
        k = f"_{choice}"                                    # new keys per example, so the form resets
        tool = c1.selectbox("Tool", meta["tools"] + ["(another tool)"], index=(meta["tools"] + ["(another tool)"]).index(inputs["tool_name"]) if inputs["tool_name"] in meta["tools"] else len(meta["tools"]), key="tool" + k)
        prev_options = ["none"] + meta["tools"] + ["(another tool)"]
        prev_tool = c2.selectbox("Previous tool in the session", prev_options, index=prev_options.index(inputs["prev_tool_name"]) if inputs["prev_tool_name"] in prev_options else len(prev_options) - 1, key="prev" + k)
        provider = c3.selectbox("Provider", meta["providers"], index=meta["providers"].index(inputs["provider"]), key="prov" + k)
        model_options = meta["models"] + ["(another model)"]
        model_name = c1.selectbox("Model", model_options, index=model_options.index(inputs["model"]) if inputs["model"] in model_options else len(model_options) - 1, key="mod" + k)
        input_chars = c2.number_input("Size of the tool input (characters)", min_value=0, value=int(inputs["input_chars"]), step=1, key="chars" + k)
        calls_in_round = c3.number_input("Calls issued together in this round", min_value=1, value=int(inputs["calls_in_round"]), step=1, key="cir" + k)

        st.markdown("**Recent speed** (calls of this session that had already finished)")
        none_finished = st.checkbox("No call of this session had finished yet", value=inputs["last_done_latency_ms"] is None, key="none" + k)
        r1, r2, r3, r4 = st.columns(4)
        last_latency = r1.number_input("Last finished call (ms)", min_value=0.0, value=float(inputs["last_done_latency_ms"] or 0.0), key="last" + k)
        median5 = r2.number_input("Median of the last 5 finished (ms)", min_value=0.0, value=float(inputs["median_last5_done_ms"] or 0.0), key="med" + k)
        since = r3.number_input("Seconds since it finished", min_value=0.0, value=float(inputs["secs_since_last_done"] or 0.0), key="since" + k)
        n_done = r4.number_input("Calls finished so far", min_value=0, value=int(inputs["n_done_before"]), step=1, key="ndone" + k)

        with st.expander("More inputs (position in the session, tokens, time)"):
            e1, e2, e3, e4 = st.columns(4)
            tool_index = e1.number_input("Position inside the round", min_value=0, value=int(inputs["tool_index"]), step=1, key="ti" + k)
            round_index = e2.number_input("Round number in the session", min_value=0, value=int(inputs["round_index"]), step=1, key="ri" + k)
            gap = e3.number_input("Seconds since the previous call was issued", min_value=0.0, value=float(inputs["seconds_since_prev_call"] or 0.0), key="gap" + k)
            hour = e4.number_input("Hour of the day", min_value=0, max_value=23, value=int(inputs["hour"]), step=1, key="hr" + k)
            f1, f2, f3, f4 = st.columns(4)
            weekday = f1.number_input("Weekday (0 = Monday)", min_value=0, max_value=6, value=int(inputs["weekday"]), step=1, key="wd" + k)
            tokens_total = f2.number_input("Input tokens of the round", min_value=0, value=int(inputs["input_tokens_total"]), step=1, key="tt" + k)
            prefix = f3.number_input("Prefix (cached) tokens", min_value=0, value=int(inputs["prefix_tokens"]), step=1, key="pf" + k)
            new_tokens = f4.number_input("Newly appended tokens", min_value=0, value=int(inputs["newly_append_tokens"]), step=1, key="nw" + k)
            g1, g2, g3 = st.columns(3)
            out_tokens = g1.number_input("Output tokens", min_value=0, value=int(inputs["output_tokens"]), step=1, key="ot" + k)
            reasoning = g2.number_input("Reasoning tokens (Codex)", min_value=0, value=int(inputs["reasoning_tokens"]), step=1, key="rt" + k)
            cache_read = g3.number_input("Cache-read tokens (Claude)", min_value=0, value=int(inputs["cache_read_tokens"]), step=1, key="cr" + k)
        submitted = st.form_submit_button("Predict speed", type="primary")

    if submitted:
        row = {
            "tool_name": tool, "prev_tool_name": prev_tool, "provider": provider, "model": model_name,
            "tool_index": tool_index, "calls_in_round": calls_in_round, "round_index": round_index, "input_chars": input_chars,
            "input_tokens_total": tokens_total, "prefix_tokens": prefix, "newly_append_tokens": new_tokens, "output_tokens": out_tokens,
            "reasoning_tokens": reasoning, "cache_read_tokens": cache_read, "seconds_since_prev_call": gap, "hour": hour, "weekday": weekday,
            "last_done_latency_ms": np.nan if none_finished else last_latency,
            "secs_since_last_done": np.nan if none_finished else since,
            "median_last5_done_ms": np.nan if none_finished else median5,
            "n_done_before": 0 if none_finished else n_done,
        }
        per_model = {name: probabilities(m, row) for name, m in models.items()}
        proba = per_model[selected]
        top = max(proba, key=proba.get)

        st.subheader(f"Prediction: {selected}")
        left, right = st.columns(2)
        left.metric("Predicted speed", f"{ICON[top]} {top}", help=f"{top} means {MEANING[top]}")
        right.metric("Confidence", f"{proba[top]:.0%}")
        st.bar_chart(pd.DataFrame({"probability": [proba[c] for c in CLASS_NAMES]}, index=CLASS_NAMES))
        if top == example["true_class"]:
            st.success(f"Matches what really happened ({example['true_class']}), as long as the inputs above are unchanged.")
        else:
            st.info(f"What really happened was **{example['true_class']}**. A single call can be a miss: on held-out sessions the best model is right " + f"{csv('test_results.csv')['Accuracy'].max():.0%} of the time.")

        st.subheader("All models side by side")
        table = pd.DataFrame(per_model).T[CLASS_NAMES]
        table.insert(0, "Predicted", table.idxmax(axis=1))
        shown = table.copy()
        for c in CLASS_NAMES:
            shown[c] = shown[c].map(lambda v: f"{v:.0%}")
        shown.index = [f"⭐ {n}" if n == selected else n for n in shown.index]
        st.dataframe(shown, width="stretch")

        if tool == "(another tool)" or model_name == "(another model)":
            st.warning("A tool or model name that is rare in the training data is grouped with the other rare ones.")
        if len({max(p, key=p.get) for p in per_model.values()}) == 3:
            st.info("The three models disagree completely, so treat this estimate with extra caution.")

# ------------------------------------------------------------------ What-if
with tab_whatif:
    st.subheader("What happens if the last finished call was slow or fast?")
    st.write(
        "Speed repeats inside a session: after a slow call the next one tends to be slow. "
        "Take the call chosen in the first tab and change only **how long the last finished call took**. "
        "Everything else stays the same."
    )
    base = dict(example["inputs"])
    if base["last_done_latency_ms"] is None:
        base.update({"last_done_latency_ms": 100.0, "median_last5_done_ms": 100.0, "secs_since_last_done": 5.0, "n_done_before": 1})
    grid = np.logspace(1, 5, 40)                                    # 10 ms to 100 s
    rows = []
    for ms in grid:
        row = dict(base)
        row.update({"last_done_latency_ms": ms, "median_last5_done_ms": ms})
        p = probabilities(models[selected], row)
        rows.append({"last finished call (ms)": ms, **{c: p[c] for c in CLASS_NAMES}})
    curve = pd.DataFrame(rows).melt(id_vars="last finished call (ms)", var_name="class", value_name="probability")
    chart = alt.Chart(curve).mark_line(strokeWidth=3).encode(
        x=alt.X("last finished call (ms):Q", scale=alt.Scale(type="log"), title="How long the last finished call took (ms, log scale)"),
        y=alt.Y("probability:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%"), title="Probability"),
        color=alt.Color("class:N", scale=alt.Scale(domain=CLASS_NAMES, range=["#62D4FF", "#F5C451", "#FF6B5B"]), title="Predicted class"),
        tooltip=["last finished call (ms)", "class", alt.Tooltip("probability:Q", format=".0%")],
    ).properties(height=330)
    st.altair_chart(chart, use_container_width=True)
    st.caption(f"{selected}, call #{example['id']} ({example['inputs']['tool_name']}). Horizontal axis: how long the last finished call took, 10 ms to 100 s. "
               "The last finished latency and the median of the last 5 are changed together. Note that this is a model answer, not a cause and effect proof.")
    ablation = csv("ablation_results.csv")
    with_speed = ablation.loc[ablation["Inputs"] == "All inputs", "Macro F1"].iloc[0]
    without = ablation.loc[ablation["Inputs"].str.startswith("Without recent speed"), "Macro F1"].iloc[0]
    c1, c2 = st.columns(2)
    c1.metric("Macro F1 with the recent-speed inputs", f"{with_speed:.3f}")
    c2.metric("Macro F1 without them", f"{without:.3f}", delta=f"{without - with_speed:+.3f}", delta_color="off")
    st.caption("Inputs that describe " + ", ".join(RECENT_SPEED) + " and the previous tool.")

# ------------------------------------------------------------------ Comparison
with tab_compare:
    st.subheader("Performance on held-out sessions")
    shown = csv("test_results.csv").set_index("Model")
    st.dataframe(shown.style.format("{:.3f}").highlight_max(axis=0, color="#c6efce"), width="stretch")
    st.caption("Accuracy, macro F1 and balanced accuracy on 743 test sessions the models never saw (higher is better). Green marks the best in each column.")
    st.bar_chart(shown[["Accuracy", "Macro F1"]])
    best = shown["Macro F1"].idxmax()
    st.success(f"Best model: **{best}**. The two baselines (always the most frequent class, and knowing only the tool name) show how much the models add.")

    st.subheader("A stricter test: users the model has never seen")
    st.dataframe(csv("unseen_users_results.csv").set_index("Model").style.format("{:.3f}"), width="stretch")
    st.subheader("Looking forward in time")
    st.dataframe(csv("time_split_results.csv").set_index("Model").style.format("{:.3f}"), width="stretch")
    st.subheader("What helps? Removing inputs one group at a time")
    ab = csv("ablation_results.csv").set_index("Inputs")
    st.bar_chart(ab[["Macro F1"]])

    p1, p2 = st.columns(2)
    if (IMAGES_DIR / "confusion_matrix.png").exists():
        p1.image(str(IMAGES_DIR / "confusion_matrix.png"), caption="Confusion matrix of the best model")
    if (IMAGES_DIR / "permutation_importance.png").exists():
        p2.image(str(IMAGES_DIR / "permutation_importance.png"), caption="What the best model relies on")
