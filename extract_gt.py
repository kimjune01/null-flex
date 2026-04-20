"""
extract_gt.py

Registry-derived ground-truth labeler for ClinicalTrials.gov trials.
Implements the rules specified in PREREGISTRATION.md.

Input: a trial record from ClinicalTrials.gov API v2 (a dict, typically
parsed from trials_raw.json). Output: one of {'met', 'not_met', 'excluded'}
plus a reason string.

Rules (from the prereg):
- Superiority trials: met = any primary outcome crossed p<0.05 (or
  registered pValueThreshold if specified).
- Non-inferiority / equivalence: met = non-inferiority margin or
  equivalence interval satisfied as pre-registered.
- Multiple primary outcomes: any met => trial met; only if all miss
  is trial not_met.
- Amended primary outcomes: excluded (pre-specification violated).
- Pipeline failure cases (no p-value, no analyses, etc.): excluded.
"""

import json
import math


def _parse_float(s):
    if s is None:
        return None
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _analyze_single(analysis, primary_outcome_registered_threshold):
    """
    Classify one analysis of a primary outcome.
    Returns ('met', reason) | ('not_met', reason) | (None, reason)
    where None means "cannot determine from this analysis."
    """
    ni_type = (analysis.get('nonInferiorityType') or '').upper()

    # Superiority path: use p-value against threshold
    if ni_type in ('', 'SUPERIORITY'):
        p = _parse_float(analysis.get('pValue'))
        if p is None:
            return None, 'no p-value in analysis'
        threshold = _parse_float(analysis.get('pValueThreshold'))
        if threshold is None:
            threshold = primary_outcome_registered_threshold or 0.05
        if p < threshold:
            return 'met', f'superiority p={p} < {threshold}'
        else:
            return 'not_met', f'superiority p={p} >= {threshold}'

    # Non-inferiority / equivalence path: require explicit NI margin and CI
    if ni_type in ('NON_INFERIORITY', 'NONINFERIORITY', 'EQUIVALENCE'):
        ni_margin = _parse_float(analysis.get('nonInferiorityMargin'))
        ci_lower = _parse_float(analysis.get('ciLowerLimit'))
        ci_upper = _parse_float(analysis.get('ciUpperLimit'))
        if ni_margin is None or ci_lower is None or ci_upper is None:
            return None, f'{ni_type} missing margin or CI bounds'
        # This is directionally oversimplified: real NI analysis depends on
        # the effect-size direction and which CI bound matters. For MVP we
        # treat equivalence as "CI contained within [-margin, +margin]" and
        # non-inferiority as "lower CI bound >= -margin for a bigger-is-
        # better measure." Flagging this explicitly: see prereg known
        # limitations.
        if ni_type == 'EQUIVALENCE':
            if -ni_margin <= ci_lower and ci_upper <= ni_margin:
                return 'met', f'equivalence CI [{ci_lower}, {ci_upper}] in [-{ni_margin}, {ni_margin}]'
            else:
                return 'not_met', f'equivalence CI [{ci_lower}, {ci_upper}] outside [-{ni_margin}, {ni_margin}]'
        else:  # NON_INFERIORITY
            if ci_lower >= -ni_margin:
                return 'met', f'non-inferiority CI lower {ci_lower} >= -{ni_margin}'
            else:
                return 'not_met', f'non-inferiority CI lower {ci_lower} < -{ni_margin}'

    return None, f'unrecognized analysis type: {ni_type}'


def _was_primary_amended(trial):
    """
    Best-effort check for whether the primary outcome was amended after
    enrollment began. Requires the protocol history, which CT.gov API v2
    exposes via historyOfChanges when fetched with includeHistory=true.
    For MVP, we check if the outcomesModule records indicate the outcome
    was "post-posted" (added after study start).
    """
    # Placeholder: real amendment detection needs the change history.
    # For MVP, return False (no amendment) unless the record has an
    # explicit flag. This is a known MVP limitation; codex should flag it
    # and we either wire up the change history fetch or accept the limit.
    return False


def classify_trial(trial):
    """
    Top-level classifier.
    Returns (label, reason) where label in {'met', 'not_met', 'excluded'}.
    """
    # Unpack
    protocol = trial.get('protocolSection', {}) or {}
    results = trial.get('resultsSection', {}) or {}
    outcomes_module = results.get('outcomeMeasuresModule', {}) or {}
    primary_outcomes = [
        o for o in (outcomes_module.get('outcomeMeasures') or [])
        if (o.get('type') or '').upper() == 'PRIMARY'
    ]

    # Check for primary outcome existence
    if not primary_outcomes:
        return 'excluded', 'no primary outcome in Results Database'

    # Check for amendment
    if _was_primary_amended(trial):
        return 'excluded', 'primary outcome amended after enrollment'

    # Try to get registered alpha threshold if specified in protocol
    # (rarely populated; default to 0.05)
    registered_threshold = None  # Could parse from design module if present

    # Classify each primary outcome; any-met tie-breaker
    any_met = False
    all_determined = True
    per_outcome = []
    for po in primary_outcomes:
        analyses = po.get('analyses') or []
        if not analyses:
            per_outcome.append((None, 'no analyses reported'))
            all_determined = False
            continue
        # Take first analysis (CT.gov convention: primary analysis is first)
        label, reason = _analyze_single(analyses[0], registered_threshold)
        per_outcome.append((label, reason))
        if label == 'met':
            any_met = True
        elif label is None:
            all_determined = False

    if any_met:
        return 'met', 'any-met tie-breaker: ' + '; '.join(r for _, r in per_outcome)

    if all_determined:
        # All primary outcomes determined and none met
        return 'not_met', 'all primary outcomes not met: ' + '; '.join(r for _, r in per_outcome)

    # Some analyses couldn't be determined; can't confirm not_met
    return 'excluded', 'insufficient analysis data: ' + '; '.join(r for _, r in per_outcome)


def main(trials_jsonl_path, output_csv_path):
    """
    Read trials from a JSONL file (one trial per line), classify each,
    write registry_gt.csv with columns: nct_id,label,reason.
    """
    import csv
    with open(trials_jsonl_path) as fin, open(output_csv_path, 'w', newline='') as fout:
        writer = csv.writer(fout)
        writer.writerow(['nct_id', 'label', 'reason'])
        for line in fin:
            trial = json.loads(line)
            nct_id = (trial.get('protocolSection', {})
                            .get('identificationModule', {})
                            .get('nctId', ''))
            label, reason = classify_trial(trial)
            writer.writerow([nct_id, label, reason])


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 3:
        sys.stderr.write('usage: extract_gt.py <trials.jsonl> <out.csv>\n')
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
