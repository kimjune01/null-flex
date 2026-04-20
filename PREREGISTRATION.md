# Preregistration: Abstract classifier feasibility

**Registered**: 2026-04-19
**Revised**: 2026-04-19 (post codex adversarial review; git history tracks changes)
**Author**: June Kim
**Commit**: this file is registered by being committed before the experiment runs.

## Scope of this study

This is a **classifier feasibility study**, not a trust-signal validation. The question is narrow:

> Can an LLM classify individual paper abstracts into {positive, null, ambiguous, non-testing} with high enough per-class precision and recall to be a viable input to a future author-ratio pipeline?

Author-level ratio accuracy, rank correlation, risk-band calibration, and trust-signal validity are **future studies**, not tested here. 60 labeled papers across 20 authors is not adequate to validate author-level metrics, and no claim about author ratios is made from this experiment.

## Why

The blog post [Science on Trial](https://june.kim/2026-04-19-science-on-trial) argues trust should flow from track record, not credentials. The `null-flex` project aims to operationalize this as a per-author positive/null ratio. Before building the pipeline, we need evidence that an LLM can label abstracts accurately enough. This study answers only that prior question.

## Precedent coding scheme

The classifier and codebook adopt **Fanelli (2010)** as the primary precedent. Fanelli hand-coded 2,434 papers across 20 disciplines using this rule:

> Read title, abstract, and conclusion. Identify the **first explicitly stated testable hypothesis**. Classify as **positive** if the authors claim the hypothesis was supported (including partially), **negative** if they claim it was not.

`null-flex` extends Fanelli's scheme minimally:

| Fanelli class | `null-flex` class | Rule |
|---|---|---|
| positive | **positive** | First hypothesis supported per the authors' claim |
| negative (not supported) | **null** | First hypothesis explicitly not supported |
| negative (partially supported) | **ambiguous** | First hypothesis mixed / partial / conflicting results |
| excluded | **non-testing** | No testable hypothesis stated (methods, review, theory, descriptive) |

See `PRIOR_ART.md` for full reasoning. The `CODEBOOK.md` will be a Fanelli-style decision tree with explicit credit and the two additional bucket rules.

## Pre-registered hypothesis

**H1**: On a held-out reference-labeled sample, the LLM classifier achieves **both**:
- **Positive class**: precision ≥ 0.80 and recall ≥ 0.80
- **Null class**: precision ≥ 0.80 and recall ≥ 0.80

**H0**: Either precision or recall for either class falls below 0.80.

Ambiguous and non-testing classes have no threshold; confusion matrix for them is reported as secondary.

**Why 0.80 for each of four values**: precision below 0.80 means more than 1 in 5 labeled positives (or nulls) are wrong, which corrupts the numerator of any downstream ratio. Recall below 0.80 means more than 1 in 5 real positives (or nulls) are missed, which corrupts the denominator. Four constraints of 0.80 each is a feasibility floor, not a deployment guarantee. A future study tied to author-level error tolerance would set tighter thresholds.

## Sample

### Authors

- **Primary validation sample**: 20 authors drawn uniformly at random from OpenAlex authors satisfying all of:
  - Has ≥ 30 works of type `article` or `preprint` with non-empty abstract
  - Has at least one work with OpenAlex concept `psychology`, `economics`, or `biology` (covering biomedicine)
  - Has an ORCID or is disambiguated with affiliation
- **Random seed**: `20260419` (today's date).
- **Query snapshot date**: 2026-04-19, recorded in `authors.txt` alongside the author IDs and the exact OpenAlex query.
- **No handpicked authors in the primary sample.** A separate stress-test appendix may include famous authors (Gelman, Nosek, Ariely, Cuddy, etc.), but those are qualitative cases only and do not enter the primary metric.

### Papers per author

- For each of the 20 authors, pull **15 papers** sampled uniformly at random from their eligible corpus (type ∈ {article, preprint}, abstract non-empty, not retracted at snapshot time).
- Retraction flag is recorded separately. Retractions are excluded from classifier evaluation because the question is "what does the abstract say," but the future author-ratio pipeline will incorporate retractions as a separate input.
- Target total: 20 × 15 = **300 abstracts**.
- Random seed for paper selection: `20260419` combined with author ID hash.

### Reference labels

- A **stratified subsample of 100 papers** (not 60) is labeled before the classifier runs.
- Stratification: 25 papers selected by LLM-independent heuristic keyword classifier (Appendix B) for each of the four provisional classes, so the reference sample is not skewed by natural prevalence.
- Labels produced by the author (June Kim) working from a written codebook (`CODEBOOK.md`, committed before labeling starts).
- **Single labeler caveat**: these are "author reference labels," not independent ground truth. A real trust-signal validation would require two blinded labelers with inter-rater agreement. This MVP does not claim that rigor and cannot ship as a public-facing trust signal on its evidence alone.
- Labels committed to `reference_labels.csv` with ISO-8601 timestamps per row.

## Classifier

### Inputs

- **Blinded condition (primary)**: title + abstract only. No author names, affiliations, journal, DOI, year, or citation count.
- **Unblinded condition (secondary)**: title + abstract + year + author names + venue. Reported separately to measure how much the LLM uses metadata priors vs. abstract content.

### Model config

Committed to `model_config.json` before running:
- Provider, model ID
- Temperature = 0 (for determinism)
- System prompt
- Output schema (JSON with `class`, `confidence_0_to_1`, `reasoning_one_sentence`)
- Retry policy (max 3, exponential backoff)
- Malformed output handling (retry once, else label as `parse_error`)

### Prompt

Committed to `classifier_prompt.md` before running. No edits during the experiment. Revisions require a new preregistration.

## Ratio formula (for future pipeline, not tested here)

For the eventual author ratio, the intended formula is:

```
ratio = positive_count / (positive_count + null_count)
```

- `ambiguous` and `non-testing` are **excluded** from numerator and denominator.
- Author with fewer than 10 classified-non-ambiguous papers has no published ratio (shown as "insufficient sample").
- Confidence interval (Jeffreys prior, 95%) displayed alongside point estimate.
- This formula is preregistered for the future pipeline, not evaluated in this feasibility study.

## Decision rules

Evaluated on the 100-paper reference sample after all 300 classifications complete.

| Outcome | Decision |
|---|---|
| Both precision and recall ≥ 0.80 for positive AND null | **Continue feasibility.** Reserve a fresh 100-paper held-out set, run on 200 additional authors, then plan author-level validation. |
| 0.70 ≤ precision or recall < 0.80 for positive or null | **Do not continue with current prompt.** Write new prompt, re-preregister, collect new reference labels, retest. |
| < 0.70 on any primary metric | **Classifier approach fails for this MVP.** Pivot to pre-registration cross-reference (OSF / ClinicalTrials.gov outcome fields) or to full-text classification. |

**No ship-to-public decision is triggered by this study.** The most positive outcome is "continue feasibility." Public deployment of ratios requires author-level validation that this study does not perform.

## Held-out set protection

If primary metrics fall below 0.80 and the prompt is rewritten, the current 100-paper reference set becomes **development data**. The next preregistration must specify a fresh, separately-labeled held-out set. No claim may be made on the original 100 after the prompt has seen them, directly or indirectly.

## Stopping rule

- Classify all 300 papers under the blinded condition, then all 300 under the unblinded condition.
- No peeking at metrics until both runs are complete.
- If API failures or parse errors exceed 10% on any author, that author's papers are excluded and the result is flagged as partially complete.

## Reporting

Published regardless of outcome:
- `authors.txt` — the 20 primary validation authors
- `papers.csv` — the 300 papers with metadata
- `reference_labels.csv` — my 100 reference labels with timestamps
- `classifier_prompt.md`, `model_config.json`, `CODEBOOK.md`
- `blinded_results.csv`, `unblinded_results.csv` — full classifier outputs
- Confusion matrices, per-class precision/recall, per-field breakdown
- Every disagreement between reference labels and classifier labels

## What would falsify the broader project

The classifier-feasibility frame is narrow but what it cannot establish still matters. Even if H1 holds, the broader null-flex project fails if any of the following is later shown:

1. Author-level ratios computed from paper labels have large absolute error or poor rank correlation with human assessments.
2. Abstract-level classification captures author rhetoric, not underlying methodological integrity. A gaming audit of abstract wording edits shows labels flip trivially.
3. Author ratios fail to correlate with replication rate of those authors' positive findings in downstream validation on replication-project datasets.

None of these is tested in this MVP. They are the next three preregistrations after this one, if this one passes.

## Known limitations of this preregistration

1. **Single labeler.** Author reference labels encode the author's theory. Future replications should use independent blinded labelers.
2. **Small sample.** 100 reference labels produces Wilson 95% CIs around ~±9 percentage points at 80% precision. The 0.80 threshold is therefore a lower-bound check, not a calibration claim.
3. **Abstract-only evaluation.** Full text would be more reliable. Out of scope for MVP.
4. **Field coverage.** Psychology, economics, biomedicine are covered. STEM, humanities, and field-specific conventions are not evaluated.
5. **No pre-registration cross-reference.** Papers' OSF / ClinicalTrials registrations are not checked. A future study should test whether registry outcomes agree with abstract labels.
