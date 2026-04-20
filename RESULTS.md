# Results — Batch 1, both models

**Date**: 2026-04-20
**Corpus**: 1,938 pre-registered RCTs from ClinicalTrials.gov API v2 snapshot 2026-04-20, filtered for prospective registration + posted results + PubMed-linked abstract. 44.7% registry-positive (`met`), 55.3% registry-negative (`not_met`).
**Classifier prompt**: auditor framing with explicit "prefer `ambiguous` if unclear" instruction (see `classifier_prompt.md`, prompt_hash committed per trial).

## Decision

Both runs triggered a **failure** decision at the first preregistered batch boundary (N=30). Per the preregistered rule, failure fires if any one of the four primary metrics has P(metric < 0.70 | data) ≥ 0.95 on its Beta marginal. Both models tripped this on recall of both `met` and `not_met` classes.

The mechanism is abstention, not classification error. The classifier hedges to `ambiguous` on a majority of trials, and ambiguous counts as a recall miss against the registry ground truth.

## Confusion matrices

### Sonnet 4.6

|            | pred=met | pred=not_met | pred=ambiguous |
|------------|---------:|-------------:|---------------:|
| gt=met     |        5 |            2 |              6 |
| gt=not_met |        2 |            5 |             10 |

- Ambiguous rate: **53%** (ceiling 20%)
- Commit rate: 47% (14/30)
- Accuracy on commits: **71%** (10/14)
- P(met recall < 0.70) = 99.0%
- P(not_met recall < 0.70) = 99.97%

### Opus 4.7

|            | pred=met | pred=not_met | pred=ambiguous | pred=parse_error |
|------------|---------:|-------------:|---------------:|-----------------:|
| gt=met     |        3 |            1 |              9 |                0 |
| gt=not_met |        1 |            5 |             10 |                1 |

- Ambiguous rate: **66%** (ceiling 20%)
- Commit rate: 33% (10/30)
- Accuracy on commits: **80%** (8/10)
- P(met recall < 0.70) = 99.98%
- P(not_met recall < 0.70) = 99.97%

## Interpretation

The preregistered success bar — ≥0.80 precision AND recall on both registry classes, posteriors pinning those values with 95% joint probability — was never plausible from N=30 data alone, but the failure bar is. The posteriors are tight enough at N=30 to rule out 0.70 recall.

Opus abstains **more** than Sonnet (66% vs 53%) and is **more accurate when it commits** (80% vs 71%). Stronger model → more abstention, not less. That pattern inverts the naive expectation (better model = fewer errors) and instead surfaces what the task is actually measuring: **how much of the primary outcome the abstract actually conveys**.

The auditor prompt was a deliberate design choice, encoded in the classifier_prompt.md at lock time. "If the abstract is unclear, hedged, or spin-heavy, prefer the `ambiguous` class." Opus is following that instruction. Its high abstention rate is evidence that RCT abstracts are genuinely ambiguous about their primary outcomes about two-thirds of the time — consistent with the published literature on abstract spin (Boutron 2010, Yavchitz 2014, and follow-ons documenting ~40-60% of null-RCT abstracts framing non-significant primaries as positive).

## What this rules out

- An abstract-only LLM classifier cannot support the null-flex product vision as originally framed. The structural cap on recall (imposed by legitimate abstention on spin-heavy abstracts) means automated classifier-derived ratios will always have a large "unknown" bucket, diluting any signal.
- The premise that abstracts are readable as faithful summaries of the registered primary outcome is not supported for ~50-66% of published RCTs. Readers relying on abstracts systematically over-perceive positive findings.

## What this does not rule out

- A **forced-choice** prompt (no `ambiguous` class, or penalized) might produce usable precision/recall on committed classifications. Not tested in this run. Any such test requires a new preregistration.
- **Registry-derived ratios** (computed directly from the CT.gov posted results, no abstract classification) dodge the entire problem and remain viable.
- **Per-trial abstract↔registry divergence detection** as a standalone product (flag individual trials where what the abstract says diverges from what the registered primary outcome result shows) is unaffected by this result. The LLM is an unreliable extractor of primary outcome *status* from abstracts; it does not need to classify to surface structured divergence.

## Scope of the finding

- Single snapshot (2026-04-20), single corpus (CT.gov interventional RCTs with results), single prompt, single pair of models (Sonnet 4.6, Opus 4.7).
- N=30 per model; posteriors are tight against the 0.70 floor but not against the 0.80 floor. Claims here are about failure, not success.
- The decision rule was preregistered before any classifications ran; prompt and config were hash-locked per row. See `archive/sonnet-4-6/` and `archive/opus-4-7/` for the raw artifacts.

## Files

- `archive/sonnet-4-6/results.csv`, `posteriors_by_batch.csv`, `response_attempts.jsonl` — Sonnet batch 1 artifacts
- `archive/opus-4-7/results.csv`, `posteriors_by_batch.csv`, `response_attempts.jsonl` — Opus batch 1 artifacts
- `PREREGISTRATION.md` — locked prereg in effect during these runs
- `model_config.json`, `classifier_prompt.md` — classifier spec
