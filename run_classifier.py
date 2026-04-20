"""
run_classifier.py

Classify one batch of blinded inputs. Reads sample_order.csv + blinded_inputs.jsonl,
invokes the Anthropic model per model_config.json + classifier_prompt.md, and
appends per-trial outputs to results.csv.

No mid-flight edits to prompt/config (see prereg). The prompt file + config
file are hashed at load time; the hashes are written to every results row.
If a later run observes a different hash, it aborts — the classifier would
be running against a different spec than prior rows.

Privacy: during classification, only pipeline-health metrics (parse_error
rate, api_failure rate) are logged. Predictions are never printed.

Usage:
  python run_classifier.py --batch N     # run Nth contiguous batch per prereg schedule
  python run_classifier.py --until K     # classify up through order_index K-1
  python run_classifier.py --resume      # classify everything not yet in results.csv

Results.csv columns:
  order_index, sha256_committed, sha256_sent, prompt_hash, config_hash,
  raw_response_json, class, confidence_0_to_1, reasoning_one_sentence,
  model_id_expected, model_id_returned, timestamp_utc, outcome, error_message
  where outcome in {ok, parse_error, api_failure}.
"""

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

import anthropic


PROMPT_PATH = 'classifier_prompt.md'
CONFIG_PATH = 'model_config.json'
INPUTS_PATH = 'blinded_inputs.jsonl'
RESULTS_PATH = 'results.csv'
ORDER_PATH = 'sample_order.csv'
POSTERIORS_PATH = 'posteriors_by_batch.csv'
QUARANTINE_PATH = 'drift_quarantine.jsonl'
ATTEMPTS_PATH = 'response_attempts.jsonl'

BATCH_SIZES = [30, 50, 50, 50]
LATER_BATCH_SIZE = 100
HARD_CAP = 2000

RESULTS_FIELDS = [
    'order_index', 'sha256_committed', 'sha256_sent',
    'prompt_hash', 'config_hash', 'inputs_file_hash',
    'raw_response_json',
    'class', 'confidence_0_to_1', 'reasoning_one_sentence',
    'model_id_expected', 'model_id_returned',
    'timestamp_utc', 'outcome', 'error_message',
]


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


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def load_prompt_template():
    with open(PROMPT_PATH, 'rb') as f:
        raw = f.read()
    prompt_hash = _sha(raw)
    md = raw.decode('utf-8')
    sys_marker = '## System message'
    usr_marker = '## User message template'
    si = md.index(sys_marker) + len(sys_marker)
    ui = md.index(usr_marker)
    system_text = md[si:ui].strip().lstrip('-').strip()
    user_template = md[ui + len(usr_marker):].strip()
    if '{PROMPT_INPUT}' not in user_template:
        raise RuntimeError('classifier_prompt.md user template missing {PROMPT_INPUT}')
    return system_text, user_template, prompt_hash


def load_config():
    with open(CONFIG_PATH, 'rb') as f:
        raw = f.read()
    return json.loads(raw), _sha(raw)


def _load_sample_order():
    """Load sample_order.csv and validate it: indices must be exactly
    0..N-1 with no duplicates, and NCT IDs must be unique."""
    indices = []
    ncts = []
    with open(ORDER_PATH) as f:
        for r in csv.DictReader(f):
            indices.append(int(r['order_index']))
            ncts.append(r['nct_id'])
    if sorted(indices) != list(range(len(indices))):
        raise RuntimeError(
            f'sample_order.csv order_index values must be exactly 0..{len(indices)-1}'
        )
    if len(set(ncts)) != len(ncts):
        raise RuntimeError('sample_order.csv contains duplicate NCT IDs')
    return dict(zip(indices, ncts))


def load_inputs():
    """Load blinded_inputs.jsonl and verify its order_index set matches
    sample_order.csv exactly — catches the case where one file was
    regenerated without the other."""
    with open(INPUTS_PATH, 'rb') as f:
        raw = f.read()
    inputs_hash = _sha(raw)
    rows = []
    for line in raw.decode('utf-8').splitlines():
        if line.strip():
            rows.append(json.loads(line))
    rows.sort(key=lambda r: r['order_index'])

    input_indices_list = [r['order_index'] for r in rows]
    if len(input_indices_list) != len(set(input_indices_list)):
        dups = sorted({i for i in input_indices_list if input_indices_list.count(i) > 1})[:5]
        raise RuntimeError(
            f'blinded_inputs.jsonl contains duplicate order_index values: {dups}'
        )
    order = _load_sample_order()
    input_indices = set(input_indices_list)
    order_indices = set(order.keys())
    if input_indices != order_indices:
        only_in_inputs = sorted(input_indices - order_indices)[:5]
        only_in_order = sorted(order_indices - input_indices)[:5]
        raise RuntimeError(
            f'blinded_inputs.jsonl and sample_order.csv have different '
            f'order_index sets (only_in_inputs={only_in_inputs}, '
            f'only_in_order={only_in_order}). One was regenerated without '
            f'the other. Per prereg: restart required.'
        )
    return rows, inputs_hash


def already_classified():
    """Return (set of done order_index, prompt_hash, config_hash, inputs_file_hash).
    Validates: no duplicate order_index, all required fields present, and
    prompt/config/inputs hashes consistent across every row."""
    if not os.path.exists(RESULTS_PATH):
        return set(), None, None, None
    seen = set()
    prompt_h = config_h = inputs_h = None
    with open(RESULTS_PATH) as f:
        reader = csv.DictReader(f)
        missing = [c for c in RESULTS_FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise RuntimeError(f'results.csv missing required columns: {missing}')
        for row in reader:
            idx = int(row['order_index'])
            if idx in seen:
                raise RuntimeError(f'results.csv duplicate order_index={idx}')
            seen.add(idx)
            if prompt_h is None:
                prompt_h = row['prompt_hash']
                config_h = row['config_hash']
                inputs_h = row['inputs_file_hash']
            else:
                for name, cur, prev in [
                    ('prompt_hash', row['prompt_hash'], prompt_h),
                    ('config_hash', row['config_hash'], config_h),
                    ('inputs_file_hash', row['inputs_file_hash'], inputs_h),
                ]:
                    if cur != prev:
                        raise RuntimeError(
                            f'results.csv {name} drift at order_index={idx}: '
                            f'{cur} vs {prev}. Per prereg: restart required.'
                        )
    return seen, prompt_h, config_h, inputs_h


def append_result(row):
    exists = os.path.exists(RESULTS_PATH)
    with open(RESULTS_PATH, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=RESULTS_FIELDS)
        if not exists:
            w.writeheader()
        w.writerow(row)


def _serialize_response(resp):
    try:
        return resp.model_dump_json()
    except Exception:
        return json.dumps({
            'id': getattr(resp, 'id', None),
            'model': getattr(resp, 'model', None),
            'stop_reason': getattr(resp, 'stop_reason', None),
            'stop_sequence': getattr(resp, 'stop_sequence', None),
            'usage': getattr(getattr(resp, 'usage', None), '__dict__', None),
            'content': [
                {'type': getattr(b, 'type', None),
                 'text': getattr(b, 'text', None),
                 'name': getattr(b, 'name', None),
                 'id': getattr(b, 'id', None),
                 'input': getattr(b, 'input', None)}
                for b in resp.content
            ],
        })


def _parse_response(resp):
    """Parse one API response into a result dict. Returns (result, ok)
    where ok=False signals the caller may retry per parse_policy."""
    returned_model = getattr(resp, 'model', '')
    raw_json = _serialize_response(resp)
    tool_block = None
    for block in resp.content:
        if getattr(block, 'type', None) == 'tool_use':
            tool_block = block
            break
    if tool_block is None:
        return ({
            'raw_response_json': raw_json,
            'class': '',
            'confidence_0_to_1': '',
            'reasoning_one_sentence': '',
            'model_id_returned': returned_model,
            'outcome': 'parse_error',
            'error_message': 'no tool_use block in response',
        }, False)
    payload = tool_block.input or {}
    cls = payload.get('class')
    if cls not in ('met', 'not_met', 'ambiguous'):
        return ({
            'raw_response_json': raw_json,
            'class': '',
            'confidence_0_to_1': '',
            'reasoning_one_sentence': '',
            'model_id_returned': returned_model,
            'outcome': 'parse_error',
            'error_message': f'invalid class: {cls!r}',
        }, False)
    return ({
        'raw_response_json': raw_json,
        'class': cls,
        'confidence_0_to_1': payload.get('confidence_0_to_1'),
        'reasoning_one_sentence': payload.get('reasoning_one_sentence'),
        'model_id_returned': returned_model,
        'outcome': 'ok',
        'error_message': '',
    }, True)


def _log_attempt(order_index, attempt_kind, attempt_index, raw_json, error_message):
    """Append one attempt's raw response to response_attempts.jsonl. Captures
    every API call, including parse-retry rejects and API-failure exceptions,
    so the audit trail covers all responses the provider returned — not just
    the final one written to results.csv."""
    ts = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with open(ATTEMPTS_PATH, 'a') as f:
        f.write(json.dumps({
            'order_index': order_index,
            'attempt_kind': attempt_kind,   # 'api' or 'parse'
            'attempt_index': attempt_index,  # 0-based within its kind
            'timestamp_utc': ts,
            'raw_response_json': raw_json,
            'error_message': error_message,
        }) + '\n')


class _ModelDriftError(RuntimeError):
    def __init__(self, returned, raw_json):
        self.returned = returned
        self.raw_json = raw_json
        super().__init__(f'model_id drift: returned={returned!r}')


def classify_one(client, config, system_text, user_msg, order_index):
    retry = config['retry_policy']
    max_api_retries = retry['max_retries']
    max_parse_retries = config.get('parse_policy', {}).get('max_parse_retries', 0)
    expected_model = config['model_id']

    # Combined attempt budget: up to (max_api_retries + 1) API calls, and among
    # successful API responses, up to (max_parse_retries + 1) parse attempts.
    parse_attempts = 0
    api_attempts = 0
    delay = retry['initial_delay_seconds']
    last_parse_result = None

    while True:
        try:
            resp = client.messages.create(
                model=config['model_id'],
                max_tokens=config['max_tokens'],
                temperature=config['temperature'],
                top_p=config['top_p'],
                system=system_text,
                tools=[config['tool_schema']],
                tool_choice=config['tool_choice'],
                messages=[{'role': 'user', 'content': user_msg}],
            )
        except Exception as exc:
            err = f'{type(exc).__name__}: {exc}'
            _log_attempt(order_index, 'api', api_attempts, '', err)
            if api_attempts >= max_api_retries:
                return {
                    'raw_response_json': '',
                    'class': '',
                    'confidence_0_to_1': '',
                    'reasoning_one_sentence': '',
                    'model_id_returned': '',
                    'outcome': 'api_failure',
                    'error_message': err,
                }
            api_attempts += 1
            time.sleep(min(delay, retry['max_delay_seconds']))
            delay *= 2
            continue

        # Drift check before parse/retry: any successful API response whose
        # model field doesn't match the committed config is contamination,
        # regardless of whether it happens to parse. A later valid retry
        # cannot hide it.
        returned_model = getattr(resp, 'model', '')
        raw_json = _serialize_response(resp)
        if returned_model != expected_model:
            raise _ModelDriftError(returned_model, raw_json)

        result, ok = _parse_response(resp)
        _log_attempt(
            order_index, 'parse', parse_attempts,
            result['raw_response_json'], result.get('error_message', '')
        )
        if ok:
            return result
        last_parse_result = result
        if parse_attempts >= max_parse_retries:
            return last_parse_result
        parse_attempts += 1

    return {
        'raw_response_json': raw_json,
        'class': cls,
        'confidence_0_to_1': conf,
        'reasoning_one_sentence': reasoning,
        'model_id_returned': returned_model,
        'outcome': 'ok',
        'error_message': '',
    }


def run(selected_indices):
    system_text, user_template, prompt_h = load_prompt_template()
    config, config_h = load_config()
    inputs, inputs_h = load_inputs()
    inputs_by_index = {r['order_index']: r for r in inputs}

    done, prior_prompt_h, prior_config_h, prior_inputs_h = already_classified()
    for name, cur, prev in [
        ('classifier_prompt.md', prompt_h, prior_prompt_h),
        ('model_config.json', config_h, prior_config_h),
        ('blinded_inputs.jsonl', inputs_h, prior_inputs_h),
    ]:
        if prev is not None and prev != cur:
            raise RuntimeError(
                f'{name} changed mid-run ({prev} -> {cur}). '
                f'Per prereg: stop, revert or restart from trial 1.'
            )

    expected_model = config['model_id']
    client = anthropic.Anthropic()

    fail_count = 0
    ok_count = 0
    for idx in selected_indices:
        if idx in done:
            continue
        if idx not in inputs_by_index:
            raise RuntimeError(
                f'order_index={idx} in sample_order but missing from '
                f'blinded_inputs.jsonl. Input corpus mismatch — per prereg '
                f'classifier-behavior error: fix build_input.py and restart.'
            )
        inp = inputs_by_index[idx]
        committed_sha = inp['sha256']
        sent_sha = _sha(inp['prompt_input'].encode('utf-8'))
        if sent_sha != committed_sha:
            raise RuntimeError(
                f'order_index={idx}: blinded_inputs.jsonl prompt_input SHA '
                f'does not match committed audit hash ({sent_sha} != '
                f'{committed_sha}). Input corruption — stop and investigate.'
            )

        user_msg = user_template.replace('{PROMPT_INPUT}', inp['prompt_input'])
        try:
            result = classify_one(client, config, system_text, user_msg, idx)
        except _ModelDriftError as drift:
            ts = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            with open(QUARANTINE_PATH, 'a') as qf:
                qf.write(json.dumps({
                    'order_index': idx,
                    'timestamp_utc': ts,
                    'model_id_expected': expected_model,
                    'model_id_returned': drift.returned,
                    'raw_response_json': drift.raw_json,
                }) + '\n')
            raise RuntimeError(
                f'model_id drift at order_index={idx}: provider returned '
                f'{drift.returned!r}, expected {expected_model!r}. Drift '
                f'response quarantined to {QUARANTINE_PATH}. Per prereg: '
                f'stop, restart from trial 1.'
            )

        # Drift is handled via _ModelDriftError above; any response that gets
        # here is either api_failure (blank model_id) or a model_id match.

        ts = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        row = {
            'order_index': idx,
            'sha256_committed': committed_sha,
            'sha256_sent': sent_sha,
            'prompt_hash': prompt_h,
            'config_hash': config_h,
            'inputs_file_hash': inputs_h,
            'model_id_expected': expected_model,
            'timestamp_utc': ts,
            **result,
        }
        append_result(row)

        if result['outcome'] == 'ok':
            ok_count += 1
        else:
            fail_count += 1
        fail_rate = fail_count / (ok_count + fail_count)
        # Pipeline-health only. No class, no reasoning. No metric.
        sys.stderr.write(
            f'[{ts}] idx={idx} outcome={result["outcome"]} '
            f'fail_rate_session={fail_rate:.3f}\n'
        )


def _boundary_decisions():
    """Return {n_observed: decision} from posteriors_by_batch.csv, empty if
    file absent."""
    if not os.path.exists(POSTERIORS_PATH):
        return {}
    out = {}
    with open(POSTERIORS_PATH) as f:
        for r in csv.DictReader(f):
            try:
                n = int(r['n_observed'])
            except (ValueError, KeyError):
                continue
            out[n] = r.get('decision', '')
    return out


def _require_continue_at_completed_boundaries(done):
    """For every preregistered boundary that's fully classified, require that
    score.py has recorded 'continue'. Missing score => abort: next batch
    would bypass the adaptive stop rule. Terminal decision => abort: run is
    stopped."""
    bounds = batch_boundaries()
    decisions = _boundary_decisions()
    for b in bounds:
        if not all(i in done for i in range(b)):
            return
        d = decisions.get(b)
        if d is None:
            raise SystemExit(
                f'batch boundary n={b} is classified but not scored. '
                f'Run: python score.py --batch {bounds.index(b)+1} --at {b} '
                f'before starting the next batch.'
            )
        if d != 'continue':
            raise SystemExit(
                f'batch boundary n={b} recorded terminal decision {d!r}. '
                f'Experiment is stopped. Archive posteriors_by_batch.csv '
                f'and results.csv to start a new run.'
            )


def resolve_indices(args, total, done):
    """Return the ordered list of order_index values to classify this invocation.
    Enforces contiguity and batch boundaries: --resume fills only up to the
    next preregistered boundary, so adaptive stopping is never bypassed."""
    effective_total = min(total, HARD_CAP)
    bounds = batch_boundaries()
    if args.resume:
        # Find the smallest batch upper bound that is not yet complete.
        for hi in bounds:
            hi = min(hi, effective_total)
            if any(i not in done for i in range(hi)):
                return [i for i in range(hi) if i not in done]
        return []
    if args.batch is not None:
        if args.batch < 1 or args.batch > len(bounds):
            raise SystemExit(f'batch must be in 1..{len(bounds)}')
        hi = bounds[args.batch - 1]
        lo = 0 if args.batch == 1 else bounds[args.batch - 2]
        prior_gaps = [i for i in range(lo) if i not in done]
        if prior_gaps:
            raise SystemExit(
                f'cannot start batch {args.batch}: prior trials not classified: '
                f'{prior_gaps[:10]}... (fill gaps via --resume first)'
            )
        return [i for i in range(lo, hi) if i not in done and i < effective_total]
    if args.until is not None:
        # Cap at the next incomplete preregistered boundary so --until cannot
        # bypass adaptive scoring by classifying past a batch boundary.
        for hi in bounds:
            if any(i not in done for i in range(min(hi, effective_total))):
                next_boundary = min(hi, effective_total)
                break
        else:
            next_boundary = effective_total
        cap = min(args.until, effective_total, next_boundary)
        return [i for i in range(cap) if i not in done]
    raise SystemExit('specify --batch N, --until K, or --resume')


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--batch', type=int)
    g.add_argument('--until', type=int)
    g.add_argument('--resume', action='store_true')
    args = ap.parse_args()

    inputs, _ = load_inputs()
    total = len(inputs)
    done, _, _, _ = already_classified()
    _require_continue_at_completed_boundaries(done)
    indices = resolve_indices(args, total, done)
    sys.stderr.write(f'classifying {len(indices)} trials\n')
    run(indices)


if __name__ == '__main__':
    main()
