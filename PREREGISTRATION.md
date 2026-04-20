# Preregistration: Author positive/null ratio MVP

**Registered**: 2026-04-19
**Author**: June Kim
**Commit**: this file is registered by being committed before the experiment runs. Any subsequent edits are tracked in git history.

## Question

Can an LLM classify published paper abstracts into {positive, null, ambiguous, non-hypothesis-testing} with enough accuracy to compute a meaningful per-author positive-to-null ratio?

## Why

The blog post [Science on Trial](https://june.kim/2026-04-19-science-on-trial) argues that credentials should be replaced as a trust signal by visible track record. A per-author positive/null ratio is the most concrete operationalization of "track record." This experiment tests whether the ratio can be computed at scale from public data.

## Pre-registered hypothesis

**H1**: An LLM-classified positive/null ratio for an author, compared against human-labeled ground truth on a held-out sample of that author's papers, agrees on paper-level classification at or above **80% accuracy** (weighted by: positive correctly identified, null correctly identified, equal weight).

**H0**: Classification agreement falls below 80%.

## Pre-declared design

### Authors

**Sample**: 20 authors selected before the experiment runs. Mix of:
- 5 known for aggressive publishing (e.g., authors of retracted/disputed work)
- 5 known for transparent / null-reporting practice (Gelman, Simonsohn, Nosek, Lakens, Chambers tier)
- 10 randomly sampled from OpenAlex authors with 20+ works in psychology, economics, or biomedicine

The 20 names are committed to a separate file (`authors.txt`) before any classification runs.

### Papers per author

- For each author, pull the 30 most recent articles or preprints via OpenAlex (type ∈ {article, preprint}).
- Exclude: books, book chapters, datasets, letters, editorials, retractions, errata.
- Target total: 20 × 30 = 600 abstracts.
- Papers without abstracts are excluded and counted separately. If exclusion reduces the sample below 400, the experiment is underpowered and is flagged as such before analysis.

### Classification prompt

The classifier prompt is committed to `classifier_prompt.md` before running, and does not change during the experiment. A revision would require a new preregistration.

Categories:
- **positive**: paper tests a hypothesis and reports a statistically significant or practically meaningful effect supporting the tested hypothesis
- **null**: paper tests a hypothesis and reports no significant effect, or an effect inconsistent with the hypothesis
- **ambiguous**: paper tests a hypothesis but the abstract does not clearly state the direction of the result
- **non-testing**: paper is a methods paper, review, theoretical proposal, or otherwise not a hypothesis test

### Ground truth

A random 10% sample of papers (60 papers) is labeled by the author (June Kim) before seeing the LLM's classification. Labels are committed to `ground_truth.csv` with timestamps proving blindness.

### Primary outcome

Weighted accuracy on the 60-paper ground-truth subset:
- weight_positive × (LLM positives that matched human positives / total human positives)
- weight_null × (LLM nulls that matched human nulls / total human nulls)
- weights: equal (0.5 / 0.5)

## Pre-declared decision rules

| Weighted accuracy | Decision |
|---|---|
| ≥ 90% | Ship prototype, scale to 200 authors. |
| 80–90% | Ship prototype with "beta / known-error" label. Iterate classifier. |
| 70–80% | Do not ship. Rewrite prompt. Re-preregister. |
| < 70% | Classifier approach fails. Consider pivot to pre-registration cross-reference (OSF/ClinicalTrials) instead of abstract classification. |

## Pre-declared secondary analyses

- Per-category precision/recall on the four classes
- Calibration of LLM's confidence (if the prompt asks for confidence)
- Disagreement breakdown: which paper types / fields produce the most classification errors

None of these change the primary decision.

## Stopping rule

The experiment completes when all 600 classifications finish. No peeking at results before all 600 are done. If API rate limits or failures truncate below 400, report the truncation and treat the result as inconclusive.

## What I will publish

Everything. The author list, the prompt, the raw classifications, the ground truth labels, the disagreements, the final decision. Regardless of outcome.

If the classifier fails at < 80%, that is itself the result, and it will be written up with the same care as a success.

## What would falsify the broader project

The positive/null ratio concept fails if:

1. The classifier cannot reach 70% accuracy even after iteration → abstracts don't carry enough signal.
2. The classifier works but ratios don't correlate with replication rates on downstream validation (future work) → the ratio reflects noise, not integrity signal.
3. The classifier works but gaming is trivially easy → the metric collapses to something worse than what it replaces.

Any of these outcomes will be reported with the same weight as a success.

## Registered: 2026-04-19

The sha of this file at commit time is the registration. Subsequent edits create a visible git diff.
