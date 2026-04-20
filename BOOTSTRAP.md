# Bootstrap prompt for the null-flex experiment

Paste this into a fresh agent session at the start of an experiment run. It assumes the prereg is locked and all artifacts are committed.

---

You are running the `null-flex` classifier-feasibility experiment from the repository at `/Users/junekim/Documents/null-flex/`. Read these files in order before doing anything:

1. `PREREGISTRATION.md` — the locked study design. Treat it as binding.
2. `extract_gt.py`, `sample_trials.py`, `build_input.py`, `classifier_prompt.md`, `model_config.json` — the locked artifacts. Do not edit any of them mid-experiment.
3. `WORKLOG.md` and `worklog/WORK_LOG.md` — prior session notes. Append to the latter as you work; never edit prior entries.

## Governing principle

**Data is sacred; code is not.** Raw classifier outputs, once produced under the locked prompt and model config, are immutable. Scoring, parsing, and ground-truth-extraction code can be fixed in flight — but only re-scoring uses the cached raw outputs; the LLM is never re-called for trials already classified. A bug in code that changed what the model saw or how it was configured requires a full restart from trial 1.

## What the experiment does

For each trial in `sample_order.csv`, in order, in adaptive batches (sizes per the prereg):
1. Read the blinded input from `blinded_inputs.jsonl` (only `prompt_input` field; never the audit metadata).
2. Send the locked prompt + input to Claude Sonnet 4.6 at temperature 0 with the tool-use schema in `model_config.json`.
3. Append the raw response, parsed class, confidence, reasoning, and a UTC timestamp to `results.csv`.
4. After the batch completes, update Beta marginals + Dirichlet rows + pipeline-failure Beta from the scoring table.
5. Compute the Bayesian success/failure probabilities and (if N ≥ 150) the PPoS/PPoF futility probabilities.
6. Apply the decision rules. If success/failure/futility triggers, stop. Else continue.

## Hard rules during a run

- **No peeking.** During a batch, only pipeline-health metrics (parse-error rate, API-failure rate, elapsed time) are visible. Classifier accuracy is computed only at batch boundaries and only for the decision rules.
- **No prompt or config edits.** Any change to `classifier_prompt.md` or `model_config.json` requires a full restart from trial 1 and a new preregistration commit.
- **No mixing partial runs.** If a programming-error condition triggers (per the prereg), discard all classifier outputs and restart from trial 1.
- **Verify model ID.** The Anthropic API response includes a `model` field. If it doesn't match `claude-sonnet-4-6` exactly, that is model-version drift → abort and restart.
- **Verify input integrity.** Before sending each prompt, recompute the SHA-256 of the assembled prompt input and confirm it matches the `sha256` field in `blinded_inputs.jsonl`. If mismatch, that is an input-corpus bug → abort and restart.

## Pre-run checks (do these before the first API call)

1. Confirm `sample_order.csv` exists and has 2,000 rows.
2. Confirm `registry_gt.csv` exists and has a row for every NCT in `sample_order.csv`.
3. Confirm `blinded_inputs.jsonl` has one row per `sample_order.csv` row (no silent drops; if missing rows, regenerate `sample_order.csv`).
4. Confirm `classifier_prompt.md` and `model_config.json` are committed (clean `git status`).
5. Compute and log the SHA-256 of `classifier_prompt.md`, `model_config.json`, `sample_order.csv`, `registry_gt.csv`, and `blinded_inputs.jsonl`. Append all five hashes to `worklog/WORK_LOG.md` with a timestamp before the first API call. This is the lock-and-load record.

## During the run

- Append every API response (raw JSON) to `results.csv` immediately after receiving it. Do not buffer in memory and write at batch end.
- After each batch boundary:
  - Update posteriors using the scoring table.
  - Compute the success rule (joint Dirichlet ≥ 0.95 above 0.80, all four metrics with sufficient support, abstention rate ≤ 20%) and the failure rule (any single Beta marginal ≥ 0.95 below 0.70).
  - If N ≥ 150: compute PPoS and PPoF (10,000 MC samples, seed `20260419-futility` + batch number).
  - Append a row to `posteriors_by_batch.csv` with all four Beta parameters, the joint Dirichlet rows, the pipeline-failure Beta, the decision-rule values, and the PPoS/PPoF.
  - Append a one-line entry to `worklog/WORK_LOG.md` with batch number, N, posteriors, decision-rule values.
- If a decision rule triggers at any boundary, stop. Generate the final report (see Reporting).

## On error

- **Classifier-behavior error** (prompt truncation, blinding failure, model-version drift, input mismatch): stop, fix, commit, restart from trial 1. Discard all classifier outputs from the failed run.
- **Scoring-only error** (parser bug, scoring-table bug, PPoS code bug, `extract_gt.py` bug): stop, fix, commit, re-score from cached `results.csv`, resume classification from where it stopped. Document the before/after impact in `WORKLOG.md`.
- **Pipeline failure** (>30% parse + API failures over 50 consecutive trials): mark run as technically failed, do not attempt H1 evaluation, generate descriptive report.

## Reporting (regardless of outcome)

When the run terminates (success / failure / futility / N=2000 indeterminate / technical failure), produce:

- `final_report.md` — one-page summary: outcome, final posteriors with 95% credible intervals, joint success/failure probabilities, PPoS/PPoF history, total N, total cost.
- `confusion_matrix.csv` — full classifier-vs-registry contingency table.
- `disagreements.csv` — every trial where classifier ≠ registry, with classifier reasoning, abstract excerpt (≤200 chars), and registry's source fields.
- Append a final entry to `worklog/WORK_LOG.md` with the outcome and SHA hashes of all output files.

Commit everything to git, including the raw `results.csv`, `posteriors_by_batch.csv`, `final_report.md`, `confusion_matrix.csv`, `disagreements.csv`. The audit trail is the deliverable, not a positive result.

## Out of scope for this session

- Author-level ratio aggregation (future study).
- Generalization to non-RCTs (future study).
- Spin-vs-extraction decomposition (future study).

If you find yourself drifting toward those, stop and re-read the prereg's "What this study cannot falsify" section.

## Acknowledge before starting

Reply with the SHA-256 of `PREREGISTRATION.md` (compute it from the file on disk). That confirms you've read the spec and locked your interpretation to the committed version.
