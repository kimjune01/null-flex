"""
score.py

Score classifier outputs against registry ground truth per PREREGISTRATION.md.
Computes Beta marginal posteriors, Dirichlet posteriors, pipeline-failure
posterior, and evaluates the success/failure/futility decision rules.

Reads:
  results.csv         (from run_classifier.py)
  registry_gt.csv     (from extract_gt.py)
  sample_order.csv    (order defines batch boundaries)

Writes:
  posteriors_by_batch.csv   (upserted by n_observed)

Usage:
  python score.py                       # score everything at current N, print decision
  python score.py --at N                # as if only first N classifications were present
  python score.py --batch B             # derive seeds from batch number B (required
                                        # when the scoring is a prereg decision boundary)
"""

import argparse
import csv
import json
import os
import random
from collections import Counter

from futility import ppos_ppof  # must import cleanly; prereg-required module

RESULTS_PATH = 'results.csv'
GT_PATH = 'registry_gt.csv'
ORDER_PATH = 'sample_order.csv'
POSTERIORS_PATH = 'posteriors_by_batch.csv'

BATCH_SIZES = [30, 50, 50, 50]
LATER_BATCH_SIZE = 100
HARD_CAP = 1938

SUCCESS_METRIC_FLOOR = 0.80
FAILURE_METRIC_CEIL = 0.70
SUPPORT_MIN = 10
SUCCESS_JOINT_PROB = 0.95
FAILURE_MARGINAL_PROB = 0.95
AMBIGUOUS_RATE_CEIL = 0.20
MC_SAMPLES = 10_000
BURN_IN_FOR_FUTILITY = 150
FUTILITY_THRESHOLD = 0.10
PIPELINE_FUTILITY_WINDOW = 50
PIPELINE_FUTILITY_RATE = 0.30

VALID_CLASSES = ('met', 'not_met', 'ambiguous')
VALID_OUTCOMES = ('ok', 'parse_error', 'api_failure')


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


def batch_num_for(n_observed):
    """Return the 1-indexed batch whose upper bound equals n_observed, or None
    if n_observed is not on a boundary."""
    bounds = batch_boundaries()
    for i, b in enumerate(bounds, 1):
        if b == n_observed:
            return i
    return None


def load_order():
    rows = []
    with open(ORDER_PATH) as f:
        for r in csv.DictReader(f):
            rows.append((int(r['order_index']), r['nct_id']))
    rows.sort()
    indices = [i for i, _ in rows]
    ncts = [n for _, n in rows]
    if indices != list(range(len(indices))):
        raise RuntimeError(
            f'sample_order.csv order_index values must be exactly 0..{len(indices)-1}'
        )
    if len(set(ncts)) != len(ncts):
        raise RuntimeError('sample_order.csv contains duplicate NCT IDs')
    return rows


def validate_order_against_gt(order, gt):
    """Per prereg: sample_order.csv is constructed from eligible trials only;
    every NCT must have gt in {met, not_met}. An excluded or missing label
    would indicate upstream corpus corruption."""
    bad = []
    for order_index, nct in order:
        label = gt.get(nct)
        if label not in ('met', 'not_met'):
            bad.append((order_index, nct, label))
            if len(bad) >= 5:
                break
    if bad:
        raise RuntimeError(
            f'sample_order.csv contains trials with invalid gt: {bad}. '
            f'Every committed trial must be met or not_met. Regenerate '
            f'sample_order.csv from current gt.'
        )


def load_gt():
    gt = {}
    with open(GT_PATH) as f:
        for r in csv.DictReader(f):
            gt[r['nct_id']] = r['label']
    return gt


def load_results():
    rows = {}
    if not os.path.exists(RESULTS_PATH):
        return rows
    with open(RESULTS_PATH) as f:
        reader = csv.DictReader(f)
        for r in reader:
            idx = int(r['order_index'])
            if idx in rows:
                raise RuntimeError(f'results.csv duplicate order_index={idx}')
            outcome = r.get('outcome', '')
            if outcome not in VALID_OUTCOMES:
                raise RuntimeError(
                    f'results.csv order_index={idx}: unknown outcome {outcome!r}'
                )
            if outcome == 'ok' and r.get('class') not in VALID_CLASSES:
                raise RuntimeError(
                    f'results.csv order_index={idx}: ok outcome with invalid class {r.get("class")!r}'
                )
            rows[idx] = r
    return rows


def tally(order, gt, results, up_to_index):
    """Walk the first up_to_index entries, join to gt+results, compute counts.
    Trials with gt='excluded' are dropped entirely.

    Returns dict with:
      beta                    dict[(gt_class, metric) -> [tp, other]]
      dirichlet               dict[gt_class -> Counter over pred classes]
      gt_totals               Counter over gt class (includes pipeline failures;
                              used as the registry-class mix for precision calc)
      pipeline_failures, pipeline_successes   counts for pipeline-health posterior
      per_call_pipeline       list[bool] in order_index order over every classifier
                              call (ok=False, failure=True), for futility window scan
      total_considered        trials that passed gt eligibility and had a results row
      ambiguous_count         count of 'ambiguous' among ok outputs
    """
    dirichlet = {'met': Counter(), 'not_met': Counter()}
    beta = {
        ('met', 'precision'):     [0, 0],
        ('met', 'recall'):        [0, 0],
        ('not_met', 'precision'): [0, 0],
        ('not_met', 'recall'):    [0, 0],
    }
    gt_totals = Counter()
    pipeline_failures = 0
    pipeline_successes = 0
    per_call_pipeline = []
    total_considered = 0
    ambiguous_count = 0

    for order_index, nct in order[:up_to_index]:
        g = gt.get(nct)
        if g is None or g == 'excluded':
            continue
        res = results.get(order_index)
        if res is None:
            continue
        total_considered += 1
        outcome = res['outcome']
        if outcome in ('parse_error', 'api_failure'):
            pipeline_failures += 1
            per_call_pipeline.append(True)
            gt_totals[g] += 1
            if g in ('met', 'not_met'):
                beta[(g, 'recall')][1] += 1
            continue
        pipeline_successes += 1
        per_call_pipeline.append(False)
        gt_totals[g] += 1
        c = res['class']
        if c == 'ambiguous':
            ambiguous_count += 1
        if g in dirichlet:
            dirichlet[g][c] += 1
        if g == 'met' and c == 'met':
            beta[('met', 'precision')][0] += 1
            beta[('met', 'recall')][0] += 1
        elif g == 'met' and c == 'not_met':
            beta[('met', 'recall')][1] += 1
            beta[('not_met', 'precision')][1] += 1
        elif g == 'met' and c == 'ambiguous':
            beta[('met', 'recall')][1] += 1
        elif g == 'not_met' and c == 'not_met':
            beta[('not_met', 'precision')][0] += 1
            beta[('not_met', 'recall')][0] += 1
        elif g == 'not_met' and c == 'met':
            beta[('not_met', 'recall')][1] += 1
            beta[('met', 'precision')][1] += 1
        elif g == 'not_met' and c == 'ambiguous':
            beta[('not_met', 'recall')][1] += 1

    return {
        'beta': beta,
        'dirichlet': dirichlet,
        'gt_totals': gt_totals,
        'pipeline_failures': pipeline_failures,
        'pipeline_successes': pipeline_successes,
        'per_call_pipeline': per_call_pipeline,
        'total_considered': total_considered,
        'ambiguous_count': ambiguous_count,
    }


def beta_alpha_beta(counts):
    tp, other = counts
    return 0.5 + tp, 0.5 + other


def sample_beta(a, b, rng):
    x = rng.gammavariate(a, 1.0)
    y = rng.gammavariate(b, 1.0)
    return x / (x + y) if (x + y) > 0 else 0.0


def sample_dirichlet(alphas, rng):
    xs = [rng.gammavariate(a, 1.0) for a in alphas]
    s = sum(xs) or 1.0
    return [x / s for x in xs]


def marginal_failure_prob(counts, ceil_, rng, n_samples=MC_SAMPLES):
    a, b = beta_alpha_beta(counts)
    hits = 0
    for _ in range(n_samples):
        if sample_beta(a, b, rng) < ceil_:
            hits += 1
    return hits / n_samples


def joint_success_prob(dirichlet, gt_totals, pipeline_failures, pipeline_successes,
                       floor, rng, n_samples=MC_SAMPLES):
    """P(all four metrics >= floor | data). Uses gt_totals (including pipeline
    failures) as the registry-class mix for precision denominators."""
    met_counts = dirichlet['met']
    not_counts = dirichlet['not_met']
    met_alphas = [0.5 + met_counts.get(k, 0) for k in VALID_CLASSES]
    not_alphas = [0.5 + not_counts.get(k, 0) for k in VALID_CLASSES]
    pfa = 0.5 + pipeline_failures
    pfb = 0.5 + pipeline_successes

    total_gt = gt_totals['met'] + gt_totals['not_met']
    if total_gt == 0:
        return 0.0
    p_met = gt_totals['met'] / total_gt
    p_not = gt_totals['not_met'] / total_gt

    hits = 0
    for _ in range(n_samples):
        pm = sample_dirichlet(met_alphas, rng)
        pn = sample_dirichlet(not_alphas, rng)
        p_fail = sample_beta(pfa, pfb, rng)
        q = 1 - p_fail
        met_recall = q * pm[0]
        not_recall = q * pn[1]
        tp_m = p_met * q * pm[0]
        fp_m = p_not * q * pn[0]
        tp_n = p_not * q * pn[1]
        fp_n = p_met * q * pm[1]
        met_prec = tp_m / (tp_m + fp_m) if (tp_m + fp_m) > 0 else 0.0
        not_prec = tp_n / (tp_n + fp_n) if (tp_n + fp_n) > 0 else 0.0
        if (met_prec >= floor and met_recall >= floor
                and not_prec >= floor and not_recall >= floor):
            hits += 1
    return hits / n_samples


def decide(tallies, batch_num, seed_prefix='20260419-decision'):
    """Apply prereg decision rules. Precedence: failure takes priority over
    success (failure is unilateral on any marginal; prereg does not pin tie
    precedence, we choose the conservative reading)."""
    beta = tallies['beta']
    alpha_beta_sums = {k: sum(beta_alpha_beta(v)) for k, v in beta.items()}
    supported = {k: s >= SUPPORT_MIN for k, s in alpha_beta_sums.items()}

    seed_str = f'{seed_prefix}-{batch_num}' if batch_num is not None else seed_prefix

    # Failure (checked first per precedence above)
    failure_rng = random.Random(seed_str + '-failure')
    failure_probs = {}
    failure_triggered = False
    for k, counts in beta.items():
        if not supported[k]:
            failure_probs[k] = None
            continue
        p = marginal_failure_prob(counts, FAILURE_METRIC_CEIL, failure_rng)
        failure_probs[k] = p
        if p >= FAILURE_MARGINAL_PROB:
            failure_triggered = True

    # Success
    success_p = None
    ambiguous_rate = None
    if tallies['pipeline_successes'] > 0:
        ambiguous_rate = tallies['ambiguous_count'] / tallies['pipeline_successes']
    success_triggered = False
    if all(supported.values()):
        success_rng = random.Random(seed_str + '-success')
        success_p = joint_success_prob(
            tallies['dirichlet'], tallies['gt_totals'],
            tallies['pipeline_failures'], tallies['pipeline_successes'],
            SUCCESS_METRIC_FLOOR, success_rng,
        )
        if (success_p >= SUCCESS_JOINT_PROB
                and ambiguous_rate is not None
                and ambiguous_rate <= AMBIGUOUS_RATE_CEIL):
            success_triggered = True

    # Pipeline futility: any 50 consecutive calls with failure rate > 30%
    pipeline_futility = False
    w = PIPELINE_FUTILITY_WINDOW
    calls = tallies['per_call_pipeline']
    if len(calls) >= w:
        for i in range(len(calls) - w + 1):
            window = calls[i:i + w]
            if sum(window) / w > PIPELINE_FUTILITY_RATE:
                pipeline_futility = True
                break

    # Precedence: pipeline_futility dominates — a technically failed run
    # produces no decision per prereg. Then failure (unilateral on any
    # marginal). Then success.
    decision = 'continue'
    if pipeline_futility:
        decision = 'pipeline_futility'
    elif failure_triggered:
        decision = 'failure'
    elif success_triggered:
        decision = 'success'

    return {
        'decision': decision,
        'alpha_beta_sums': alpha_beta_sums,
        'failure_probs': failure_probs,
        'success_joint_prob': success_p,
        'ambiguous_rate': ambiguous_rate,
        'seed_str': seed_str,
    }


def _posteriors_row(decision_state, tallies, n, ppos, ppof):
    beta = tallies['beta']
    row = {
        'n_observed': n,
        'decision': decision_state['decision'],
        'success_joint_prob': decision_state['success_joint_prob'],
        'ambiguous_rate': decision_state['ambiguous_rate'],
        'pipeline_failures': tallies['pipeline_failures'],
        'pipeline_successes': tallies['pipeline_successes'],
        'ppos': ppos,
        'ppof': ppof,
        'gt_total_met': tallies['gt_totals'].get('met', 0),
        'gt_total_not_met': tallies['gt_totals'].get('not_met', 0),
    }
    for (cls, metric), counts in beta.items():
        a, b = beta_alpha_beta(counts)
        row[f'{cls}_{metric}_alpha'] = a
        row[f'{cls}_{metric}_beta'] = b
        row[f'{cls}_{metric}_alpha_plus_beta'] = a + b
        row[f'{cls}_{metric}_p_lt_0.70'] = decision_state['failure_probs'].get((cls, metric))
    for gt_cls, counter in tallies['dirichlet'].items():
        for pred in VALID_CLASSES:
            row[f'dir_{gt_cls}_{pred}'] = counter.get(pred, 0)
    return row


def upsert_posteriors_row(row):
    existing = []
    if os.path.exists(POSTERIORS_PATH):
        with open(POSTERIORS_PATH) as f:
            existing = list(csv.DictReader(f))
    existing = [r for r in existing if int(r.get('n_observed', -1)) != row['n_observed']]
    existing.append({k: ('' if v is None else v) for k, v in row.items()})
    keys = set()
    for r in existing:
        keys.update(r.keys())
    fields = ['n_observed'] + sorted(k for k in keys if k != 'n_observed')
    existing.sort(key=lambda r: int(r['n_observed']))
    with open(POSTERIORS_PATH, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in existing:
            w.writerow({k: r.get(k, '') for k in fields})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--at', type=int, default=None,
                    help='score as if only first N classifications were present')
    ap.add_argument('--batch', type=int, default=None,
                    help='1-indexed batch number; required for decision-boundary seeds')
    ap.add_argument('--no-write', action='store_true',
                    help='do not upsert posteriors_by_batch.csv')
    args = ap.parse_args()

    order = load_order()
    gt = load_gt()
    validate_order_against_gt(order, gt)
    results = load_results()

    if args.at is None:
        up_to = max(results.keys(), default=-1) + 1
    else:
        up_to = args.at

    implied_batch = batch_num_for(up_to)

    # Contiguity + boundary guards, skipped only with --no-write since partial
    # scoring is acceptable for ad-hoc diagnostics but must never persist.
    if not args.no_write:
        missing = [i for i in range(up_to) if i not in results]
        if missing:
            raise RuntimeError(
                f'cannot write posteriors: {len(missing)} trials below '
                f'order_index={up_to} are unclassified (first: {missing[:5]}). '
                f'Fill gaps with run_classifier.py --resume.'
            )
        if implied_batch is None:
            raise RuntimeError(
                f'cannot write posteriors at n_observed={up_to}: not a '
                f'preregistered batch boundary. Use --no-write for ad-hoc '
                f'inspection, or --at with a boundary value.'
            )
        if args.batch is not None and args.batch != implied_batch:
            raise RuntimeError(
                f'--batch={args.batch} disagrees with batch implied by '
                f'--at={up_to} (expected batch {implied_batch}). Seeds would '
                f'be wrong.'
            )

    batch_num = args.batch if args.batch is not None else implied_batch

    tallies = tally(order, gt, results, up_to)
    decision_state = decide(tallies, batch_num)

    ppos, ppof = None, None
    # Futility check only applies below the hard cap. At HARD_CAP, there are no
    # future trials to simulate — an undecided result is the preregistered
    # "indeterminate within the 2,000-trial budget" outcome, not futility.
    if up_to >= BURN_IN_FOR_FUTILITY and up_to < HARD_CAP:
        fut = ppos_ppof(tallies, up_to, batch_num=batch_num)
        ppos, ppof = fut['ppos'], fut['ppof']
        if (decision_state['decision'] == 'continue'
                and ppos + ppof < FUTILITY_THRESHOLD):
            decision_state['decision'] = 'stat_futility'
    if up_to >= HARD_CAP and decision_state['decision'] == 'continue':
        decision_state['decision'] = 'indeterminate'

    if not args.no_write:
        upsert_posteriors_row(_posteriors_row(decision_state, tallies, up_to, ppos, ppof))

    print(json.dumps({
        'n_observed': up_to,
        'batch_num': batch_num,
        'decision': decision_state['decision'],
        'success_joint_prob': decision_state['success_joint_prob'],
        'ambiguous_rate': decision_state['ambiguous_rate'],
        'failure_probs': {f'{k[0]}_{k[1]}': v
                          for k, v in decision_state['failure_probs'].items()},
        'alpha_beta_sums': {f'{k[0]}_{k[1]}': v
                            for k, v in decision_state['alpha_beta_sums'].items()},
        'pipeline_failures': tallies['pipeline_failures'],
        'pipeline_successes': tallies['pipeline_successes'],
        'gt_totals': dict(tallies['gt_totals']),
        'ppos': ppos,
        'ppof': ppof,
    }, indent=2))


if __name__ == '__main__':
    main()
