"""
filter_abstracts.py

Eligibility preflight: for every NCT in trials.csv, verify the linked
PubMed PMID actually returns an abstract. Drop trials whose PMID has no
retrievable abstract, rewrite trials.csv, regenerate sample_order.csv
with the same seed.

Run this once after sample_trials.py and before build_input.py. Caches
abstracts in pubmed_cache/ so build_input.py reuses them.
"""

import csv
import json
import random
import sys

from build_input import get_abstract, _first_pmid_for_trial

SEED = 20260419
SAMPLE_N = 2000

TRIALS_CSV = 'trials.csv'
SAMPLE_ORDER = 'sample_order.csv'
TRIALS_RAW = 'trials_raw.jsonl'
DROPPED_LOG = 'dropped_no_abstract.csv'


def load_trials_by_nct():
    by_nct = {}
    with open(TRIALS_RAW) as f:
        for line in f:
            t = json.loads(line)
            nct = (t.get('protocolSection', {})
                    .get('identificationModule', {})
                    .get('nctId', ''))
            if nct:
                by_nct[nct] = t
    return by_nct


def main():
    trials_by_nct = load_trials_by_nct()

    with open(TRIALS_CSV) as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    kept = []
    dropped = []
    for i, row in enumerate(rows):
        nct = row[0]
        trial = trials_by_nct.get(nct)
        if trial is None:
            dropped.append((nct, 'no raw trial record'))
            continue
        pmid = _first_pmid_for_trial(trial)
        if not pmid:
            dropped.append((nct, 'no PMID'))
            continue
        try:
            abstract = get_abstract(pmid)
        except Exception as exc:
            dropped.append((nct, f'fetch error: {type(exc).__name__}'))
            continue
        if not abstract:
            dropped.append((nct, f'no abstract for PMID {pmid}'))
            continue
        kept.append(row)
        if (len(kept) + len(dropped)) % 100 == 0:
            sys.stderr.write(
                f'progress: {len(kept)} kept, {len(dropped)} dropped '
                f'({len(kept) + len(dropped)}/{len(rows)})\n'
            )

    sys.stderr.write(f'final: kept={len(kept)} dropped={len(dropped)}\n')

    with open(TRIALS_CSV, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in kept:
            w.writerow(r)

    with open(DROPPED_LOG, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['nct_id', 'reason'])
        for nct, reason in dropped:
            w.writerow([nct, reason])

    # Regenerate sample_order.csv with the same seed, on the filtered set.
    rng = random.Random(SEED)
    rng.shuffle(kept)
    kept_sample = kept[:SAMPLE_N]
    with open(SAMPLE_ORDER, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['order_index', 'nct_id'])
        for i, r in enumerate(kept_sample):
            w.writerow([i, r[0]])
    sys.stderr.write(f'wrote sample_order.csv with {len(kept_sample)} NCTs\n')


if __name__ == '__main__':
    main()
