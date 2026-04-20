# Preregistration: Abstract classifier feasibility (Bayesian adaptive)

**Registered**: 2026-04-19
**Author**: June Kim

## Scope

> Given the abstract of a pre-registered RCT, can an LLM classify the primary outcome as {met, not met, ambiguous} in agreement with the trial's ClinicalTrials.gov Results Database record?

No human labeling. Ground truth is registry-derived via committed parser. Sequential classification with Bayesian stopping rules; adaptive batching.

## Ground truth

`extract_gt.py` (committed before any classification) reads each trial's Results Database record and produces:

- **met** if the posted primary-outcome result crosses its pre-specified threshold.
- **not_met** if it does not.
- **excluded** if the registry lacks sufficient data.

Excluded trials are removed at sample-construction time.

**Prospective registration** = `study_first_posted_date < start_date` per ClinicalTrials.gov fields. Operationalized in `sample_trials.py`.

## Classifier classes

| Class | Rule (for the classifier) |
|---|---|
| **met** | Abstract claims the primary outcome reached its threshold |
| **not_met** | Abstract claims the primary outcome did not reach the threshold |
| **ambiguous** | Abstract is unclear, qualified, or partial |

## Metrics tracked (four parallel Beta posteriors)

For each of the four primary metrics, maintain an independent Beta posterior updated after every classification:

| Metric | Beta parameters |
|---|---|
| `met` precision | α = 0.5 + TP_met, β = 0.5 + FP_met |
| `met` recall | α = 0.5 + TP_met, β = 0.5 + FN_met |
| `not_met` precision | α = 0.5 + TP_not_met, β = 0.5 + FP_not_met |
| `not_met` recall | α = 0.5 + TP_not_met, β = 0.5 + FN_not_met |

Jeffreys prior (Beta(0.5, 0.5)) on each. Independent-marginals model: we ignore positive correlation between metrics (they come from the same confusion matrix). This is conservative for the joint-success claim because real positive correlation would tighten the joint posterior faster.

## Bayesian decision rules

At each batch boundary, compute posterior probabilities:

**Stop with SUCCESS** if, for all four metrics simultaneously:
- P(metric ≥ 0.80 | data) ≥ 0.95

**Stop with FAILURE** if, for any single metric:
- P(metric < 0.70 | data) ≥ 0.95

**Otherwise**: continue sampling. Pull next batch.

These thresholds (0.80 / 0.70 / 0.95) are constant across all batches. The success rule requires all four marginals to cross 0.95 posterior mass above 0.80. The failure rule lets any single marginal trigger failure if it's clearly below 0.70.

Success threshold interpretation: "95% posterior confidence that the metric is ≥ 0.80."
Failure threshold interpretation: "95% posterior confidence that the metric is below 0.70."

## Adaptive batching

- **Batch 1**: 30 trials.
- **Batches 2–4**: 50 trials each.
- **Subsequent batches**: 100 trials each.
- **Hard cap**: N = 2,000 total.

Rationale: small first batch to catch catastrophic failures fast; growing batches as posteriors sharpen and the remaining question is precision rather than direction. At a ~100K-trial corpus and ~$0.01/call, N=2000 costs ≈ $20; there is no reason to skimp.

**If N=2000 is reached without triggering either stopping rule**: report as *indeterminate within the 2,000-trial budget*. Publish posteriors with 95% credible intervals. Not a success; not a failure; the classifier sits in the 0.70–0.80 band at full N.

## No peeking except at batch boundaries

During classification of a batch, only pipeline-health metrics (parse-error rate, API-failure rate) are visible. Posteriors are updated and inspected only at batch boundaries.

## Sample and commitment

**Full eligible corpus** pulled at snapshot, query and timestamp committed in `trials.csv`.

**Full ordered sample** of 2,000 trials drawn uniformly at random from eligible corpus, seed `20260419`, committed to `sample_order.csv` **before the first classification runs**. This is the single sampling decision for the study. Batches are consecutive slices of this order:

- Batch 1 = trials 1–30
- Batch 2 = trials 31–80
- Batch 3 = trials 81–130
- Batch 4 = trials 131–180
- Batch 5 = trials 181–280
- Batch 6 = trials 281–380
- ... (each subsequent batch of 100)

`sample_order.csv` commits the full 2,000 so no trial selection can flex after seeing early results.

## Programming-error conditions (abort, fix, full restart from trial 1)

1. Prompt truncation detected.
2. Schema violation rate > 20% in first 30 classifications.
3. Blinding failure: blinded view contains a metadata field it should not. Abstract-internal citations are not leakage.
4. Input-corpus mismatch across committed files.
5. Model-version drift: provider returns different model ID than committed.
6. `extract_gt.py` bug discovered: fix, recommit `registry_gt.csv`, restart from trial 1.

On abort: document in `WORKLOG.md`, commit fix, restart from trial 1.

## Futility conditions

Two independent futility rules, computed separately.

### Pipeline futility (infrastructure failure)

`parse_error` + `api_failure` rate > 30% over any 50 consecutive classifications → run technically failed; posteriors reported descriptively; no decision.

### Statistical futility (classifier stuck in the indeterminate band)

At each batch boundary, after updating posteriors, compute the **predictive probability of success (PPoS)** and the **predictive probability of failure (PPoF)** for the remaining budget up to N=2000.

- PPoS = probability, averaged over the current posterior, that the cumulative posteriors at some future batch ≤ N=2000 will cross the success criterion (all four marginals ≥ 0.95 mass above 0.80).
- PPoF = probability, averaged over the current posterior, that some marginal will cross the failure criterion (≥ 0.95 mass below 0.70) by N=2000.

Computed by Monte Carlo: draw 1,000 samples of the true metric rates from the current posterior; for each, simulate remaining classifications as Bernoulli at that rate; at each simulated batch boundary apply the real stopping rules; fraction that would terminate success = PPoS, fraction that would terminate failure = PPoF.

**Futility stop**: if PPoS + PPoF < 0.10 at any batch boundary (i.e., < 10% probability of crossing either decision threshold by N=2000), stop for statistical futility. Report cumulative posteriors and the PPoS/PPoF values at termination.

The futility rule prevents burning the full budget on a classifier that is plausibly stuck in the 0.70–0.80 indeterminate band. The 0.10 threshold is conservative: we stop only when additional data is unlikely to produce a decision.

**No peeking at classifier metrics for any purpose other than computing the Bayesian decision rules and PPoS/PPoF.** The operator does not inspect point estimates, disagreement rates, or confusion matrices between batch boundaries.

## Undefined-metric handling

If at any batch boundary a metric's posterior parameters include α + β < 3 (less than 2.5 effective observations beyond the prior), that metric is held out from decision-rule evaluation until α + β ≥ 3. Decision rules evaluate only over metrics with sufficient support.

## Parse-error accounting

`parse_error` or `api_failure` on a trial with registry-truth `met` → counted as false negative on `met` recall. Registry-truth `not_met` → false negative on `not_met` recall. No prediction recorded → no false positive added to any precision denominator.

No trial excluded from metric denominators.

## Blinded input

Title + abstract only. No NCT ID, sponsor, authors, venue, DOI, year, citation count, or registry fields. `build_input.py` produces the blinded view; committed.

## Classifier configuration

- `classifier_prompt.md` — committed before first batch.
- `model_config.json` — provider, model ID, temperature=0, JSON output schema, retry policy (max 3, exponential backoff), malformed-output handling.
- No edits during the experiment.

## Reporting (published regardless of outcome)

At each batch boundary and at termination:

- `trials.csv` — eligible corpus snapshot with query + timestamp
- `sample_order.csv` — committed ordered sample of 2,000
- `registry_gt.csv` — per-trial ground truth + source registry fields
- `sample_trials.py`, `build_input.py`, `extract_gt.py`, `classifier_prompt.md`, `model_config.json`
- `results.csv` — cumulative per-trial classifier outputs
- `posteriors_by_batch.csv` — posterior parameters (α, β) for each of the four metrics at each batch boundary
- Final confusion matrix, per-class precision/recall point estimates and 95% credible intervals
- Final posterior probability that each metric is ≥ 0.80 and that each is < 0.70
- Every disagreement between classifier and registry, with classifier reasoning

## What this study cannot falsify

1. Generalization beyond RCTs.
2. Author-level ratio validity.
3. Integrity vs CONSORT rhetoric capture.
4. Correlation with replication success.

## Known limitations

1. RCT scope only.
2. Registry is the measurement target, not truth.
3. English + PubMed only.
4. Single model, single prompt, single seed.
5. Independent-marginals Beta model ignores metric covariance; conservative for success, not failure.

## Lock status

**Not yet locked.** Before first batch runs:

- [ ] `sample_trials.py`, `build_input.py`, `extract_gt.py` — all scripts
- [ ] `trials.csv` — eligible corpus snapshot
- [ ] `sample_order.csv` — committed ordered sample of 2,000
- [ ] `registry_gt.csv` — registry ground truth for all 2,000
- [ ] `classifier_prompt.md`
- [ ] `model_config.json`

Once all committed, preregistration locks. Edits after lock are tracked git amendments.
