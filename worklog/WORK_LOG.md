# Work Log

## 2026-04-19

### 20:00 — Repo init

`git init` in `~/Documents/null-flex/`. Wrote `README.md` (the idea: replace author names with positive/null ratio at citation time) and `FEASIBILITY.md` (data access verified: OpenAlex returns 1,130 Gelman works with abstracts via inverted index; OSF has 262,935 public registrations; ClinicalTrials.gov, Semantic Scholar, PubMed E-utilities all known-free).

Commit `fb10e39`: initial README + feasibility pilot.

### 20:40 — First preregistration draft

Wrote `PREREGISTRATION.md` with a primary hypothesis at 80% weighted accuracy on a 60-paper ground-truth sample, 20-author mix including handpicked "aggressive" and "transparent" strata, decision rule table including a "ship prototype" tier at ≥90%. Wrote `WORKLOG.md` with Session 1 entry.

Commit `4ac20cb`: preregistration + work log.

### 21:05 — Codex adversarial review

Volleyed the preregistration with codex (GPT-5.4). Codex returned 25 findings. The substantive ones:

1. Primary outcome doesn't test the stated target (paper-level accuracy vs. author-level ratio error).
2. "Weighted accuracy" is recall, not accuracy.
3. Ratio formula undefined.
4. 80% threshold not tied to downstream error tolerance.
5. 60-paper sample underpowered (Wilson CI ±9pp at 80%).
6. Handpicked author strata poison external validity.
7. Single non-blinded labeler.
8. Input fields unspecified (LLM may use author/venue priors).
9. Retractions excluded contradicts trust-signal purpose.
10. No reserved held-out set for iteration.

### 21:30 — Preregistration revised

Applied 12 substantive revisions. Full list in `WORKLOG.md` (the narrative log). Scope narrowed to classifier feasibility only — no author-level trust-signal claim made from this MVP. Metric replaced with per-class precision AND recall floors ≥ 0.80 for positive and null. Author sample debiased to random-only (seed `20260419`). Sample of reference labels increased 60 → 100, stratified by preliminary class. "Ship prototype" decision removed; max outcome is "continue feasibility." Held-out set protection added for prompt iteration.

Commit `5a09fd9`: revise preregistration after codex volley.

### 22:00 — Classification-is-hard discussion

User: "i can see how it's hard to classify into neat buckets, even for humans." Discussed multi-study papers, mixed primary/secondary outcomes, effect-size-without-significance, methods-with-benchmark, pre-replication-era abstracts. Recognized: the codebook is the key artifact. The project reframes from "compute the true ratio" to "make the judgment calls visible, auditable, arguable."

### 22:10 — Prior art search

Surveyed existing work. Wrote `PRIOR_ART.md`. Closest precedent: **Fanelli 2010** — he hand-coded 2,434 papers with a "first explicitly stated testable hypothesis" rule. His scheme is directly adoptable. Other relevant neighbors: Boutron spin papers (~40% of null abstracts framed positively), Trialstreamer (clinical-trial outcome classifier, BERT-era), Scite (citation-context classification, commercial), p-curve / z-curve (distributional inference of true effects from published p-values without abstract classification).

### 22:17 — Adopted Fanelli's scheme as precedent

Updated `PREREGISTRATION.md` to explicitly adopt Fanelli's coding rule. `null-flex` extends his binary scheme minimally — his "negative" splits into our "null" and "ambiguous"; we add "non-testing" for papers he excluded. Credit assigned in both `PRIOR_ART.md` and (pending) `CODEBOOK.md`.

**Next session:**
- Write `CODEBOOK.md` based on Fanelli's rule + extensions
- Write `classifier_prompt.md`
- Write `model_config.json`
- Pull 20 random OpenAlex authors with seed `20260419`, commit `authors.txt`
- Pull 15 papers per author, commit `papers.csv`
- Stratify and label 100 reference papers, commit `reference_labels.csv`
