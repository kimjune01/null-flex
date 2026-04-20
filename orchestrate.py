"""
orchestrate.py

Drive one batch at a time per the preregistered schedule.

For each batch boundary:
  1. Run run_classifier.py --batch N
  2. Verify completeness: every order_index in [0, upper) has a results.csv row.
  3. Run score.py --batch N --at upper
  4. Read decision; stop on success/failure/pipeline_futility/stat_futility.

Usage:
  python orchestrate.py              # run from the first incomplete batch
  python orchestrate.py --dry-run    # show what would run, no API calls
"""

import argparse
import csv
import json
import os
import subprocess
import sys


BATCH_SIZES = [30, 50, 50, 50]
LATER_BATCH_SIZE = 100
HARD_CAP = 2000
RESULTS_PATH = 'results.csv'
POSTERIORS_PATH = 'posteriors_by_batch.csv'
TERMINAL_DECISIONS = ('success', 'failure', 'pipeline_futility',
                      'stat_futility', 'indeterminate')


def batch_boundaries():
    bounds = []
    cum = 0
    for sz in BATCH_SIZES:
        cum += sz
        bounds.append(cum)
    while cum < HARD_CAP:
        cum = min(cum + LATER_BATCH_SIZE, HARD_CAP)
        bounds.append(cum)
    return bounds


def completed_indices():
    if not os.path.exists(RESULTS_PATH):
        return set()
    done = set()
    with open(RESULTS_PATH) as f:
        for r in csv.DictReader(f):
            done.add(int(r['order_index']))
    return done


def check_prior_terminal_decision():
    """Abort resumption if posteriors_by_batch.csv already records a terminal
    decision — re-running would classify past the stop rule."""
    if not os.path.exists(POSTERIORS_PATH):
        return
    with open(POSTERIORS_PATH) as f:
        for r in csv.DictReader(f):
            if r.get('decision') in TERMINAL_DECISIONS:
                raise RuntimeError(
                    f'prior terminal decision recorded at '
                    f'n_observed={r["n_observed"]}: {r["decision"]}. '
                    f'Experiment is stopped. Remove or archive '
                    f'{POSTERIORS_PATH} to start a new run.'
                )


def verify_contiguous(done, upper):
    missing = [i for i in range(upper) if i not in done]
    if missing:
        raise RuntimeError(
            f'results.csv missing {len(missing)} trials below order_index={upper}: '
            f'first few: {missing[:10]}. Per prereg, all batches must be contiguous. '
            f'Run: python run_classifier.py --resume'
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--python', default=sys.executable)
    args = ap.parse_args()

    check_prior_terminal_decision()
    bounds = batch_boundaries()
    done = completed_indices()
    max_complete = 0
    for b in bounds:
        if all(i in done for i in range(b)):
            max_complete = b
        else:
            break

    start_batch_idx = next(
        (i for i, b in enumerate(bounds) if b > max_complete), None
    )
    if start_batch_idx is None:
        print('all batches complete (or hard cap reached)')
        return

    for i in range(start_batch_idx, len(bounds)):
        batch_num = i + 1
        upper = bounds[i]
        lower = 0 if i == 0 else bounds[i - 1]
        print(f'--- batch {batch_num}: trials [{lower}, {upper}) ---')
        if args.dry_run:
            continue

        subprocess.check_call(
            [args.python, 'run_classifier.py', '--batch', str(batch_num)]
        )

        done_after = completed_indices()
        verify_contiguous(done_after, upper)

        result = subprocess.run(
            [args.python, 'score.py', '--batch', str(batch_num), '--at', str(upper)],
            capture_output=True, text=True, check=True,
        )
        sys.stdout.write(result.stdout)
        state = json.loads(result.stdout)
        decision = state.get('decision')
        if decision in ('success', 'failure', 'pipeline_futility', 'stat_futility'):
            print(f'stopping: decision={decision}')
            return

    print('hit hard cap N=2000 without decision: indeterminate')


if __name__ == '__main__':
    main()
