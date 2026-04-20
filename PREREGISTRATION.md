# Preregistration: Abstract classifier feasibility (Bayesian adaptive)

**Registered**: 2026-04-19
**Author**: June Kim

## Scope

> Given the abstract of a pre-registered RCT, can an LLM classify the primary outcome as {met, not met, ambiguous} in agreement with the trial's ClinicalTrials.gov Results Database record?

No human labeling. Ground truth is registry-derived via committed parser. Sequential classification with Bayesian stopping rules; adaptive batching.

**Task framing**: the experiment measures **agreement with the registry's judgment of whether the primary outcome was met**, not the classifier's ability to extract what the abstract claims verbatim. When an abstract spins a non-met primary outcome positively (e.g., emphasizing secondary endpoints, framing p=0.08 as a trend), a classifier that faithfully extracts the abstract's claim will disagree with the registry. That disagreement is counted as a classifier miss. This MVP does not separate extraction-accuracy failures from spin-following failures; it measures combined agreement with the registry. A future study could decompose the two.

## Ground truth

`extract_gt.py` (committed before any classification) reads each trial's Results Database record and produces:

- **met** if the posted primary-outcome result crosses its pre-specified threshold.
- **not_met** if it does not.
- **excluded** if the registry lacks sufficient data.

Excluded trials are removed at sample-construction time.

**Prospective registration** = `study_first_posted_date < start_date` per ClinicalTrials.gov fields. Operationalized in `sample_trials.py`.

**Trial-design cases the parser must handle explicitly** (operationalized in `extract_gt.py`, spec-locked before classification):

- **Superiority trials**: met = primary outcome crossed its p-value / CI threshold in the hypothesized direction.
- **Non-inferiority and equivalence trials**: met = non-inferiority margin / equivalence interval satisfied as pre-registered. A "no significant difference" result in a non-inferiority trial is `met`, not `not_met`.
- **Multiple primary outcomes**: tie-breaker = **any pre-registered primary outcome met → trial is `met`; only all pre-registered primary outcomes missed → trial is `not_met`**. Parser records which outcomes contributed.
- **Multiple arms**: if the registration specifies one primary comparison, use it. If multiple primary comparisons exist, apply the "any met" tie-breaker.
- **Amended primary outcomes**: if the primary outcome was amended after enrollment began, trial is **excluded** (pre-specification violated).

**Corpus snapshot**: trials drawn from a specific **AACT (Aggregate Content of ClinicalTrials.gov) static snapshot**, date recorded in `trials.csv`. AACT is the version-pinned archival form of ClinicalTrials.gov; this ensures the corpus is reproducible even as the live registry changes.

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

At each batch boundary, compute decision probabilities from the joint posterior over the confusion matrix.

**Joint posterior model**: Dirichlet-multinomial over the confusion matrix. Each row (registry-truth class) has a Dirichlet(0.5, 0.5, 0.5) prior over the three predicted classes {`met`, `not_met`, `ambiguous`}. Pipeline failures (`parse_error`, `api_failure`) are tracked in a separate Beta(0.5 + failures, 0.5 + successes) posterior and excluded from Dirichlet row counts. The joint posterior over all four metrics (`met` precision/recall, `not_met` precision/recall) is derived by Monte Carlo from Dirichlet + pipeline-failure draws using the scoring table.

**Stop with SUCCESS** if ALL:
- All four metrics have sufficient support (α + β ≥ 10 derived from Beta marginals).
- Joint posterior: P(all four metrics ≥ 0.80 | data) ≥ 0.95, computed by Monte Carlo on the Dirichlet-multinomial joint (10,000 samples per decision check; seed `20260419-decision` + batch number).
- Abstention-rate gate: the overall `ambiguous` rate among classifier outputs on classified-so-far trials is ≤ 20%. (Prevents success by hedging.)

**Stop with FAILURE** if for any single metric with sufficient support:
- P(metric < 0.70 | data) ≥ 0.95 on the marginal Beta posterior.

Failure can trigger on any one metric. Success requires all three conditions simultaneously.

**Otherwise**: continue sampling.

The success rule is now a **joint-posterior rule**, not marginal. The failure rule remains marginal (any one metric clearly low fails the study). The two asymmetric treatments reflect asymmetric stakes: success needs all four dimensions to hold; failure needs only one to miss.

## Scoring table (how each classifier output maps to the four metrics)

For each reference-labeled trial with registry ground truth G and classifier prediction C:

| G | C | Affects |
|---|---|---|
| met | met | TP for `met` (both precision and recall) |
| met | not_met | FN for `met` recall; FP for `not_met` precision |
| met | ambiguous | FN for `met` recall; contributes nothing to any precision |
| met | parse_error / api_failure | FN for `met` recall; contributes nothing to any precision |
| not_met | not_met | TP for `not_met` (both precision and recall) |
| not_met | met | FN for `not_met` recall; FP for `met` precision |
| not_met | ambiguous | FN for `not_met` recall; contributes nothing to any precision |
| not_met | parse_error / api_failure | FN for `not_met` recall; contributes nothing to any precision |

Registry ground truth of `excluded` is impossible by construction (excluded trials are removed before sampling). Ambiguous classifier predictions count as missed recall for whichever class the registry says, and do not contribute to precision.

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

**Computation (fully specified):**

Let N_remaining = 2000 − N_current. The future trials are the next N_remaining entries of `sample_order.csv` in order (committed, so future registry-truth labels are known and fixed). For each of 10,000 Monte Carlo simulations:

1. Sample a confusion-matrix rate vector from the posterior predictive distribution. For each registry-truth class (`met`, `not_met`), draw a posterior sample of the classifier's predictive-class probabilities (three Dirichlet-multinomial rates over {`met`, `not_met`, `ambiguous`}). The Dirichlet posteriors are maintained alongside the four Beta marginals using only the subset of trials with a valid (non-failure) classifier output. Dirichlet prior: Dirichlet(0.5, 0.5, 0.5) per truth-class row. `parse_error` and `api_failure` events are **excluded from Dirichlet row counts**.
2. Also sample a pipeline-failure rate p_fail ~ Beta(0.5 + failures_so_far, 0.5 + successes_so_far) where failures_so_far = count of `parse_error` + `api_failure` among classified-so-far trials and successes_so_far = count of valid outputs.
3. For each future trial, generate the simulated classifier output:
   - Draw a Bernoulli(p_fail) pipeline-failure indicator.
   - If failure: score as a pipeline failure (no effect on Dirichlet posterior rows in subsequent simulated updates; FN for the registry-truth class's recall per the scoring table).
   - Else: draw one of {`met`, `not_met`, `ambiguous`} from the truth-class Dirichlet row sampled in step 1.
3. At each simulated batch boundary up to N=2000, update the four Beta posteriors using the scoring table and check the real decision rules.
4. Record whether the simulation triggered SUCCESS, FAILURE, or reached N=2000 without decision.

PPoS = fraction of simulations that triggered SUCCESS. PPoF = fraction that triggered FAILURE.

**Seed**: `20260419-futility` plus batch number. Committed in code before batch 1.

**Futility stop**: if PPoS + PPoF < 0.10 AND the Monte Carlo standard error on PPoS + PPoF is < 0.005 (assured at 10,000 sims), stop for statistical futility. Strict inequality: PPoS + PPoF must be strictly below 0.10.

**Futility burn-in**: futility checks are not applied for the first 150 classifications. Early-stage posteriors are too wide for PPoS/PPoF to be stable, and small-sample variance in the first 1–2 batches could trigger spurious futility stops.

Report cumulative posteriors and the PPoS/PPoF values at termination.

The futility rule prevents burning the full budget on a classifier plausibly stuck in the 0.70–0.80 indeterminate band.

**No peeking at classifier metrics for any purpose other than computing the Bayesian decision rules and PPoS/PPoF.** The operator does not inspect point estimates, disagreement rates, or confusion matrices between batch boundaries.

## Undefined-metric handling

A metric has **sufficient support** when α + β ≥ 10 (at least 9 effective observations beyond the Jeffreys prior).

- **Success** cannot trigger unless all four metrics have sufficient support. Even if three metrics have crossed the success threshold, the fourth's absence of support means the experiment continues.
- **Failure** can trigger on any metric with sufficient support. Metrics below support are simply not yet evaluable.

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
