# Preregistration: Abstract classifier feasibility

**Registered**: 2026-04-19
**Revised**: 2026-04-19 (post two codex reviews)
**Author**: June Kim

## Scope

Classifier feasibility study. Question: can an LLM replicate a hand-coding rule close to [Fanelli (2010)](https://doi.org/10.1371/journal.pone.0010068)'s at useful accuracy?

Author-level ratio validity, rank correlation, trust-signal calibration: **not tested here**. 100 labeled papers across 20 authors cannot validate author-level metrics.

## Coding scheme (Fanelli 2010 as baseline, with an intentional departure)

Fanelli hand-coded 2,434 papers with this rule: read title, abstract, and conclusion; identify the first explicitly stated testable hypothesis; classify as **positive** if the authors claim the hypothesis was **fully or partially** supported; **negative** if null or not supported; exclude if no testable hypothesis is stated.

`null-flex` intentionally departs from Fanelli by separating partial support from full support:

| Class | Rule | Fanelli equivalent |
|---|---|---|
| **positive** | First hypothesis fully supported per the authors' claim | Fanelli-positive (strict subset) |
| **null** | First hypothesis explicitly not supported (null/negative/refuted) | Fanelli-negative |
| **ambiguous** | First hypothesis partially supported, mixed results, or rhetoric and statistics diverge | Fanelli-positive (remainder) |
| **non-testing** | No explicitly stated testable hypothesis (methods, review, theory, descriptive) | Fanelli-excluded |

This is not a clean split of Fanelli's binary. It moves his "partial support" cases from positive into ambiguous. The departure is intentional: a ratio based on full-support positives is a stricter integrity signal than Fanelli's combined bucket. The feasibility metric is **replicating this scheme**, not replicating Fanelli's exactly.

**Input scope for coding**: title + abstract only. Fanelli used abstract ± full text; we restrict to title + abstract to match what's available at citation time. This is a scope narrowing, and may produce lower accuracy than Fanelli's full-text coding.

**`CODEBOOK.md`** is the operational codebook. Committed before any reference labeling. Written as a decision tree with at least 3 worked examples per class, including boundary cases (multi-study papers, mixed-outcome papers, rhetoric-vs-statistics divergence, no-formal-hypothesis-but-research-question).

## Pre-registered hypothesis

**H1**: The classifier achieves all four of:
- `positive` precision ≥ 0.80
- `positive` recall ≥ 0.80
- `null` precision ≥ 0.80
- `null` recall ≥ 0.80

on the 100-paper reference-labeled sample under the blinded input condition.

**H0**: Any of the four falls below 0.80.

`ambiguous` and `non-testing` confusion entries are reported as secondary; no pre-registered threshold.

**Why 0.80 on each**: below 0.80 precision, more than 1 in 5 classifier-labeled positives (or nulls) are wrong, which corrupts the numerator of any downstream ratio. Below 0.80 recall, more than 1 in 5 real positives (or nulls) are missed, which corrupts the denominator. Four floors of 0.80 is a feasibility check, not a deployment calibration.

**Undefined metrics**: if the reference sample contains zero cases in `positive` or `null`, or if the classifier produces zero predicted cases of either class, the undefined metric counts as failure of H1. Re-sampling is not permitted. No extension-of-labeling branch exists; natural prevalence is part of the design.

**Parse errors and API failures**: classifier outputs that fail to parse after 1 retry are labeled `parse_error`. Post-retry API failures are labeled `api_failure`. For any reference-labeled paper with `parse_error` or `api_failure`:
- If the human label is `positive`, it contributes a false negative to `positive` recall.
- If the human label is `null`, it contributes a false negative to `null` recall.
- It contributes no positive or null prediction, so no false-positive is added to either class's precision denominator.

If the total rate of `parse_error` + `api_failure` across all 300 classified papers exceeds 10%, the run is flagged as **technically failed** (infrastructure issue, not classifier issue); metrics are still reported descriptively but H1 cannot be evaluated.

No author is excluded from metrics for any reason. All 300 sampled papers remain in the denominator.

## Sample

**Authors**: 20 drawn uniformly at random from OpenAlex satisfying: ≥ 30 eligible works (articles/preprints with abstracts), ≥ 1 work tagged psychology / economics / biology, ORCID or affiliation-disambiguated. Seed `20260419`. Query + snapshot date committed to `authors.txt`.

**Papers**: 15 per author sampled uniformly at random from eligible non-retracted corpus. Seed `20260419` + author ID hash. Target: 300 abstracts.

**Reference labels**: 100 classifiable papers labeled from the 300 before classifier runs.

- **Selection procedure**: `sample_reference.py` (committed before labeling) using seed `20260419-reference`, after sorting `papers.csv` by stable OpenAlex paper ID. The script produces an ordered `reserve_order.txt` of all 300 paper IDs; labeling proceeds down this list until 100 classifiable papers are labeled.
- **Unclassifiable replacement is deterministic**: if a paper is marked `unclassifiable` during labeling (see escape hatch below), the next paper in `reserve_order.txt` is labeled; no discretionary choice of replacement. The `reserve_order.txt` is committed before labeling begins.
- **Sample-quality failure threshold**: if more than 15 papers are marked `unclassifiable` before reaching 100 classifiable labels, the run is flagged as sample-quality failed; metrics still reported descriptively but H1 cannot be evaluated. Replacement continues mechanically through `reserve_order.txt` regardless.
- Natural-prevalence labeling; no heuristic stratification.

- Labels produced by the author (June Kim) from `CODEBOOK.md`.
- **Reference-label input blinding matches classifier input blinding**: labeler sees title + abstract only. No author names, affiliations, venue, DOI, year, citations, or URL. The labeling script (`label.py`, committed) produces a blinded view from `papers.csv`; the git diff of what's shown is auditable.
- **Labeling protocol**: sessions ≤ 2 hours each, split across ≥ 2 days to avoid fatigue drift. Labeler allowed up to 3 minutes per abstract; spending longer indicates genuine boundary case and the label defaults to `ambiguous` with a note.
- **Escape hatch**: if an abstract is genuinely unclassifiable under the codebook (too short, wrong language, missing content), label as `unclassifiable`. Excluded from precision/recall computation. Count reported separately. Deterministic replacement proceeds down `reserve_order.txt`.
- **Commit ordering** (lock-critical):
  1. Commit `CODEBOOK.md`, `authors.txt`, `papers.csv`, `classifier_prompt.md`, `model_config.json`.
  2. Produce `reference_labels.csv` from blinded view, committed **before** running the classifier.
  3. Record `sha256(reference_labels.csv)` in the commit message so retroactive edits are visible.
  4. Run classifier. Compare.
- **Single-labeler caveat**: these are **author reference labels**, not independent ground truth. A real trust-signal validation requires ≥ 2 blinded labelers with inter-rater agreement. This MVP does not claim that rigor.

**Consequence of natural-prevalence sampling**: if the 100 classifiable reference labels contain zero `positive` or zero `null` cases, the corresponding precision/recall is undefined and H1 fails per the "Undefined metrics" rule. No extension branch; natural prevalence is part of the design.

## Classifier

**Primary condition (blinded)**: input = title + abstract only. Matches reference-label input.

**Secondary condition (unblinded)**: input = title + abstract + year + authors + venue. Reported separately to measure metadata-prior leakage. Not gated by the primary hypothesis.

**Model config** committed to `model_config.json` before running: provider, model ID, temperature=0, system prompt, JSON output schema (`class`, `confidence_0_to_1`, `reasoning_one_sentence`), retry policy (max 3, exponential backoff), malformed-output handling (retry once; else `parse_error`).

**Prompt** committed to `classifier_prompt.md` before running. No edits during the experiment.

## Future ratio formula (not tested here)

```
ratio = positive / (positive + null)
```

`ambiguous` and `non-testing` excluded from both numerator and denominator. Authors with < 10 non-ambiguous classifications have no published ratio. Point estimate displayed with Jeffreys-prior 95% CI.

**Multi-hypothesis caveat**: Fanelli noted that a paper's first stated hypothesis may not be its substantive contribution. Some "null first hypothesis" papers effectively report a different positive finding. The classifier inherits this limitation. A future ratio version should record `multiple_hypotheses_in_paper = yes/no` and report performance separately.

## Decision rules

Evaluated on the 100-paper reference sample under the blinded condition after all 300 classifications complete.

| Outcome | Decision |
|---|---|
| `positive` precision AND `positive` recall AND `null` precision AND `null` recall all ≥ 0.80 | **Continue feasibility.** Reserve fresh 100-paper held-out set, run 200 additional authors, plan author-level validation. |
| Any of the four is 0.70 ≤ x < 0.80 (and none below 0.70) | **Do not continue with current prompt.** Rewrite prompt, re-preregister, collect new reference labels, retest on fresh sample. |
| Any of the four < 0.70, or undefined | **MVP fails.** Pivot to pre-registration cross-reference (OSF / ClinicalTrials.gov) or full-text classification. |

No public-facing ship decision triggers from this study. The most positive outcome is "continue feasibility."

## Held-out set protection

If any metric < 0.80 and the prompt is rewritten, the current 100-paper reference set becomes **development data**. The next preregistration specifies a fresh, separately-labeled held-out set.

## Stopping rule

- Classify all 300 papers blinded, then all 300 unblinded.
- No metric inspection until both runs complete.
- All 300 papers remain in metric denominators. No author is excluded. Parse-error and API-failure handling is specified in the "Parse errors and API failures" section above.

## Programming-error and futility conditions

**Mid-run inspection is restricted to pipeline health, not classifier performance.** The preregistered rule: during classification, the only metrics visible to the operator are infrastructure metrics (parse-error rate, API-failure rate, cost, elapsed time). Classification quality, confusion matrices, and per-class outputs are NOT inspected until both runs complete.

**Programming-error conditions (trigger an abort, fix, and full restart from paper 1):**

1. **Prompt truncation detected** — the model reports it did not receive the full prompt.
2. **Schema violation rate > 20%** in the first 50 papers — the JSON output schema is wrong, not the classifier.
3. **Blinding failure** — the blinded input ends up containing author name, venue, DOI, or year (e.g., via abstract leakage like "Smith et al. (2023) showed that..."). Fix the input sanitizer and restart.
4. **Input-corpus mismatch** — `papers.csv` does not match `reserve_order.txt` or `reference_labels.csv` by paper ID.
5. **Model-version drift** — the provider returns a different model ID than committed in `model_config.json`.

On any programming-error abort: (a) document the error in `WORKLOG.md` with the commit SHA at the time of abort, (b) fix the bug, (c) commit the fix, (d) restart classification from paper 1. Partial runs are not mixed with final runs.

**Futility conditions (trigger early stop, but the run still counts as the final run):**

1. **Parse-error + API-failure rate exceeds 30%** over any 100 consecutive classifications — the infrastructure is broken; mark the run as technically failed per the existing 10% threshold, do not restart, do not evaluate H1.

   Note: this is stricter than the 10% whole-run threshold. The 30%-of-100-consecutive trigger catches acute failures (API outage, rate-limit storm); the 10%-of-300 threshold catches cumulative issues.

**No classifier-performance futility stop.** The study does not permit early termination because "it looks like H1 will fail." The 300-paper run completes regardless of how the classifier is performing on visible interim labels — because "visible interim labels" don't exist under the restricted-inspection rule.

## Reporting

Published regardless of outcome:

- `authors.txt`, `papers.csv`
- `reference_labels.csv` with timestamps
- `CODEBOOK.md`, `classifier_prompt.md`, `model_config.json`
- `blinded_results.csv`, `unblinded_results.csv`
- Confusion matrices, per-class precision and recall, per-field breakdown
- Every disagreement between reference labels and classifier labels

## What this study cannot falsify

H1 passing does not establish:

1. Author-level ratios are accurate.
2. Abstract classification captures integrity rather than rhetoric. A Boutron-style spin-flip gaming audit is required.
3. Author ratios correlate with downstream replication rates.

Each is a separate preregistration if this one passes.

## Known limitations

1. **Single labeler.** Labels encode my priors. Future replication needs ≥ 2 blinded labelers + inter-rater agreement.
2. **Small reference sample.** Wilson 95% CI ~±9pp at 80% on n=100.
3. **Natural-prevalence sample.** If nulls are rare in the 100-paper sample, null-class metrics may be noisy or undefined.
4. **Abstract-only.** Full text would be more reliable. Departs from Fanelli, who used abstract ± full text.
5. **Field coverage.** Psychology, economics, biomedicine only.
6. **No registry cross-reference.** OSF / ClinicalTrials.gov outcomes not consulted.
7. **First-hypothesis rule** inherits Fanelli's known multi-hypothesis limitation.

## Lock status

**Not yet locked.** Before the first classification runs, the following must be committed:

- [ ] `CODEBOOK.md` — operational coding rules with ≥ 3 examples per class
- [ ] `classifier_prompt.md`
- [ ] `model_config.json`
- [ ] `authors.txt`
- [ ] `papers.csv`

Then `reference_labels.csv` is produced (author labels only, blinded input) and committed before the classifier runs.

Once all five artifacts + reference labels are committed, this preregistration is locked. Any edit after lock is tracked in git as a formal amendment.
