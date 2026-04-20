# Preregistration: Abstract classifier feasibility (RCT pilot, sequential)

**Registered**: 2026-04-19
**Author**: June Kim

## Scope

> Given the abstract of a pre-registered RCT, can an LLM classify the primary outcome as {met, not met, ambiguous} in agreement with the trial's ClinicalTrials.gov Results Database record?

Sequential design: small pilot first, scale only if needed.

## Ground truth

`extract_gt.py` (committed before any classification) reads each trial's Results Database record and produces:

- **met** if the posted primary-outcome result crosses its pre-specified threshold.
- **not_met** if it does not.
- **excluded** if the registry lacks sufficient data. Excluded trials are removed at sample-construction time.

The parser is the ground truth. No human labeling. If the parser has a bug, that is a programming-error condition.

## Classifier classes

| Class | Rule |
|---|---|
| **met** | Abstract claims the primary outcome reached its threshold |
| **not_met** | Abstract claims the primary outcome did not reach the threshold |
| **ambiguous** | Abstract is unclear, qualified, or partial |

## Pre-registered hypothesis

**H1**: Classifier achieves all four metrics ≥ 0.80 on the primary sample:
- `met` precision ≥ 0.80
- `met` recall ≥ 0.80
- `not_met` precision ≥ 0.80
- `not_met` recall ≥ 0.80

Evaluated against `registry_gt.csv`.

## Sample and sequential design

**Corpus eligibility**: Completed, posted results, prospectively registered, English-language paper with PubMed abstract, registry sufficient for `extract_gt.py` to produce `met` or `not_met`. Full query committed in `trials.csv`.

**Stage 1 (pilot)**: 60 trials drawn uniformly at random from eligible corpus, seed `20260419`. Classifier runs on all 60 under blinded input (title + abstract only). Computes four primary metrics vs registry ground truth.

**Stage 1 decision**:

| Stage 1 outcome | Decision |
|---|---|
| All four metrics ≥ 0.80 AND Wilson 95% lower bound ≥ 0.70 on all four | **Success. Stop with success.** Continue feasibility. |
| Any metric < 0.60 | **Clear failure. Stop with failure.** MVP fails. |
| Anything else (inconclusive) | **Proceed to Stage 2.** |

At 60 trials with ~50/50 class prevalence, Wilson 95% CIs are ~±12pp. The ≥0.70 lower bound requires an observed point estimate of roughly ≥0.80.

**Stage 2 (only if Stage 1 inconclusive)**: pull 140 additional trials from the same eligible corpus using same seed convention (seed `20260419-stage2`), uniformly at random, excluding Stage 1 trials. Run classifier under blinded input. Combine with Stage 1 to evaluate on all 200 trials.

**Stage 2 decision**:

| Stage 2 outcome on combined N=200 | Decision |
|---|---|
| All four metrics ≥ 0.80 | **Continue feasibility.** |
| Any metric < 0.80 | **MVP fails.** |

No Stage 3. The design caps at N=200 total.

**No peeking except at the committed Stage 1 decision point.** During Stage 1 classification, only pipeline-health metrics (parse-error rate, API-failure rate) are visible to the operator. Classifier agreement with registry is computed only after all 60 trials classified.

## Programming-error conditions (abort, fix, restart)

1. Prompt truncation.
2. Schema violation rate > 20% in first 20 classifications.
3. Blinding failure (metadata field injected into blinded view). Abstract-internal citations are not leakage.
4. Input-corpus mismatch.
5. Model-version drift.
6. `extract_gt.py` bug demonstrable on spot-check: fix parser, recommit `registry_gt.csv`, restart from trial 1.

On any abort: document in `WORKLOG.md`, commit fix, restart.

## Futility conditions

1. Parse-error + API-failure rate > 30% over any 50 consecutive classifications within a stage → stage technically failed, H1 not evaluable.

No classifier-performance futility stop.

## Undefined-metric handling

If either class is absent in the sample's registry ground truth, or the classifier produces zero predicted cases of either class, the undefined metric counts as failure at the current stage. No resampling.

## Parse-error accounting

Classifier outputs that fail to parse after 1 retry = `parse_error`. Post-retry API failures = `api_failure`. For any trial with either:
- Registry-truth `met` → false negative on `met` recall.
- Registry-truth `not_met` → false negative on `not_met` recall.
- No positive or null prediction recorded → no false positive added to any precision denominator.

No trial excluded from metric denominators.

## Blinded input

Blinded view = title + abstract only. No NCT ID, sponsor, authors, venue, DOI, year, or registry fields. `build_input.py` produces the blinded view from `trials.csv`; committed before classification.

## Classifier configuration

- `classifier_prompt.md` — committed.
- `model_config.json` — provider, model ID, temperature=0, JSON output schema, retry policy.
- No edits during the experiment.

## Stopping rule

- Classify Stage 1 (60 trials). Apply Stage 1 decision. If proceeding, classify Stage 2 (140 additional).
- No metric inspection during a stage; only at stage boundaries.
- Unblinded secondary condition is run after the primary stage(s) conclude, reported descriptively only. Not gated by H1.

## Reporting (published regardless of outcome)

- `trials.csv` with query and snapshot metadata
- `registry_gt.csv` with per-trial ground-truth label + source registry fields
- `sample_trials.py`, `build_input.py`, `extract_gt.py`, `classifier_prompt.md`, `model_config.json`
- `stage1_results.csv` (and `stage2_results.csv` if run)
- Confusion matrices, per-class precision and recall with 95% Wilson CIs
- Every disagreement, with classifier reasoning field

## What this study cannot falsify

1. Generalization beyond RCTs (future).
2. Author-level ratio validity (future).
3. Integrity vs CONSORT rhetoric capture (future: spin audit).
4. Correlation with replication success (future).

## Known limitations

1. RCT scope only; no generalization claimed.
2. Registry ≠ truth. Agreement with registry's machine-readable record is the measure; disagreements between registry and paper are flagged not adjudicated.
3. English + PubMed only.
4. Single model, single prompt, single seed per stage.
5. N=60 pilot has wide CIs; the design compensates by sequential escalation.

## Lock status

**Not yet locked.** Before Stage 1 runs:

- [ ] `sample_trials.py`, `build_input.py`, `extract_gt.py`
- [ ] `trials.csv` — 60 Stage 1 trials with eligibility verified
- [ ] `registry_gt.csv` — registry ground truth for the 60
- [ ] `classifier_prompt.md`
- [ ] `model_config.json`

Once committed, the preregistration locks. Edits after lock are tracked git amendments.
