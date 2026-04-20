# null-flex

Replace author names with their positive/null ratio.

## The idea

Scientific credibility currently flows from credentials: institution, journal, citation count. The post [*Science on Trial*](https://june.kim/2026-04-19-science-on-trial) argues this is appeal to authority dressed up as evidence.

A better signal: the author's positive-to-null publication ratio.

- A scientist with a 100% positive rate is either omniscient (impossible) or filtering. Suspicious.
- A scientist with a 0.60 positive rate is publishing what they find, not what the filter accepts. Trustworthy.
- A scientist whose ratio is unknown because they never publish nulls? Unknown.

Credentials say "trust me because of where I am." A ratio says "trust me because here is what I've actually reported, filter-adjusted."

## The provocation

Replace author names in citations, byline, and search results with their ratio.

- **Before**: *Smith et al. (Harvard, 2023), Nature, 1,240 citations.*
- **After**: *[0.58 positive, n=31] (2023), venue hidden, raw paper link.*

The reader loses the institutional halo. They keep the track record.

## What this repo will build

1. **Data ingestion**: pull author publication records from OpenAlex / Semantic Scholar / ORCID.
2. **Positive/null classifier**: score each paper's primary pre-registered hypothesis outcome. Start crude (keyword + LLM), refine over time.
3. **Ratio computation**: `(positive findings) / (total published studies)`, with confidence intervals for small-n authors.
4. **Browser extension**: annotate citations on Google Scholar, PubMed, arXiv with the author's ratio. Optional "hide names, show ratios only" mode.
5. **Validation study**: do authors with healthier ratios have higher replication rates on their positive findings? Use Many Labs / RPCB / OSC 2015 data to test.

## Known problems, solvable

- **What counts as "positive"?** Primary pre-registered hypothesis confirmed at pre-declared threshold. Everything else = null.
- **Field base-rate differences.** Particle physics expects null; clinical trials expect positive. Flag context or normalize by field.
- **Small-n noise.** New researchers have high-variance ratios. Use Bayesian priors or minimum-n thresholds.
- **Gaming.** Padding with meaningless nulls. Hard to prevent perfectly, but cost structure favors honesty over cheating compared to positive-inflation.

## Why this might matter

If the ratio becomes visible at the point of citation, three downstream effects:

1. Readers get a calibrated signal where they currently have none.
2. Researchers start publishing nulls to maintain defensible ratios.
3. The status system inverts: a 100% positive rate becomes embarrassing, a healthy ratio becomes the flex.

The goal isn't replacing institutional credentialing overnight. It's giving sophisticated readers a parallel channel, building from there.

## Status

Notes only. No code yet.
