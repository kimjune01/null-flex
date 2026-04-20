# Feasibility pilot: data accessibility

Question: can we actually build an author positive/null ratio? What data exists, what's free, what's missing?

## Verified accessible

### 1. OpenAlex — author publication records ✓

- **Endpoint**: `https://api.openalex.org/`
- **Auth**: none. Rate-limited but generous (100k requests/day with polite pool).
- **Coverage**: 260M+ works, all disciplines, backfilled to 19th century.
- **Tested query**: `GET /authors?search=Andrew%20Gelman` returned Gelman (A5074093929) with **1,130 works / 127,049 citations**.
- **Fields per author**: `works_count`, `cited_by_count`, `affiliations`, `orcid`, `works_api_url`.
- **Fields per work**: `id`, `title`, `abstract_inverted_index`, `publication_year`, `type`, `authorships`, `referenced_works`, `related_works`, `open_access`.

Abstracts are stored as inverted indexes (word → positions) and reconstruct cleanly. Gelman's 1992 Gibbs-sampler paper reconstructed in full from the API response.

### 2. OpenAlex — type breakdown ✓

Gelman's 1,130 works by type (via `group-by=type`):

| Type | Count |
|---|---|
| article | 439 |
| dataset | 382 |
| preprint | 113 |
| book-chapter | 108 |
| book | 37 |
| letter / other / report / editorial / etc. | ~50 |

The filterable population for positive/null classification is **~552** (articles + preprints). The rest are datasets, chapters, books, non-research output.

### 3. OSF registrations ✓

- **Endpoint**: `https://api.osf.io/v2/registrations/`
- **Auth**: none for public data.
- **Coverage**: **262,935 public pre-registrations** (as of April 2026).
- **Fields**: title, description, tags, date_registered, registration_schema.
- This is the gold-standard ground truth for "here's the pre-registered hypothesis."

### 4. Other known-free sources (not tested yet, high confidence)

- **ClinicalTrials.gov API** — registered trials with primary/secondary outcomes + final results. Strong "positive/null" signal from outcomes section.
- **Semantic Scholar** (api.semanticscholar.org) — overlaps with OpenAlex, sometimes has tldr summaries.
- **PubMed E-utilities** — NIH API for biomedical papers. Retractions are flagged.
- **Retraction Watch database** — downloadable CSV, retraction status per DOI.

## What's missing / needs work

### 1. The positive/null classifier itself

No existing field flags a paper as positive-result or null-result. The classifier has to be built. Options:

- **LLM classification on abstracts**: feed "given this abstract, did the primary pre-registered hypothesis produce a statistically significant or practically meaningful effect?" Outputs: `positive | null | null_ambiguous | non_hypothesis_testing`.
- **Keyword heuristic**: phrases like "no significant difference," "failed to reject," "was not supported" in the abstract suggest null. Crude but fast.
- **Hybrid**: keyword pre-filter, LLM on ambiguous cases.
- **Pre-registration link**: if OSF/ClinicalTrials pre-registration exists, cross-reference outcome. Highest signal, smallest population.

### 2. Field base rates

An astronomer searching for exotic particles publishes nulls by default. A pharma researcher testing a known-effective drug publishes positives. Direct ratios are not comparable across fields. Need:

- Per-field positive-rate baselines
- Ratio expressed as "deviation from field baseline"
- Or: only compare within-field

### 3. Small-n noise

Early-career researchers with 5 papers have high-variance ratios. Fixes:

- Beta-binomial posterior with weak prior
- Confidence intervals (credible intervals) on display, not just point estimate
- Minimum-n threshold (e.g., n ≥ 10) before displaying ratio

### 4. Ground truth for validation

To test "does high null-ratio correlate with high replication rate of positives?" we need:

- Replication project results: Many Labs, RPCB, OSC 2015 (all downloadable)
- Map authors of replicated papers to their broader publication records via OpenAlex
- Compute per-author null-ratio on the author's full corpus minus the replication target
- Correlate with replication success

This is a few weeks of work, not months.

## Verdict

**Data is accessible.** Every primary source is free, open, and queryable without auth. The missing piece is the classifier itself, which is an LLM engineering problem rather than a data-access problem.

Minimum viable first experiment:

1. Pick 20 authors with known mixed track records (e.g., the Data Colada team, Nosek, Gelman, Carney, Cuddy, Ariely).
2. Pull their full OpenAlex publication records.
3. Classify each paper's abstract via LLM into `positive | null | ambiguous | non-testing`.
4. Compute ratio with credible interval.
5. Human-validate a sample (10%) to measure classifier accuracy.
6. Publish the ratios as a browser-extension prototype or static page.

If the classifier is good enough, scale. If not, iterate on the prompt or add pre-registration cross-referencing.

## Next

- [ ] Write classifier prompt and test on 30 abstracts with hand-labeled ground truth
- [ ] Pull sample author records (20 authors, ~20 papers each = 400 abstracts)
- [ ] Run classification, spot-check, compute ratios
- [ ] Decide: ship prototype or refine classifier
