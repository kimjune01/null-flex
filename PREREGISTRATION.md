# Preregistration: Abstract classifier feasibility (Bayesian adaptive)

**Registered**: 2026-04-19
**Author**: June Kim

## Scope

> Given the abstract of a pre-registered RCT, can an LLM classify the primary outcome as {met, not met, ambiguous} in agreement with the trial's ClinicalTrials.gov Results Database record?

No human labeling. Ground truth is registry-derived via committed parser. Sequential classification with Bayesian stopping; adaptive batching.

**Task framing**: the target is agreement with the registry's judgment of whether the primary outcome was met, not faithful extraction of the abstract's rhetoric. A classifier that faithfully repeats abstract spin (Boutron-style positive framing of a non-significant primary) is counted as wrong. This MVP does not separate extraction failures from spin-following; it measures combined agreement.

## Ground truth

`extract_gt.py` reads each trial's Results Database record and labels:
- **met** — posted primary outcome crosses its pre-specified threshold.
- **not_met** — does not.
- **excluded** — registry lacks sufficient data; removed at sample-construction time.

Operationalized before classification:

- **Prospective registration**: `study_first_posted_date < start_date`.
- **Superiority trials**: met = primary crosses p-value/CI threshold in the hypothesized direction.
- **Non-inferiority / equivalence trials**: met = non-inferiority margin or equivalence interval satisfied. A "no significant difference" outcome in a non-inferiority trial is `met`, not `not_met`.
- **Multiple primary outcomes**: any primary met → trial is `met`; only if all primary outcomes miss is trial `not_met`.
- **Multiple arms**: use the registration's primary comparison; fall back to any-met if several primary comparisons exist.
- **Amended primary outcomes**: trial `excluded` (pre-specification violated).

**Corpus snapshot**: trials pulled from the ClinicalTrials.gov API v2 with a specific date-stamped query; the raw JSON responses are cached to `trials_raw.jsonl` before any classification runs. The cache is the snapshot: subsequent runs read from the cache, not the live API, so the corpus is reproducible even as the registry changes. `snapshot.json` records the fetch timestamp and query.

## Classifier classes

| Class | Rule (for the classifier) |
|---|---|
| **met** | Abstract claims the primary outcome reached its threshold |
| **not_met** | Abstract claims it did not |
| **ambiguous** | Abstract is unclear, qualified, or partial |

## Scoring (how classifier outputs map to metrics)

For each trial with registry ground truth G and classifier prediction C:

| G | C | Effect on the four metrics |
|---|---|---|
| met | met | TP for `met` (precision + recall) |
| met | not_met | FN for `met` recall; FP for `not_met` precision |
| met | ambiguous / parse_error / api_failure | FN for `met` recall; no precision effect |
| not_met | not_met | TP for `not_met` (precision + recall) |
| not_met | met | FN for `not_met` recall; FP for `met` precision |
| not_met | ambiguous / parse_error / api_failure | FN for `not_met` recall; no precision effect |

`excluded` ground truth is impossible by construction. Ambiguous and pipeline-failure outputs hurt recall of whichever class the registry names, and do not contribute to precision of either predicted class.

## Posteriors

**Marginal Beta posteriors** (for monitoring and failure decisions), one per primary metric:

| Metric | Beta |
|---|---|
| `met` precision | Beta(0.5 + TP_met, 0.5 + FP_met) |
| `met` recall | Beta(0.5 + TP_met, 0.5 + FN_met) |
| `not_met` precision | Beta(0.5 + TP_not_met, 0.5 + FP_not_met) |
| `not_met` recall | Beta(0.5 + TP_not_met, 0.5 + FN_not_met) |

**Joint Dirichlet-multinomial** (for success decisions and PPoS): for each registry-truth class (`met`, `not_met`), Dirichlet(0.5, 0.5, 0.5) prior over predicted classes {`met`, `not_met`, `ambiguous`}. Updated only on trials with valid (non-failure) classifier outputs.

**Pipeline-failure rate**: Beta(0.5 + failures, 0.5 + successes) where failures = count of `parse_error` + `api_failure` and successes = count of valid outputs.

## Decision rules

At each batch boundary, compute posteriors and check:

**Stop with SUCCESS** if all of:
1. Each of the four metrics has sufficient support: α + β ≥ 10 on its Beta marginal.
2. Joint posterior P(all four metrics ≥ 0.80 | data) ≥ 0.95, computed by Monte Carlo on the Dirichlet + pipeline-failure posteriors (10,000 samples, seed `20260419-decision` + batch number).
3. Overall `ambiguous` rate among classifier outputs ≤ 20%. (Prevents hedging.)

**Stop with FAILURE** if any metric with sufficient support has P(metric < 0.70 | data) ≥ 0.95 on its Beta marginal.

**Otherwise** continue sampling.

Success requires all three conditions simultaneously. Failure can trigger on any one marginal.

## Adaptive batching

- Batch 1: 30 trials.
- Batches 2–4: 50 trials each.
- Subsequent batches: 100 trials each.
- Hard cap: N = 2,000.

Rationale: small first batch catches catastrophic failures fast; batches grow as posteriors sharpen and the remaining question is precision rather than direction. N=2000 costs ≈ $20 at $0.01/call on a ~100K-trial corpus.

If N=2,000 is reached without success or failure, report as *indeterminate within the 2,000-trial budget*.

## Sample commitment

- **Full eligible corpus** drawn from the same ClinicalTrials.gov API v2 snapshot specified in the Corpus snapshot section above (`trials_raw.jsonl` + `snapshot.json`, filtered to eligible trials via `sample_trials.py` and then `filter_abstracts.py`). The CT.gov snapshot of 2026-04-20 yielded 39,595 completed randomized trials with results, of which 1,991 passed CT.gov-side eligibility and 1,938 additionally had a PubMed abstract retrievable via E-utilities. Final corpus = 1,938.
- **Eligibility extended pre-lock to include retrievable PubMed abstract.** `sample_trials.py` originally verified a PMID reference existed; some PMIDs have no abstract in PubMed. A trial without an abstract cannot be classified from a blinded view, so we added `filter_abstracts.py` to drop those NCTs before `sample_order.csv` is finalized. Dropped NCTs are logged in `dropped_no_abstract.csv`. 53 trials dropped at this step.
- **Full ordered sample** of up to 2,000 trials drawn uniformly at random from the 1,938 eligible, seed `20260419`, committed to `sample_order.csv` **before the first classification runs**. With N=1,938 < 2,000, the entire corpus is included; the adaptive hard cap is effectively N=1,938. Batches are consecutive slices. `sample_order.csv` commits every eligible NCT so no trial can be added or reordered after seeing early results.

## Blinded input

`build_input.py` produces the blinded view: title + abstract only. No NCT ID, sponsor, authors, venue, DOI, year, citation count, or registry fields.

## Classifier configuration

`classifier_prompt.md` and `model_config.json` (provider, model ID, temperature = 0, JSON output schema, max-3 retry with exponential backoff) committed before Batch 1. No edits during the experiment.

## No peeking

During classification, only pipeline-health metrics (parse-error rate, API-failure rate) are visible. Point estimates, disagreements, and confusion matrices are inspected only at batch boundaries, and only for the Bayesian decision and PPoS/PPoF computations.

## Programming-error recovery

**Governing principle: data is sacred; code is not.** Raw classifier outputs, once produced under a locked prompt and model config, are immutable audit records. Scoring code, parsing code, and ground-truth parser code are all replaceable. A bug in code that only touches interpretation of the raw data can be fixed in-flight without discarding the classifier run. A bug in code that changed what the classifier saw or how it was configured cannot be fixed without a full restart, because the raw data itself is contaminated.

Programming errors are classified by which side of this line they fall on.

**Classifier-behavior errors (full restart from trial 1):** the fix changes what the model saw or how it was configured, so prior outputs are invalid.

1. Prompt truncation detected — model received a different prompt than committed.
2. Blinding failure: blinded view contained a metadata field it should not. Abstract-internal citations ("Smith et al. 2023...") are not leakage.
3. Model-version drift: provider returned different model ID than `model_config.json`.
4. Input-corpus mismatch upstream of classification (e.g., `build_input.py` produced wrong abstracts for some NCT IDs).

For these: stop, fix, commit the fix (and a description of the bug in `WORKLOG.md`), restart classification from trial 1. Prior classifier outputs are discarded, not mixed into the final result.

**Scoring-only errors (fix in place, re-score, do not re-classify):** the fix changes how outputs are interpreted but does not change what the model produced. Re-calling the LLM would waste budget and risk introducing nondeterminism.

1. Schema violation rate > 20% from a parsing bug in how classifier outputs are decoded — re-parse raw outputs with the fixed parser; cached raw responses are the input.
2. `extract_gt.py` bug discovered — re-run `extract_gt.py` on cached registry data, recompute `registry_gt.csv`, re-score all existing classifier outputs against the new ground truth.
3. Scoring-table implementation bug in metric updates — re-compute posteriors from the existing classifier outputs and corrected `registry_gt.csv`.
4. Bug in PPoS/PPoF simulation code — re-run futility computation on existing posteriors.

For these: stop, fix, commit the fix with a description of the bug and the before/after impact on any already-computed posteriors, re-score, resume classification from where it stopped.

**Raw cache is the audit trail.** Classifier outputs are saved across three append-only files before any scoring:

- `results.csv` — one row per trial containing the final accepted classification (or parse_error / api_failure) and its raw response.
- `response_attempts.jsonl` — one line per API attempt, including parse-retry rejects and API-exception attempts that were superseded. Preserves every raw response the provider returned, not just the final one.
- `drift_quarantine.jsonl` — any API response whose `model` field differed from the committed `model_config.json`, persisted before the run aborts.

Re-scoring reads from `results.csv`. If any of the three files is corrupted (should not happen under normal operation), treat as a classifier-behavior error and restart.

**No mid-flight edits to the classifier prompt or model config.** Fixes to `classifier_prompt.md` or `model_config.json` always require a full restart. The prompt and config are the inputs to the classifier; changing them mid-run changes the classifier.

Document each recovery in `WORKLOG.md` with: the bug description, error class (classifier-behavior or scoring-only), commit SHA of the fix, and the before/after posterior state if scoring-only.

## Pipeline futility

`parse_error` + `api_failure` rate > 30% over any 50 consecutive classifications → run technically failed; posteriors reported descriptively; no decision.

## Statistical futility (PPoS/PPoF)

At each batch boundary after N ≥ 150, compute the **predictive probability of success (PPoS)** and **failure (PPoF)** for the remaining budget up to N=2,000.

Computation: let N_remaining = 2,000 − N_current. The future trials are the next N_remaining entries of `sample_order.csv` in order (registry-truth labels known and fixed). For each of 10,000 Monte Carlo simulations (seed `20260419-futility` + batch number):

1. Sample from current Dirichlet rows (one per registry-truth class) and from the pipeline-failure Beta.
2. For each future trial:
   - Draw a Bernoulli(p_fail) pipeline-failure indicator.
   - If failure: score as a pipeline failure (FN for the registry-truth class's recall; no Dirichlet update).
   - Else: draw the predicted class from the truth-class Dirichlet row.
3. Simulate through future batch boundaries, applying the real decision rules at each.
4. Record whether the simulation triggered SUCCESS, FAILURE, or reached N=2,000 without decision.

PPoS and PPoF are the fractions triggering SUCCESS and FAILURE respectively.

**Futility stop** if PPoS + PPoF < 0.10 (strict inequality). Monte Carlo standard error at 10,000 outer samples is ≤ 0.005, below the 0.10 threshold by a wide margin.

**Inner Monte Carlo sample count for re-applied decision rules inside each outer simulation**: 1,000 samples per marginal Beta check and per joint Dirichlet check. Rationale: inner MC at 10,000 as used for real boundary decisions would require ~6×10⁹ Beta draws per futility check in stdlib Python (roughly 10+ hours); 1,000 samples gives standard error ≤ 0.016 on a single 0.95 boundary probability estimate, which is vanishingly small relative to the 0.10 PPoS+PPoF stop threshold after averaging over 10,000 outer simulations. The inner MC is a second-order noise source for the reported PPoS/PPoF and does not enter the real boundary decision.

Burn-in: no futility checks before N = 150.

## Reporting (published regardless of outcome)

At each batch boundary and at termination:

- `trials.csv`, `sample_order.csv`, `registry_gt.csv`
- All scripts and configs: `sample_trials.py`, `build_input.py`, `extract_gt.py`, `classifier_prompt.md`, `model_config.json`
- `results.csv` — cumulative per-trial classifier outputs with reasoning
- `response_attempts.jsonl` — every raw API response observed, including parse-retry rejects and API-exception attempts
- `drift_quarantine.jsonl` — any model-version-drift responses captured before abort (empty file if no drift occurred)
- `posteriors_by_batch.csv` — Beta and Dirichlet parameters at each boundary
- Final confusion matrix, per-class precision and recall with 95% credible intervals, and marginal posterior probabilities against 0.80 and 0.70
- Every disagreement between classifier and registry

## What this study cannot falsify

1. Generalization beyond RCTs.
2. Author-level ratio validity.
3. Integrity vs CONSORT rhetoric capture.
4. Correlation with replication success.

## Known limitations

1. RCT scope only.
2. Registry is the measurement target, not truth.
3. English + PubMed only (language not yet filtered via PubMed metadata; relies on PubMed's default English-bias).
4. Single model, single prompt, single seed.
5. **`extract_gt.py` does not yet detect primary-outcome amendments via the change-history API**; relies on the registration-vs-start date check as a proxy for prospective registration, which is weaker.
6. **Non-inferiority / equivalence logic in `extract_gt.py` uses a directional-heuristic approximation** (bigger-is-better for NI; CI-within-margin for equivalence). Complex effect scales (ratios, transformed effects, smaller-is-better outcomes) may be mislabeled. Trials where the parser cannot determine direction fall through to `excluded`.
7. **Multiple analyses per outcome**: the parser takes `analyses[0]` as the primary analysis. CT.gov convention puts the primary there, but this is not enforced.
8. **P-value parsing**: only plain floats are parsed. Strings like `<0.001` or `NS` fall through to exclusion. The parser uses strict `<` against threshold; `p = 0.05` exactly is `not_met`.

## Checklist trace (from /prereg-audit)

Each question from the 20-question audit is answered or explicitly skipped.

| # | Source | Answer |
|---|---|---|
| 1 | Bacon (systematic) | Uniform random from committed `sample_order.csv`. |
| 2 | Bacon (fixed procedure) | All scripts and configs committed before classification. |
| 3 | Descartes (assumptions that would invalidate) | Assumes (a) CT.gov registry outcome records reflect what the trial found; (b) PubMed abstracts correspond to the registered trial; (c) temperature=0 is sufficiently deterministic on Anthropic's side. Falsifying any invalidates agreement as a meaningful metric. |
| 4 | Hume (mechanism) | Correlation between classifier output and registry label. No causal claim. |
| 5 | Hume (generalization) | Does not generalize beyond pre-registered RCTs with posted results; stated in Known Limitations. |
| 6 | Mill (one thing at a time) | N/A: this is a classifier-evaluation study, not a treatment comparison. |
| 7 | Mill (control) | N/A: no control arm. |
| 8 | Chamberlin (competing explanations) | Agreement can reflect (a) accurate extraction, (b) classifier repeating abstract spin that happens to align with registry, (c) LLM using world-knowledge priors to guess registry outcome from trial topic. (c) is partly controlled by blinding; (a) vs (b) is not separated in this MVP. |
| 9 | Fisher (randomization) | Sampling is uniform random with committed seed `20260419`. |
| 10 | Popper (what would falsify H1) | Failure rule: P(metric < 0.70) ≥ 0.95 on any one of four metrics. |
| 11 | Popper (falsification bar informative) | 0.70/0.80 thresholds are above chance for a 3-class task; failing fails the specific claim. |
| 12 | Kuhn (invisible assumptions) | Assumes CONSORT-style abstracts report primary outcomes directly. Fails for fields/eras where abstracts emphasize secondary findings by convention. |
| 13 | Platt (excludes alternatives) | Success vs failure rules distinguish: the classifier either clears 0.80 or clearly misses. |
| 14 | Feynman (how would I fool myself) | Most likely self-fooling modes: (a) classifier using metadata that leaks through the abstract (NCT ID strings in abstract text, sponsor names); (b) registry parser bugs that systematically favor `met`; (c) prompt wording that nudges toward `met` on ambiguous cases. Blinding, parser code review, and the abstention gate are the countermeasures. |
| 15 | Pearl (causal claim) | No causal claim; pure classifier-agreement measurement. |
| 16 | Ioannidis (power) | Sequential escalation to N=2000 keeps posteriors tight against the 0.80 bar; PPoS futility prevents burning budget on indeterminate results. |
| 17 | Mayo (severity) | Joint Dirichlet success rule + abstention gate + all-four-metric requirement make the test hard to pass. |
| 18 | Gwern (publish the trail) | Reporting section commits to publishing everything: raw outputs, posteriors, disagreements, code, config. |
| 19 | Gwern (timestamped predictions) | Decision rules, thresholds, and sample committed via git SHA before any classification. |
| 20 | Ramdas (anytime-valid) | Bayesian posteriors are anytime-valid by construction; PPoS is specified with fixed seed and 10,000 samples. |

## Lock status

**Not yet locked.** Before Batch 1 runs, commit:

- [ ] Scripts: `sample_trials.py`, `build_input.py`, `extract_gt.py`
- [ ] Data: `trials.csv`, `sample_order.csv`, `registry_gt.csv`
- [ ] Classifier: `classifier_prompt.md`, `model_config.json`

Once all committed, the preregistration locks. Edits after lock are git amendments, visible as diffs.
