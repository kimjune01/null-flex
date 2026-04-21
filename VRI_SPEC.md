# Venue Representativeness Index (VRI) — Methods Pilot Spec (draft, r2)

## What it is

A methods pilot computing per-`journal × specialty × trial-type` cell-level deviation between observed and expected registered-null primary-outcome rates in RCT publication portfolios. Not a consumer-facing leaderboard. Not a filter detector. A published-portfolio deviation metric with explicit methodological uncertainty.

## What it claims (and doesn't)

Claims:

- "In the `journal × specialty × trial-type` cell, the journal's published RCT portfolio contains X (95% credible interval [Y, Z]) more or fewer registered-null primary outcomes than expected given the registered trial ecology this cell draws from, conditional on the covariate adjustment described in the methodology."

Does not claim:

- Editorial intent or filtering
- Submission-level rejection rates
- A single global "journal score" for ranking purposes — journal aggregates are only displayed for journals with ≥5 qualifying cells, and are themselves cell-conditioned aggregates, never a brand-level summary
- Moral judgment
- Causal interpretation

## Scope (MVP as methods pilot, explicitly)

- **One specialty**: oncology. Single specialty controls disease-area heterogeneity for pilot-grade defensibility. Expansion only after external methods review.
- **Superiority trials only.** NI and equivalence excluded from MVP. No combined null aggregate.
- **Post-2015 publications** (ICMJE registration maturity; CT.gov structured-field stabilization). Fit window 2015-2022; temporal holdout 2023-2024.
- **English-language PubMed publications** linked via CT.gov `referencesModule.references[].pmid`.
- **Trials with extractable primary outcome status** via `extract_gt.py`. The extractor operates on the CT.gov trial record (registered primary + posted results), independent of publication status. Model A's cohort is all CT.gov interventional superiority oncology trials that are completed with posted results and classifiable as `met` or `not_met` by `extract_gt.py` — whether or not they have a linked PMID. Publication linkage is only applied downstream when counting a trial against a specific journal's cell (see Model A → per-venue cell assignment below).

Estimated corpus after filter: ~3,000-6,000 oncology superiority RCTs across ~100-300 journals. Many journal × year cells sparse — minimum-N gates required before display.

## Primary outcome status extraction

Two-class extraction for superiority trials:

- **positive** — primary outcome met registered threshold in hypothesized direction.
- **null** — primary outcome did not meet registered threshold, or CI did not exclude null effect in hypothesized direction.

Parser code: `extract_gt.py` already handles superiority (see prereg known limitations: p-value parsing, composite endpoints, amended outcomes, transformed effects). Superiority-only scope avoids the NI/equivalence limitations that are weaker in the parser.

## Statistical model (two-model architecture)

**Design principle (codex r2)**: the expected null rate must not depend on the venue effect we are trying to detect. Two separate models:

### Model A — Base rate (expectation) model

Fit on the **full CT.gov registered-trial cohort**: all interventional oncology superiority RCTs that are completed with posted results, **whether or not they were published and whether or not they link to a PMID**. This is the "registered trial ecology" the claim refers to; the expectation is a prediction from this ecology onto each venue's published portfolio.

For trial *i* with features_i and completion year t:

null_i | features_i, year_t ~ Bernoulli(logit⁻¹(α₀ + α₁·features_i + w_t))

- `features_i`: covariate set below.
- `w_t ~ Normal(0, σ_t²)`: year random effect.
- **No venue random effect.** Model A is venue-blind.
- Priors: Normal(0, 2.5) on coefficients; Half-Normal(0, 1) on σ_t.

Model A learns what the registered ecology says about null-probability given trial features, independent of publication status or venue.

Per-trial posterior predictive: P̂(null | features_i, year_t) for every registered trial.

### Model B — Venue deviation model (optional, for residual analysis)

Fitted separately on the **published subset** after Model A is locked. Quantifies residual venue effect above and beyond what Model A predicts:

null_i | features_i, venue_v, year_t ~ Bernoulli(logit⁻¹(α_i + u_v))

where α_i is the frozen posterior mean from Model A and u_v ~ Normal(0, σ_v²) is venue-level deviation.

Model B reports u_v distributions for diagnostic purposes (is venue effect material after covariate adjustment?) and for sensitivity analysis. **The primary VRI quantity is computed from Model A only.**

### Primary quantity of interest (Model A only)

For journal *v*, specialty-subfield *s*, superiority trial type (MVP):

- Cell N_vs: count of the journal's published trials.
- Observed null count O_vs (from extract_gt.py on the published trials).
- Expected null count E_vs = sum over published trials of P̂(null | features_i, year_i) from Model A. Fully venue-blind: Model A never saw venue identity.
- δ_vs = (O_vs - E_vs) / N_vs.
- Posterior uncertainty: propagated from Model A's posterior predictive over the cell's trials. Sample from the posterior, compute δ_vs for each sample, report intervals.

Reported quantities:

- Posterior mean δ_vs
- 80%, 90%, 95% credible intervals
- P(δ_vs < 0 | data): posterior probability the cell publishes fewer nulls than the registered ecology predicts
- P(δ_vs > 0 | data): posterior probability the cell publishes more nulls than predicted

**Implementation**: Model A in Stan or PyMC (prototype in PyMC, publish in Stan). Model B same stack, fitted after Model A.

**Covariate set (expanded from r1 after codex hit on feature thinness)**:

- Specialty subfield (oncology sub-disease: breast, lung, colorectal, hematologic, etc.) — ICD-10 second-level within oncology
- Phase (2 / 3 / 4)
- Sponsor class (industry / academic / government / cooperative-group / other)
- Intervention class (drug / device / surgical / radiation / behavioral / combination / other)
- Comparator type (placebo / standard-of-care / active / none / other)
- Endpoint type (overall survival / progression-free survival / response rate / symptom / biomarker / surrogate / composite)
- Endpoint objectivity (hard mortality endpoint / objective imaging / blinded-assessed / self-reported)
- Line of therapy (1L / 2L / 3L+ / adjuvant / neoadjuvant / maintenance / NA)
- Novelty (first-in-class / follow-on / repurposed / biosimilar / NA)
- Enrollment size (log-transformed)
- Number of arms
- Blinding (double / single / open-label)
- Multi-center count (single-site / multi-site-national / multi-site-international)
- Geography (US / EU / Asia / multi-region / other)

All categorical features one-hot encoded with specialty-subfield-level base reference. Missing-ness handled via indicator variables for each feature.

(See the Primary quantity of interest subsection inside the Statistical model section above. No separate re-definition here; Model A is the single source of the expected count.)

## One-trial-one-observation rule (codex r4)

Each CT.gov NCT contributes at most one observation to the venue-level analysis. For trials with multiple linked PMIDs in `referencesModule.references[]`:

1. Filter references to those with `type == "RESULT"`. If one RESULT-typed reference exists, use its PMID as the primary publication.
2. If multiple RESULT-typed references exist, take the earliest-published by PubMed pub-date. Ties broken by lowest PMID.
3. If zero RESULT-typed references exist, fall back to the earliest-published reference regardless of type, and tag it in the per-trial audit data.
4. Trials with no linked PMIDs are excluded from venue analysis but retained in Model A's training cohort.

The journal of the selected PMID is the trial's venue assignment. One trial → at most one `(journal, specialty-subfield)` cell contribution.

## Display gates (codex r1 finding 6 addressed)

**Before a cell appears in any displayed output, it must satisfy all of:**

- N_vs ≥ 20 (minimum trials in cell)
- 95% credible interval width on δ_vs ≤ 0.30 (cap on weakly-identified cells)
- ≥ 3 calendar years of contributing trials (rules out single-year anomalies)

**Display format**:

- Per-cell page: all four quantities above, with trial list and per-trial posterior predictive null probability.
- Per-specialty-subfield tables: cells that pass gates, sorted by P(δ_vs < 0), with explicit interval width shown.
- **No aggregate "journal score."** A journal's overall VRI is computed as a posterior-weighted average across its qualifying cells only if ≥5 cells qualify; otherwise shown as "insufficient cell coverage." This prevents brand-level ranking of journals based on small-sample cells.
- **No hard leaderboard ordering.** Tables sortable by any column, never published as "rank 1, rank 2…" Weakly-identified cells greyed or labeled "insufficient data."

## Validation plan (codex r1 finding 5 addressed)

1. **Calibration at the cell level**. Posterior predictive checks on held-out 2023-2024 data at `journal × specialty-subfield` granularity. Reported as reliability diagrams + expected calibration error per stratum.
2. **Temporal holdout**. Fit on 2015-2022, predict 2023-2024. Report both in-sample and out-of-sample calibration.
3. **Subgroup calibration**. Report calibration separately for each:
   - Specialty subfield
   - Year
   - Phase
   - Sponsor class
   - Endpoint type (OS / PFS / response / symptom / biomarker / surrogate / composite)
4. **Prior sensitivity**. Refit with alternative weakly-informative priors; report whether qualitative conclusions at the cell level are stable.
5. **Covariate leave-one-out**. Refit with each covariate dropped; report which covariates materially change cell-level posteriors and how much.

Validation artifacts published with the dataset: calibration curves per stratum, posterior predictive check plots, leave-one-out covariate impact table.

## Published artifacts

1. **Per-cell detail page** — all quantities + contributing trials + per-trial predictions.
2. **Per-specialty-subfield table** — cells passing display gates, with all four quantities.
3. **Journal aggregate page** (only for journals with ≥5 qualifying cells) — posterior-weighted δ across cells, with explicit cell-count, coverage warning.
4. **Methodology page** — full spec, model, priors, validation plots, extraction rules, limitations-with-direction-of-bias.
5. **Public data release** — Parquet/CSV of per-trial features and posterior predictions; Stan/PyMC model code; reproducibility scripts; full covariate set per trial.

## Known limitations — with direction-of-bias (codex r1 finding 8 addressed)

Direction column: `+` = biases VRI toward "under-representation of nulls" (making venues look worse); `-` = biases VRI toward "over-representation of nulls" (making venues look better); `?` = direction depends on unobservables.

| Threat | Direction | Magnitude |
|---|---|---|
| PMID linkage bias (unlinked trials dropped) | ? | Medium. Trials without PubMed PMIDs may be disproportionately null or positive, depending on why they went unpublished. |
| CT.gov posting-results selection | `-` | Moderate. FDAAA-obligated and industry trials overrepresented in posted results → elite-journal-frequented trial types overrepresented in the base rate model → understates how un-null-representative those journals' portfolios are. |
| Trials without a linked PMID | `?` | Excluded from venue analysis (no journal assignment). They still contribute to Model A's base-rate training (which is publication-blind). Direction of bias on venue-level δ depends on whether unpublished trials are systematically null or positive. |
| Secondary publications / multiple PMIDs | `?` | Small. One-trial-one-observation rule below; direction depends on how the primary publication is selected when multiple candidates exist. |
| Generalist journals (NEJM/JAMA/Lancet/BMJ) cross-specialty | `?` | Specialty-mix biased. A generalist journal's oncology subset may not reflect its editorial policy globally. Scope to specialty-subset submissions by MeSH primary tag. |
| Temporal drift across 2015-2024 | `-` | Moderate. Registration norms, reporting practices, and trial designs all shifted over this decade. Year random effect mitigates; does not eliminate. |
| Extraction error propagation | `?` | Medium. `extract_gt.py` misclassifications (composite-endpoint nulls, amended primaries) enter the outcome label. Systematic if misclassification correlates with trial type or sponsor. Limited by scope (superiority-only) and sampling 50 trials for manual-audit comparison as part of validation. |
| Submission/publication funnel unobserved | `+` | High. The primary inferential limit. The metric cannot distinguish "journal rejects nulls" from "journal receives few null submissions." This is named explicitly in the what-it-claims section. |
| Risk model underspecification | `+` or `-` | Unknown. If covariates fail to capture "importance," elite journals' null deficit gets misread as selectivity when it may reflect unobserved pivotality. Leave-one-out covariate analysis quantifies sensitivity. |
| Registered ecology itself is selected | `-` | Moderate. Global RCT pool > CT.gov pool. Base rate from CT.gov is not the global base rate. Understates deviation at any venue not drawing primarily from CT.gov-obligated trials. |

## What a manual audit looks like (validation add-on)

A random stratified sample of 50 oncology superiority RCTs across 5 venues, hand-labeled by a clinical trialist for:

- Primary outcome extraction correctness vs. `extract_gt.py`
- Covariate correctness (especially endpoint type, novelty, line of therapy)
- Agreement between registered primary and published primary

Reported as a per-feature error rate with 95% CIs. Inclusion in published methodology page. Budget: ~1 day of one trialist's time.

## Timeline — revised (codex r1 finding 7 addressed)

- Week 1: extend CT.gov + PubMed pipeline to oncology subset, covariate extraction.
- Week 2: hierarchical model in Stan/PyMC, initial fit, calibration diagnostics.
- Week 3: validation runs (temporal holdout, subgroup calibration, covariate leave-one-out, prior sensitivity).
- Week 4: manual audit of 50 trials with clinical trialist.
- Week 5: display layer (Astro), per-cell pages, methodology page, data export.
- Week 6: internal review with biostatistician + clinical trialist.
- Week 7: revise based on review.
- Week 8: decision on public release — as pilot methods paper or preprint, with institutional host attached.

Not a consumer launch timeline. A methods pilot timeline.

## Open design questions

1. **Stan vs. PyMC**. Stan is the gold-standard for Bayesian publication; PyMC is faster to iterate. Default: prototype in PyMC, re-fit in Stan for publication.
2. **Covariate missing-ness**. Indicator variables for missing are the simplest approach; multiple imputation is more defensible but requires more engineering. MVP: indicators. Publication: MI.
3. **Institutional host**. Non-technical work stream. Parallel to build, not serial.
4. **Clinical trialist collaborator**. Needed for covariate definitions (endpoint objectivity, line-of-therapy coding), manual audit, and face-validity review. Named collaborator before public release.

## What this is NOT

- Not a replacement for peer review.
- Not a ranking of journal quality.
- Not a consumer product at MVP. A methods pilot for internal and expert review first.
- Not an enforcement tool.
- Not a causal claim.

## Single highest-risk design decision (codex r1 flagged)

Collapsing an unobserved selection process (submission → editorial decision → publication) into a venue-level adjusted score with CT.gov covariates is the core bet. If the risk model fails to capture trial "importance" or "pivotality," elite-journal null deficits get misread as selectivity when they may reflect unobserved pre-submission selection. The covariate leave-one-out sensitivity analysis and manual audit are the primary defenses against this failure mode. If those show instability, the product shape needs to shrink further — possibly to purely descriptive per-journal trial-portfolio summaries without any deviation metric.
