"""
futility.py

PPoS / PPoF simulator, per PREREGISTRATION.md.

At each batch boundary with N >= 150, simulate the remaining
`sample_order.csv` trials 10,000 times, applying the real decision rules at
each batch boundary, and record the fraction triggering SUCCESS / FAILURE
within the N=2000 budget.

To keep the simulation tractable, the inner MC used to *re-evaluate* the
decision rule inside each simulation uses a reduced sample count
(INNER_MC). With 10,000 outer sims, MC standard error at the futility
threshold is well below 0.01 — smaller than the 0.10 stop bar.

Exposed:
  ppos_ppof(tallies, n_observed, batch_num) -> {'ppos': float, 'ppof': float}
"""

import csv
import random
from collections import Counter

HARD_CAP = 2000
MC_SAMPLES = 10_000
INNER_MC = 1000
BATCH_SIZES = [30, 50, 50, 50]
LATER_BATCH_SIZE = 100

SUCCESS_METRIC_FLOOR = 0.80
FAILURE_METRIC_CEIL = 0.70
SUPPORT_MIN = 10
SUCCESS_JOINT_PROB = 0.95
FAILURE_MARGINAL_PROB = 0.95
AMBIGUOUS_RATE_CEIL = 0.20
PIPELINE_FUTILITY_WINDOW = 50
PIPELINE_FUTILITY_RATE = 0.30

GT_PATH = 'registry_gt.csv'
ORDER_PATH = 'sample_order.csv'
VALID_CLASSES = ('met', 'not_met', 'ambiguous')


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


def _sample_beta(a, b, rng):
    x = rng.gammavariate(a, 1.0)
    y = rng.gammavariate(b, 1.0)
    return x / (x + y) if (x + y) > 0 else 0.0


def _sample_dirichlet(alphas, rng):
    xs = [rng.gammavariate(a, 1.0) for a in alphas]
    s = sum(xs) or 1.0
    return [x / s for x in xs]


def _load_gt_order():
    order = []
    with open(ORDER_PATH) as f:
        for r in csv.DictReader(f):
            order.append((int(r['order_index']), r['nct_id']))
    order.sort()
    indices = [i for i, _ in order]
    ncts = [n for _, n in order]
    if indices != list(range(len(indices))):
        raise RuntimeError(
            f'sample_order.csv order_index values must be exactly 0..{len(indices)-1}'
        )
    if len(set(ncts)) != len(ncts):
        raise RuntimeError('sample_order.csv contains duplicate NCT IDs')
    gt_by_nct = {}
    with open(GT_PATH) as f:
        for r in csv.DictReader(f):
            gt_by_nct[r['nct_id']] = r['label']
    labels = []
    for _, nct in order:
        lbl = gt_by_nct.get(nct)
        if lbl not in ('met', 'not_met'):
            raise RuntimeError(
                f'sample_order NCT {nct} has gt={lbl!r}; every committed '
                f'trial must be met or not_met. Corrupt corpus.'
            )
        labels.append(lbl)
    return labels


def _marginal_fail_prob(counts, ceil_, rng):
    a = 0.5 + counts[0]
    b = 0.5 + counts[1]
    hits = 0
    for _ in range(INNER_MC):
        if _sample_beta(a, b, rng) < ceil_:
            hits += 1
    return hits / INNER_MC


def _joint_success_prob(dirichlet, gt_totals, pf, ps, rng):
    met_alphas = [0.5 + dirichlet['met'].get(k, 0) for k in VALID_CLASSES]
    not_alphas = [0.5 + dirichlet['not_met'].get(k, 0) for k in VALID_CLASSES]
    pfa, pfb = 0.5 + pf, 0.5 + ps
    total = gt_totals['met'] + gt_totals['not_met']
    if total == 0:
        return 0.0
    p_m = gt_totals['met'] / total
    p_n = gt_totals['not_met'] / total
    hits = 0
    for _ in range(INNER_MC):
        pm = _sample_dirichlet(met_alphas, rng)
        pn = _sample_dirichlet(not_alphas, rng)
        pfail = _sample_beta(pfa, pfb, rng)
        q = 1 - pfail
        met_recall = q * pm[0]
        not_recall = q * pn[1]
        tp_m = p_m * q * pm[0]
        fp_m = p_n * q * pn[0]
        tp_n = p_n * q * pn[1]
        fp_n = p_m * q * pm[1]
        mp = tp_m / (tp_m + fp_m) if (tp_m + fp_m) > 0 else 0.0
        np_ = tp_n / (tp_n + fp_n) if (tp_n + fp_n) > 0 else 0.0
        if (mp >= SUCCESS_METRIC_FLOOR and met_recall >= SUCCESS_METRIC_FLOOR
                and np_ >= SUCCESS_METRIC_FLOOR and not_recall >= SUCCESS_METRIC_FLOOR):
            hits += 1
    return hits / INNER_MC


def _apply_scoring(g, c, outcome, beta, dirichlet, gt_totals):
    gt_totals[g] += 1
    if outcome == 'fail':
        if g in ('met', 'not_met'):
            beta[(g, 'recall')][1] += 1
        return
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


def _check_decision(beta, dirichlet, gt_totals, pf, ps, ambiguous_ct,
                    per_call_pipeline, rng):
    """Apply the prereg decision rule. Precedence matches score.py:
    pipeline_futility dominates, then failure, then success."""
    # Pipeline futility: any 50-call window with > 30% failure rate.
    w = PIPELINE_FUTILITY_WINDOW
    if len(per_call_pipeline) >= w:
        for i in range(len(per_call_pipeline) - w + 1):
            window = per_call_pipeline[i:i + w]
            if sum(window) / w > PIPELINE_FUTILITY_RATE:
                return 'pipeline_futility'
    alpha_beta_sums = {k: (0.5 + v[0]) + (0.5 + v[1]) for k, v in beta.items()}
    supported = {k: s >= SUPPORT_MIN for k, s in alpha_beta_sums.items()}
    for k, counts in beta.items():
        if not supported[k]:
            continue
        if _marginal_fail_prob(counts, FAILURE_METRIC_CEIL, rng) >= FAILURE_MARGINAL_PROB:
            return 'failure'
    if all(supported.values()):
        ambiguous_rate = ambiguous_ct / ps if ps > 0 else 1.0
        if ambiguous_rate <= AMBIGUOUS_RATE_CEIL:
            if _joint_success_prob(dirichlet, gt_totals, pf, ps, rng) >= SUCCESS_JOINT_PROB:
                return 'success'
    return 'continue'


def ppos_ppof(tallies, n_observed, batch_num):
    gt_order = _load_gt_order()
    remaining_gt = gt_order[n_observed:HARD_CAP]

    start_beta = {k: list(v) for k, v in tallies['beta'].items()}
    start_dir = {g: Counter(d) for g, d in tallies['dirichlet'].items()}
    start_gt = Counter(tallies['gt_totals'])
    start_pf = tallies['pipeline_failures']
    start_ps = tallies['pipeline_successes']
    start_amb = tallies['ambiguous_count']

    bounds = batch_boundaries()
    future_bounds = set(b for b in bounds if b > n_observed)

    base_seed = f'20260419-futility-{batch_num}' if batch_num is not None else '20260419-futility'
    success_hits = 0
    failure_hits = 0

    for sim_i in range(MC_SAMPLES):
        rng = random.Random(f'{base_seed}-{sim_i}')
        met_alphas = [0.5 + start_dir['met'].get(k, 0) for k in VALID_CLASSES]
        not_alphas = [0.5 + start_dir['not_met'].get(k, 0) for k in VALID_CLASSES]
        pm_row = _sample_dirichlet(met_alphas, rng)
        pn_row = _sample_dirichlet(not_alphas, rng)
        p_fail = _sample_beta(0.5 + start_pf, 0.5 + start_ps, rng)

        beta = {k: list(v) for k, v in start_beta.items()}
        dirichlet = {g: Counter(d) for g, d in start_dir.items()}
        gt_totals = Counter(start_gt)
        pf, ps = start_pf, start_ps
        amb = start_amb
        # Seed per_call_pipeline with the real run's observed failure sequence
        # so simulated 50-call windows can span the observed/simulated boundary.
        per_call_pipeline = list(tallies.get('per_call_pipeline', []))

        n_sim = n_observed
        decided = None

        for g in remaining_gt:
            n_sim += 1
            if rng.random() < p_fail:
                outcome, c = 'fail', None
                pf += 1
                per_call_pipeline.append(True)
            else:
                outcome = 'ok'
                ps += 1
                per_call_pipeline.append(False)
                probs = pm_row if g == 'met' else pn_row
                r = rng.random()
                if r < probs[0]:
                    c = 'met'
                elif r < probs[0] + probs[1]:
                    c = 'not_met'
                else:
                    c = 'ambiguous'
                if c == 'ambiguous':
                    amb += 1
            _apply_scoring(g, c, outcome, beta, dirichlet, gt_totals)

            if n_sim in future_bounds:
                d = _check_decision(
                    beta, dirichlet, gt_totals, pf, ps, amb,
                    per_call_pipeline, rng,
                )
                if d != 'continue':
                    decided = d
                    break
            if n_sim >= HARD_CAP:
                break

        if decided == 'success':
            success_hits += 1
        elif decided == 'failure':
            failure_hits += 1

    return {
        'ppos': success_hits / MC_SAMPLES,
        'ppof': failure_hits / MC_SAMPLES,
    }
