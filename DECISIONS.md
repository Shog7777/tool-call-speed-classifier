# Project 2: AI Agent Tool-Call Speed Classifier

Second course project, same rules as the NASA regression brief, but a **classification** task.

## Idea
Predict how fast a coding agent's tool call will run (fast, medium or slow) from what is known when the
call is made: which tool, how big the input is, which provider and model, how long the context already is.

## Data (checked, not assumed)
- SyFI TraceLab, release **v0.0.1**, `syfi_coding_trace.duckdb` (95 MB), repository uw-syfi/TraceLab, licence **Apache-2.0**.
- SHA-256 verified against the release notes (97715265...f15619).
- Tables: `rounds` 357,161 | `tool_calls` 432,510 | `timing_events` 1,496,416.
- 4,265 sessions in `rounds`; 3,713 sessions keep at least one tool call after cleaning. 43 pseudonymous users. Providers: Claude 140,338 rounds, Codex 216,823 rounds.
- The raw .duckdb is not committed (too large). Download command is in the README.

## Target (decided with the student)
`tool_wall_latency_ms` turned into 3 classes: fast < 100 ms, medium 100 to 1000 ms, slow > 1000 ms.
Rows with a missing latency are dropped (548 after removing repeated calls).
Measured class shares after cleaning: fast 36.4%, medium 31.3%, slow 32.3%, so the classes are balanced and the majority baseline is 36.4%.

## Things found in the data that shape the design
- 85 distinct tool names; the top ones are exec_command, Bash, write_stdin, Read, apply_patch.
- `write_stdin` has a median latency of about 5 s: in v0.0.1 it is a continuation of a running command, not a separate tool.
  Decide in EDA whether to keep, merge or separate it, and say why.
- `tool_internal_latency_ms` is missing for 172,564 rows (40%).
- `is_error` is missing for 64,421 rows (15%).
- Latency has a long tail (99th percentile 180 s, max 154,088,912 ms).

## Leakage rules (decide before modelling)
Only use what is known when the call is issued.
- NOT allowed as inputs: `result_at`, `tool_internal_latency_ms`, `result_chars`, `is_error`, anything from `timing_events` after the call.
- Allowed: tool name, input_chars, provider, model, token counts of the round, round_index, position in the session, hour of day from emitted_at.
- Split by session (GroupKFold) so rows of one session never sit in both train and test. Also check a split by user.

## Phases (stop after each one)
1. EDA and preprocessing (Notebook 01) -> cleaned file.
2. Modelling and evaluation (Notebook 02): Logistic Regression, Random Forest, Gradient Boosting (+ a majority-class baseline). Metrics: accuracy, macro F1, per-class precision/recall, confusion matrix.
3. Apps: Streamlit `main.py` and FastAPI (space theme from branch `space-agent-theme` of project 1).
4. Presentation: 8 to 10 slides, 10 minutes.
5. README, tests, Git (one branch per member, at least 15 commits).

## Cleaning decisions (checked in Notebook 01)
- 10,186 `tool_call_id`s appear more than once (23,640 rows, mostly the same call copied into another session). We keep the **earliest** copy, by time then round id, using no latency information. 13,454 rows removed, 419,056 left.
  The replayed copy usually has 0 ms (latest copy 0 ms in 3,887 cases, earliest copy in 2).
- `calls_in_round` is counted before the removal; the gap to the previous call is computed after it but before dropping calls without latency.
- 548 calls without latency are dropped: 418,508 rows, 21 columns.
- Zero latencies (8,197 rows, 2.0%) are kept as `fast`; the old `shell` tool is 83.1% zeros and was probably not timed. Stated as a limitation.
- Fixed waits are visible (about 5.0 s for `write_stdin`, about 1.16 s for `exec_command`): per-tool results are reported in Notebook 02.

## Modelling decisions (Notebook 02, all numbers from its outputs)
- Inputs (21): tool name, previous tool, provider, model, 13 numbers (position in session, token and size counts, gaps, hour, weekday) and four numeric "recent speed" values built only from calls that had finished strictly before the call was issued.
- Splits: 80/20 by session (seed 42) for the main test; grouped 5-fold CV inside the training sessions; a user-held-out 5-fold check; a time-ordered check (earliest 80% of sessions train, latest 20% test).
- Models: Logistic Regression, Random Forest, Gradient Boosting (HistGradientBoostingClassifier, so that 330,000 rows fit in minutes). Baselines: majority class and tool name only.
- Result: Gradient Boosting, accuracy 0.699, macro F1 0.698 (95% CI 0.667 to 0.731); tool-name-only 0.546; gain +0.152 (CI +0.129 to +0.183). Unseen users: 0.663. Time-ordered: 0.696.
- Recent-speed inputs are the largest block (removing them: -0.083). Hour and weekday add nothing measurable and are kept only because removing them changes nothing important.
- Saved models are the ones trained on the training sessions (the ones that were evaluated), so the saved results can be recomputed exactly (tests/test_project.py does it).
