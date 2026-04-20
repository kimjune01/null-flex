"""
sample_trials.py

Pull eligible trials from ClinicalTrials.gov API v2, cache the raw JSON
snapshot, extract required fields, and produce:
  - trials_raw.jsonl: one trial JSON per line (the snapshot)
  - trials.csv: eligible trials with key fields for inspection
  - sample_order.csv: first 2,000 trials of a seeded uniform shuffle

Eligibility (per PREREGISTRATION.md):
  - OverallStatus = "COMPLETED"
  - hasResults = true
  - study_first_posted_date < start_date (prospective registration)
  - at least one primary outcome defined
  - extract_gt.py returns met or not_met (not excluded)
  - has an English-language published paper linked via PubMed PMID

Uses only stdlib (urllib, csv, json, random, time). No third-party deps.

PubMed abstract is fetched via NCBI E-utilities in build_input.py; here
we only verify a PMID reference exists in the trial record.
"""

import csv
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request

import extract_gt

CT_API_BASE = 'https://clinicaltrials.gov/api/v2/studies'
SEED = 20260419
SAMPLE_N = 2000
PAGE_SIZE = 1000


def _fetch_page(query_params, page_token=None):
    params = dict(query_params)
    if page_token:
        params['pageToken'] = page_token
    url = CT_API_BASE + '?' + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as exc:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError('unreachable')


def fetch_all_trials(raw_out_path):
    """
    Query the CT.gov API for completed trials with results and cache
    every trial JSON to raw_out_path (jsonl). Returns the snapshot
    timestamp and total count written.
    """
    # Filter for interventional RCTs with results.
    # filter.advanced uses CT.gov's area-filter syntax.
    query_params = {
        'filter.overallStatus': 'COMPLETED',
        'filter.advanced': (
            'AREA[HasResults]true AND AREA[StudyType]Interventional '
            'AND AREA[DesignAllocation]Randomized'
        ),
        'pageSize': str(PAGE_SIZE),
        'format': 'json',
        # No `fields` filter: fetch full records so extract_gt can see
        # outcome analyses, p-values, CI bounds, and non-inferiority
        # margins. The full record is our snapshot.
    }
    snapshot_ts = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    n = 0
    next_token = None
    with open(raw_out_path, 'w') as fout:
        while True:
            page = _fetch_page(query_params, next_token)
            studies = page.get('studies') or []
            for s in studies:
                fout.write(json.dumps(s) + '\n')
                n += 1
            next_token = page.get('nextPageToken')
            if not next_token:
                break
    return snapshot_ts, n


def _parse_date(date_obj):
    """CT.gov date fields come as {'date': 'YYYY-MM-DD', 'type': '...'}
    or sometimes as YYYY-MM or YYYY. Returns a tuple comparable by year,
    month, day, with defaults."""
    if not date_obj:
        return None
    date_str = date_obj.get('date') if isinstance(date_obj, dict) else date_obj
    if not date_str:
        return None
    parts = str(date_str).split('-')
    y = int(parts[0]) if len(parts) >= 1 else 0
    m = int(parts[1]) if len(parts) >= 2 else 1
    d = int(parts[2]) if len(parts) >= 3 else 1
    return (y, m, d)


def _is_eligible(trial):
    """Return (True, label) if trial passes all eligibility filters, else
    (False, reason). Also returns the extract_gt label when applicable."""
    protocol = trial.get('protocolSection', {}) or {}
    status = (protocol.get('statusModule') or {})
    if (status.get('overallStatus') or '').upper() != 'COMPLETED':
        return False, 'not completed', None
    if not trial.get('hasResults', status.get('resultsPosted')):
        # Two possible locations depending on API version
        if not status.get('resultsFirstPostDateStruct'):
            return False, 'no posted results', None

    # Prospective registration
    first_posted = _parse_date(status.get('studyFirstPostDateStruct'))
    start = _parse_date(status.get('startDateStruct'))
    if first_posted is None or start is None:
        return False, 'missing registration or start date', None
    if first_posted >= start:
        return False, 'retrospective registration', None

    # Has at least one primary outcome (per registration, not just results)
    outcomes_module = protocol.get('outcomesModule') or {}
    if not (outcomes_module.get('primaryOutcomes') or []):
        return False, 'no primary outcome registered', None

    # Has a PubMed-linked publication reference
    references_module = protocol.get('referencesModule') or {}
    references = references_module.get('references') or []
    has_pmid = any(r.get('pmid') for r in references)
    if not has_pmid:
        return False, 'no PubMed-linked reference', None

    # Ground truth must be classifiable (met or not_met)
    label, reason = extract_gt.classify_trial(trial)
    if label == 'excluded':
        return False, f'extract_gt: {reason}', None
    return True, 'eligible', label


def build_corpus(raw_in_path, trials_csv_path):
    """Read trials_raw.jsonl, filter for eligibility, write trials.csv
    with one row per eligible trial."""
    kept = 0
    with open(raw_in_path) as fin, open(trials_csv_path, 'w', newline='') as fout:
        writer = csv.writer(fout)
        writer.writerow(['nct_id', 'brief_title', 'official_title', 'gt_label', 'gt_reason'])
        for line in fin:
            trial = json.loads(line)
            eligible, reason, label = _is_eligible(trial)
            if not eligible:
                continue
            ident = (trial.get('protocolSection', {})
                         .get('identificationModule', {}))
            nct = ident.get('nctId', '')
            brief = ident.get('briefTitle', '')
            official = ident.get('officialTitle', '')
            # Re-compute label+reason for reporting
            label, gt_reason = extract_gt.classify_trial(trial)
            writer.writerow([nct, brief, official, label, gt_reason])
            kept += 1
    return kept


def write_sample_order(trials_csv_path, out_csv_path):
    """Uniform shuffle of eligible trials with fixed seed; first SAMPLE_N
    written to sample_order.csv (up to available)."""
    with open(trials_csv_path) as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)
    rng = random.Random(SEED)
    rng.shuffle(rows)
    rows = rows[:SAMPLE_N]
    with open(out_csv_path, 'w', newline='') as fout:
        writer = csv.writer(fout)
        writer.writerow(['order_index', 'nct_id'])
        for i, row in enumerate(rows):
            writer.writerow([i, row[0]])
    return len(rows)


def main():
    raw_path = 'trials_raw.jsonl'
    csv_path = 'trials.csv'
    order_path = 'sample_order.csv'
    snapshot_meta = 'snapshot.json'

    if not os.path.exists(raw_path):
        sys.stderr.write('Fetching CT.gov snapshot (may take several minutes)...\n')
        ts, n = fetch_all_trials(raw_path)
        with open(snapshot_meta, 'w') as f:
            json.dump({'timestamp': ts, 'total_fetched': n, 'api': CT_API_BASE}, f, indent=2)
        sys.stderr.write(f'Fetched {n} trials at {ts}\n')
    else:
        sys.stderr.write(f'Using existing {raw_path}\n')

    n_eligible = build_corpus(raw_path, csv_path)
    sys.stderr.write(f'Wrote {n_eligible} eligible trials to {csv_path}\n')

    if n_eligible < SAMPLE_N:
        sys.stderr.write(f'WARNING: only {n_eligible} eligible trials, less than SAMPLE_N={SAMPLE_N}\n')

    n_sampled = write_sample_order(csv_path, order_path)
    sys.stderr.write(f'Wrote {n_sampled} sampled NCT IDs to {order_path} with seed={SEED}\n')


if __name__ == '__main__':
    main()
