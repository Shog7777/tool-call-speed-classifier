# Tool-Call Speed Classifier for AI Coding Agents

Can we tell, **before a tool runs**, whether an AI coding agent's tool call will be **fast** (under 100 ms), **medium** (100 ms to 1 s) or **slow** (over 1 s)? This project answers it with classification models trained on real traces of Claude Code and Codex (the public **SyFI TraceLab** dataset).

It is a **classification** project, a companion to the NASA turbofan regression project. The same course rules apply: two executed notebooks, saved models with their preprocessing, a Streamlit app (`main.py`), a README, tests and a presentation.

## Project description

- **Task:** multi-class classification of a tool call into `fast`, `medium` or `slow`.
- **Inputs (21):** the tool, the previous tool, provider, model, size of the tool input, token counts, position in the session, and **recent speed**: how fast the earlier calls of the same session turned out to be (only calls that had already finished before the current call was issued).
- **Best model:** Gradient Boosting, **accuracy 0.699 and macro F1 0.698** on sessions it never saw, against 0.546 for a model that knows only the tool name.
- **Apps:** a Streamlit app (required) and a space-themed FastAPI web app (bonus).

## Dataset

- **SyFI TraceLab**, release **v0.0.1** (`syfi_coding_trace.duckdb`, 95 MB, SHA-256 `97715265367cc72376475f5d444c8e1900b88cab1482aa7b9a742894d9f15619`).
- Source: <https://github.com/uw-syfi/TraceLab> (licence Apache-2.0). Paper: *TraceLab: Characterizing Coding Agent Workloads for LLM Serving* (2026).
- Tables used: `tool_calls` (432,510 calls) joined to `rounds` (357,161 model turns). 4,265 sessions in `rounds`, 43 pseudonymous users, providers Claude and Codex.
- **Target:** `tool_wall_latency_ms` (time between issuing a call and getting its result) turned into three classes.
- The raw DuckDB file is **not** in the repository (too large). Download it (see Setup). The cleaned file `Data/Cleaned/tool_calls_cleaned.csv.gz` (418,508 rows, 22 MB) **is** included, so Notebook 02, the tests and the apps run without the raw data.

## Repository structure

```
├── Data/
│   ├── Original/            # put syfi_coding_trace.duckdb here (not committed)
│   └── Cleaned/             # tool_calls_cleaned.csv.gz, created by Notebook 01
├── Notebooks/
│   ├── 01_EDA_and_Preprocessing.ipynb
│   └── 02_Modeling_and_Evaluation.ipynb
├── Helper/
│   ├── helper.py            # data loading, classes, recent-speed features, preprocessing pipeline
│   └── build_app_assets.py  # builds the small example/meta files the apps need
├── Models/                  # three saved pipelines + all result tables (CSV) + app files
├── Images/                  # plots saved by the notebooks
├── Presentation/            # 10-slide PowerPoint
├── webapp/                  # FastAPI app (server.py, static/ page), agent_tools.py, mcp_server.py
├── main.py                  # Streamlit app
├── tests/                   # 26 automated checks
├── DECISIONS.md             # every decision with its evidence
├── requirements.txt, requirements-dev.txt, ruff.toml
└── README.md
```

## Python version

Python **3.14** (developed and tested with 3.14.6). Other recent Python 3 versions should work with matching package versions.

## Setup

Run these in a terminal in the project folder.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**Download the raw data (only needed to re-run Notebook 01).** With the GitHub CLI, or with any browser/`curl`:

```bash
gh release download v0.0.1 -R uw-syfi/TraceLab -p syfi_coding_trace.duckdb --dir Data/Original
# or: curl -L -o Data/Original/syfi_coding_trace.duckdb https://github.com/uw-syfi/TraceLab/releases/download/v0.0.1/syfi_coding_trace.duckdb
```

Check the download against the SHA-256 above (`sha256sum` on macOS/Linux, `Get-FileHash` on Windows).

## Run the notebooks

Open the notebooks in VS Code or Jupyter and run them top to bottom with the project's `.venv` as the kernel.

1. `Notebooks/01_EDA_and_Preprocessing.ipynb` needs the raw DuckDB file. About 3 minutes. It writes `Data/Cleaned/tool_calls_cleaned.csv.gz`.
2. `Notebooks/02_Modeling_and_Evaluation.ipynb` needs only the cleaned file. About 50 minutes (cross-validation and tuning of three models on 315,000 rows). It writes the models and result tables in `Models/`.

After Notebook 02, build the small files the apps use:

```bash
python Helper/build_app_assets.py
```

## Run the Streamlit app

```bash
python -m streamlit run main.py
```

Open the local URL shown in the terminal (usually http://localhost:8501). Pick a real call the models never saw (or edit any input), press **Predict speed**, and compare the three models side by side. The other tabs show why recent speed matters (what-if curve) and the full model comparison.

## Run the FastAPI web app (bonus)

**Live version:** https://tool-call-speed-classifier.vercel.app (hosted on Vercel from the `vercel` branch, which has a slim `requirements.txt` and an `api/index.py` entry point; `main` is the full project).

```bash
python -m uvicorn webapp.server:app
```

Open http://127.0.0.1:8000. A golden night sky (stars, comets, a ringed planet, words like LLM and MCP drifting by, and the Claude and Codex logos as stars and orbiting moons). The ring around the answer is split in three arcs for fast, medium and slow; eight moon phases show where the call sits between fast and slow; controls change the call and re-predict; charts show the effect of recent speed and the model results.

**API endpoints:** `GET /api/meta`, `GET /api/examples`, `POST /api/predict`, `POST /api/whatif`, `GET /api/agent/tools`, `POST /api/agent/call`.

**AI-agent tools (MCP).** The models are also wrapped as tools an LLM agent can call: `list_examples`, `predict_tool_speed`, `scheduling_advice` (run in the foreground or in the background) and `compare_models`. The page has a demo agent (real tool calls, templated wording because no LLM runs in the page). To use them from a real agent:

```bash
claude mcp add tool-speed -- python -m webapp.mcp_server
```

## Run the tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
```

The 26 tests check the helper functions (class limits, the recent-speed features), the cleaned data, that no input is a column known only after the call, that the saved models and results can be recomputed exactly, the README results table, every API endpoint, the agent tools, the MCP server and the Streamlit app.

## Work summary

1. **Understanding the data** — three tables in a DuckDB file; tool calls joined to the round that issued them.
2. **Target** — latency in milliseconds has a huge tail (99th percentile about 174 s), so it is turned into three classes with limits at 100 ms and 1 s. The classes are balanced (36.4%, 31.3%, 32.3%).
3. **Cleaning** — 10,186 call ids appear more than once (the same call copied into other sessions), which would leak between train and test; the earliest copy is kept, with a rule that never looks at the latency (13,454 rows removed). 548 calls without latency are dropped. Result: 418,508 rows.
4. **Leakage rules** — only what is known when the call is issued is used. The latency, the internal latency, the result size and the error flag are never inputs.
5. **Recent speed** — speed repeats inside a session (after a slow call the next one is slow 57.6% of the time). Five inputs describe the calls that had already finished strictly before the current call. A one-by-one recomputation on 4,332 calls found no difference with the fast function.
6. **Splits** — 80/20 by session (seed 42), grouped 5-fold cross-validation, a test on completely unseen users, and a time-ordered test.
7. **Models** — baselines (always the majority class; tool name only), then Logistic Regression, Random Forest and Gradient Boosting. Preprocessing (encoding, filling gaps, log and scaling) is inside each pipeline.
8. **Tuning** — `GridSearchCV` with session-grouped folds, by macro F1.
9. **Evaluation** — held-out sessions scored once, a confidence interval that resamples whole sessions, ablations, per-tool results, permutation importance.
10. **Saving and apps** — three fitted pipelines saved with their preprocessing, and the Streamlit and FastAPI apps load them.

## Final results

Held-out test: 743 sessions (103,805 calls) never used for any choice.

| Model | Accuracy | Macro F1 | Balanced accuracy |
|---|---|---|---|
| Always the majority class | 0.369 | 0.180 | 0.333 |
| Tool name only | 0.548 | 0.546 | 0.557 |
| Logistic Regression | 0.601 | 0.602 | 0.602 |
| Random Forest | 0.696 | 0.696 | 0.696 |
| Gradient Boosting | **0.699** | **0.698** | **0.698** |

- **Confidence:** Gradient Boosting macro F1 0.698, 95% interval 0.667 to 0.731 (resampling whole sessions). The gain over the tool-name-only model is +0.152 (95% interval +0.129 to +0.183).
- **Cross-validation** (5 session-grouped folds, training sessions): Gradient Boosting 0.719, Random Forest 0.701, Logistic Regression 0.630.
- **New people:** with whole users held out, Gradient Boosting reaches macro F1 0.663 (tool name only: 0.541).
- **Going forward in time:** trained on the earliest 80% of sessions and tested on the latest ones: 0.696 (tool name only: 0.533). The test period is short, about 11 days.
- **Per class** (Gradient Boosting): fast F1 0.732, medium 0.648, slow 0.715. The middle class is the hardest.
- **What helps most:** removing the five recent-speed inputs drops macro F1 from 0.698 to 0.615; removing the tool name drops it to 0.673; removing token and size counts to 0.682. Hour and weekday add nothing measurable.

## Limitations

- One dataset of recorded sessions from 43 people; habits differ a lot (the share of slow calls per user goes from 1.4% to 83.3%). On new people the score is lower (0.663).
- The limits of 100 ms and 1 s are our choice. The middle class is the hardest to predict.
- Some tools show fixed waits (about 5.0 s for `write_stdin`, about 1.16 s for `exec_command`), so part of the speed is a built-in delay and not real work.
- The old `shell` tool has 83.1% of its latencies at exactly 0 ms, which were most likely not measured. They are kept as `fast`.
- Release v0.0.1 counts the waits of `write_stdin` as separate calls; release v0.0.2 counts them as part of the original command, so results are not directly comparable across releases.
- For `write_stdin` and `shell_command` the model barely finds the rarer classes.
- Educational prototype, not a scheduling or billing tool.

## References

- TraceLab: <https://github.com/uw-syfi/TraceLab> and <https://tracelab.cs.washington.edu/>.
- scikit-learn documentation (pipelines, `HistGradientBoostingClassifier`, grouped cross-validation).
