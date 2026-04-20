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
- Wrote `PREREGISTRATION.md`. Pre-declared:
  - Primary hypothesis: LLM-classified positive/null ratio agrees with human labels on held-out sample at ≥ 80% weighted accuracy.
  - Sample: 20 authors × 30 papers each = 600 abstracts; 10% (60 papers) ground-truth labeled.
  - Decision rule table for what ship / don't ship / pivot looks like at different accuracy bands.
  - Stopping rule: no peeking until all 600 classifications complete.
  - Commitment to publish the full result regardless of outcome.
- Deferred until after preregistration is adversarially reviewed:
  - Writing the classifier prompt (`classifier_prompt.md`)
  - Committing the author list (`authors.txt`)
  - Collecting ground truth (`ground_truth.csv`)

**Intent for next session:**
- Volley `PREREGISTRATION.md` with codex for adversarial review. Apply any accepted corrections before finalizing the commit.
- Write `classifier_prompt.md` and commit it.
- Commit `authors.txt` with the pre-declared sample.
- Begin human labeling of the 60-paper ground truth subset before running the classifier.

**Practice-what-you-preach check:**
- ✓ Pre-registration written before any experimentation.
- ✓ Decision rules declared before data is seen.
- ✓ Commitment to publish all outcomes, including failure.
- ✓ Work log started on day one.
- ✓ Code and data will be in a public repo.

The same protocol the *Science on Trial* post demanded of science is being applied here.
