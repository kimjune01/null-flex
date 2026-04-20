# Prior art

Nobody has built the author-level positive/null ratio at citation time. Plenty of adjacent work exists. This file names the closest precedents, what each contributes, and where null-flex extends them.

## Directly relevant

### Fanelli (2010, 2012) — primary precedent

- **Papers**:
  - Fanelli D. 2010. "'Positive' results increase down the Hierarchy of the Sciences." *PLOS ONE* 5(4):e10068. [DOI](https://doi.org/10.1371/journal.pone.0010068)
  - Fanelli D. 2012. "Negative results are disappearing from most disciplines and countries." *Scientometrics* 90:891–904. [DOI](https://doi.org/10.1007/s11192-011-0494-7)
- **What he did**: hand-coded 2,434 papers across 20 disciplines as **positive** or **negative** based on whether the authors claimed their first stated hypothesis was supported.
- **His coding rule** (verbatim from his supplementary material):
  1. Read title, abstract, and conclusion.
  2. Identify the **first explicitly stated testable hypothesis**.
  3. Classify as **positive** if the authors claim the hypothesis was supported (including partially), **negative** if they claim it was not supported.
  4. Papers without a testable hypothesis are excluded.
- **Why it matters**: this is the single most directly applicable prior work. He established that per-paper binary coding is feasible at scale, by one human coder, on diverse disciplines. null-flex is his coding procedure, automated, applied per-author, displayed at citation time.
- **What null-flex extends**:
  - Four classes instead of two (splits ambiguous from null, adds non-testing).
  - LLM-automated rather than manual.
  - Per-author aggregation.
  - Public, live display rather than static analysis.

**Action**: adopt Fanelli's "first testable hypothesis" rule as the core of the null-flex codebook. Credit him explicitly in `CODEBOOK.md`.

### Boutron et al. — abstract spin

- **Papers**:
  - Boutron I, Dutton S, Ravaud P, Altman DG. 2010. "Reporting and interpretation of randomized controlled trials with statistically nonsignificant results for primary outcomes." *JAMA* 303:2058–64.
  - Boutron I, Altman DG, Hopewell S, Vera-Badillo F, Tannock I, Ravaud P. 2014. "Impact of spin in the abstracts of articles reporting results of randomized controlled trials in the field of cancer." *J Clin Oncol* 32:4120–6.
- **What they did**: trained coders classified 72 RCT abstracts with non-significant primary outcomes and found **~40% were framed positively anyway**. Built a taxonomy of spin types.
- **Why it matters for null-flex**: this is the gaming problem in empirical form. An abstract-only classifier will match author rhetoric, not underlying integrity. Fanelli's scheme partly handles this by requiring claims about the first hypothesis, but it cannot fully distinguish "reports null honestly" from "spins null as partial positive."
- **What null-flex inherits**: the awareness that abstracts overstate. Future versions should flag spin-adjacent language patterns and apply a penalty, or cross-reference pre-registrations for ground truth.

### Trialstreamer (Marshall, Wallace, and colleagues)

- **Site**: https://trialstreamer.ieai.robotreviewer.net/
- **What it is**: NLP pipeline that extracts PICO (Population, Intervention, Comparator, Outcomes) from clinical-trial abstracts plus an outcome-direction classifier. BERT-era architecture.
- **Paper**: Marshall IJ et al. 2020. "Trialstreamer: A living, automatically updated database of clinical trial reports." *Journal of the American Medical Informatics Association* 27:1903–12.
- **Why it matters**: the closest existing automated positive/null classifier, restricted to clinical trials. Open source, validated, academic.
- **What null-flex differs on**: not restricted to RCTs; consumer-facing UI rather than database; LLM-based rather than fine-tuned BERT.

### Scite.ai

- **Site**: https://scite.ai/
- **What it is**: commercial tool that classifies **citation contexts** as *supporting*, *mentioning*, or *contrasting*, and aggregates per-paper.
- **Why it matters**: solves an adjacent problem: "how does the downstream literature treat this paper." Our problem is upstream: "what does this paper itself claim." But the labeling infrastructure and the underlying ML classifier are the closest commercial precedent.
- **What null-flex differs on**: per-paper classification (not per-citation); authorial-ratio aggregation rather than citation-score aggregation; output at citation time, not in a separate product.

### P-curve / Z-curve / P-uniform

- **P-curve**: Simonsohn U, Nelson LD, Simmons JP. 2014. "P-curve: A key to the file-drawer." *J Exp Psychol Gen* 143:534–47.
- **Z-curve 2.0**: Bartoš F, Schimmack U. 2022. "Z-Curve 2.0: Estimating Replication Rates and Discovery Rates." *Meta-Psychology* 6.
- **P-uniform**: van Assen MA et al. 2015. *Psychol Methods* 20:293–309.
- **What they do**: take a collection of published p-values and infer the distribution of true effects — specifically, estimate how much of the observed positive literature reflects real findings vs. file-drawering or p-hacking.
- **Why it matters for null-flex**: an alternative route to the same destination. If we have an author's set of reported p-values, p-curve gives an estimate of the author's discovery rate (true positive rate) *without requiring abstract classification at all*. The ratio becomes: "of this author's published positives, how many are real under p-curve's distributional assumptions."
- **What null-flex might do instead**: compute **both** (a) Fanelli-style abstract-class ratios and (b) p-curve / z-curve estimates of an author's true-positive rate, and display them together. Disagreement between them is diagnostic.

## Adjacent

### Cochrane RobotReviewer

- **Site**: https://www.robotreviewer.net/
- Automated systematic-review assistant. Extracts PICO + risk of bias from RCT abstracts and full texts. Fine-tuned language models (pre-LLM era and now LLM-augmented).
- Relevance: the most mature academic automation of the scientific-paper-classification problem. Similar pipeline shape, restricted to RCTs.

### SciScore / Rigor and Transparency Index

- **Site**: https://sciscore.com/
- Extracts indicators of methodological rigor from papers: power analysis, blinding, randomization, pre-registration mention, data availability.
- Relevance: a rigor score rather than a positive/null ratio. A future version of null-flex might pair the ratio with a SciScore-style rigor indicator.

### Elicit, Consensus, Scite (Search layer)

- LLM-powered scientific search products. Elicit extracts structured findings from papers; Consensus summarizes claim-level agreement across a literature; Scite provides the citation-context classifications described above.
- Relevance: commercial tools operating in the same space. None currently expose per-author positive/null ratios.

### EvidenceMap, EBM-NLP

- NLM and academic projects to extract structured evidence from clinical abstracts.
- Relevance: similar shape, medical-only, not consumer-facing.

## LLM-based evidence extraction (2022–present)

Recent surge of papers using GPT-3.5/4 and now Claude for:
- Systematic review screening (LLM as first-pass reviewer) — Wang et al. 2023, Khraisha et al. 2024, etc.
- Risk of bias coding — Cochrane has experimented.
- Outcome extraction from abstracts — multiple 2024 preprints.

Findings across this literature:
- LLMs are **comparable to human coders** on surface-level extraction (PICO, presence of blinding).
- LLMs are **worse than humans** on deep judgment tasks (whether a specific risk-of-bias domain is satisfied given the specific trial design).
- Prompt engineering matters a lot. Codebook-style prompts outperform zero-shot significantly.
- Model version and temperature affect reproducibility; most papers pin version.

Relevance: validates that the null-flex approach is feasible but that "LLM as classifier" is not a solved problem. Prompt design and codebook quality are load-bearing.

## What null-flex adds

1. **Per-author aggregation** of abstract-level labels into a ratio with credible intervals.
2. **Live display at citation time** via browser extension or annotation layer.
3. **Public codebook + prompt + model config + raw outputs**. Not a closed academic tool or a commercial product.
4. **Explicit uncertainty**. Ratios shown with CIs; gaming-audit results published.
5. **Multi-method validation**. Cross-reference abstract labels with p-curve estimates and OSF pre-registration outcomes where available.

Nobody is doing all five. Parts of each exist; the combination is the novel thing.

## Action items for this project

- [x] Read Fanelli 2010 supplementary material for exact coding rules
- [ ] Adopt Fanelli's "first testable hypothesis" rule in `CODEBOOK.md` with explicit credit
- [ ] Review Trialstreamer's open-source classifier for lessons on BERT-vs-LLM tradeoffs
- [ ] Add p-curve estimate as a secondary output alongside abstract-classification ratio
- [ ] Cross-reference Scite citation-context labels for downstream validation (optional)
- [ ] Write gaming audit following Boutron spin taxonomy

## Not prior art, not claimed as such

- Replication projects (Many Labs, RPCB, OSC 2015): not classifiers, but downstream validation data.
- Retraction Watch: not a classifier, but input data for author penalty calculation.
- AllTrials / clinical trial registration advocacy: policy, not measurement.
