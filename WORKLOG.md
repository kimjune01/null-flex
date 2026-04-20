# Work log

Append-only. Every session starts with a timestamp + summary of what changed since last entry. Prior entries are not edited.

---

## 2026-04-19 — Session 1: Repository init

**What happened:**
- Created `~/Documents/null-flex/` and `git init`.
- Drafted `README.md` stating the core idea: replace author names in citations with their positive/null ratio. Motivated by the *Science on Trial* post argument that trust should flow from track record, not credentials.
- Wrote `FEASIBILITY.md`. Verified that the primary data sources required are accessible without auth:
  - OpenAlex API: pulled Andrew Gelman's full publication record (1,130 works) with abstracts via inverted index.
  - OpenAlex type breakdown: 439 articles + 113 preprints out of 1,130 total works — ~49% is classifiable research output, the rest is books, datasets, chapters, etc.
  - OSF registrations API: 262,935 public pre-registrations available.
  - ClinicalTrials.gov, Semantic Scholar, PubMed E-utilities, Retraction Watch all known-free and not yet tested (not required for MVP).
- Wrote first draft of `PREREGISTRATION.md`. Pre-declared:
  - Primary hypothesis: LLM-classified positive/null ratio agrees with human labels on held-out sample at ≥ 80% weighted accuracy.
  - Sample: 20 authors × 30 papers each = 600 abstracts; 10% (60 papers) ground-truth labeled.
  - Decision rule table for what ship / don't ship / pivot looks like at different accuracy bands.
  - Stopping rule: no peeking until all 600 classifications complete.
  - Commitment to publish the full result regardless of outcome.

**Intent for next step:** volley preregistration with codex before locking.

---

## 2026-04-19 — Session 2: Codex adversarial review applied

**What happened:**
- Volleyed `PREREGISTRATION.md` with codex (GPT-5.4) for adversarial review. Codex returned 25 findings.
- Accepted and applied the substantive ones:
  1. **Scope narrowed.** Original preregistration conflated classifier feasibility with author-level trust-signal validation. 60 papers / 20 authors = 3 per author, which cannot validate author rankings. New scope: classifier feasibility only. Author-level validation deferred to future studies.
  2. **Metric corrected.** Original "weighted accuracy" was recall, not accuracy, and ignored two of four classes. Replaced with per-class precision AND recall floors (≥ 0.80 for both positive and null).
  3. **Ratio formula defined explicitly.** `positive / (positive + null)`, with ambiguous and non-testing excluded from both numerator and denominator. Minimum n=10 non-ambiguous classifications before a ratio is displayed. Jeffreys-prior 95% CI required alongside point estimate.
  4. **80% threshold justified.** Not as a trust-signal validation bar but as a feasibility floor: precision < 0.80 corrupts the numerator of any downstream ratio by >20%. Explicit note that this is not calibration evidence for deployment.
  5. **Sample increased.** Reference labels increased from 60 → 100 papers, stratified by preliminary class to avoid natural-prevalence skew. Total classifications stay at 300 (20 authors × 15 papers).
  6. **Author selection debiased.** Removed "handpicked aggressive" and "handpicked transparent" strata from the primary validation sample. All 20 authors now drawn uniformly at random from OpenAlex with fixed seed `20260419`. Famous/extreme authors moved to a separate stress-test appendix that does not enter the primary metric.
  7. **Single-labeler caveat named.** Labels relabeled from "ground truth" to "author reference labels." Future replications should use two blinded labelers with inter-rater agreement.
  8. **Input fields split into blinded and unblinded conditions.** Primary: title + abstract only. Secondary: full metadata. Measures how much the LLM uses author/venue priors vs. abstract content.
  9. **Model config locked.** Temperature, seed, output schema, retry policy, malformed-output handling, provider and version all committed to `model_config.json` before the run.
  10. **Held-out set protection added.** If prompt iteration is required, the original 100 papers become development data. Next preregistration must specify a fresh held-out set.
  11. **"Ship prototype" renamed "continue feasibility."** No public-facing deployment decision can be triggered by this MVP.
  12. **Codebook required.** `CODEBOOK.md` must be written and committed before reference labeling starts. Handles multi-hypothesis, mixed-result, exploratory, descriptive, meta-analysis, and methods-with-benchmark cases.

- Codex findings I did not apply, with reasons:
  - Two blinded labelers: infeasible for a one-person MVP; limitation acknowledged explicitly.
  - Full-text classification: out of scope; abstract-only is the MVP.
  - Gaming audit: deferred to future study; acknowledged in "known limitations."
  - Per-field minimum performance: reported as secondary but not made a gating metric; noted as limitation.

**Revised preregistration committed.** Git history preserves the original draft and the revision.

**Intent for next step:**
- Write `classifier_prompt.md` and commit it before any classification runs.
- Write `CODEBOOK.md` before any reference labeling starts.
- Pull the 20 random authors via OpenAlex with seed `20260419` and commit `authors.txt`.
- Pull 15 papers per author, commit `papers.csv`.
- Stratify and label 100 papers with the codebook, commit `reference_labels.csv` with per-row timestamps.
- Run the blinded condition classifier, then the unblinded condition.
- Compute metrics and decide per the preregistered rules.

**Practice-what-you-preach check:**
- ✓ Pre-registration written before any experimentation
- ✓ Adversarially reviewed by an independent process (codex) before locking
- ✓ Substantive revisions applied in response, tracked in git
- ✓ Unapplied critiques explicitly acknowledged with reasons
- ✓ Scope narrowed honestly rather than overclaiming from a small sample
- ✓ Single-labeler limitation named explicitly; labels not called "ground truth"
- ✓ Commitment to publish all outcomes preserved
- ✓ Decision rules committed before seeing results
- ✓ No public-facing deployment decision can trigger from MVP evidence
