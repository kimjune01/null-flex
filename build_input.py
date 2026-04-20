"""
build_input.py

Produce the blinded classifier input for each trial in sample_order.csv.

Blinded view = title (brief_title from the trial record) + abstract
(fetched from PubMed via the linked PMID). Nothing else. No NCT ID,
no sponsor, no authors, no venue, no year, no registry fields.

Outputs:
  - blinded_inputs.jsonl: {order_index, sha256_of_input, title, abstract}
    where sha256 is computed over the exact string that will be sent
    to the classifier, so any downstream drift can be audited.

PubMed fetch is done once per PMID and cached. Rate-limited per NCBI
guidance: 3 req/sec without API key, 10 req/sec with.
"""

import csv
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

NCBI_EFETCH = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi'
CACHE_DIR = 'pubmed_cache'
RATE_LIMIT_SEC = 0.34  # ~3 req/sec


def _fetch_abstract_raw(pmid):
    params = {'db': 'pubmed', 'id': pmid, 'rettype': 'abstract', 'retmode': 'xml'}
    url = NCBI_EFETCH + '?' + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                return resp.read().decode('utf-8')
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError('unreachable')


def get_abstract(pmid):
    """Fetch abstract from PubMed XML, caching the XML to disk.
    Returns the concatenated text of all AbstractText elements, or ''
    if no abstract available."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f'{pmid}.xml')
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            xml_text = f.read()
    else:
        time.sleep(RATE_LIMIT_SEC)
        xml_text = _fetch_abstract_raw(pmid)
        with open(cache_path, 'w') as f:
            f.write(xml_text)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return ''
    parts = []
    for at in root.iter('AbstractText'):
        label = at.get('Label')
        text = ''.join(at.itertext()).strip()
        if label:
            parts.append(f'{label}: {text}')
        else:
            parts.append(text)
    return '\n\n'.join(parts).strip()


def _first_pmid_for_trial(trial):
    protocol = trial.get('protocolSection', {}) or {}
    refs = (protocol.get('referencesModule') or {}).get('references') or []
    for r in refs:
        pmid = r.get('pmid')
        if pmid:
            return pmid
    return None


def _brief_title(trial):
    return (trial.get('protocolSection', {})
                 .get('identificationModule', {})
                 .get('briefTitle', ''))


def _build_prompt_input(title, abstract):
    """Exact string format shown to the classifier. Committed here so
    auditing the hash is sufficient to confirm what the model saw."""
    return f'TITLE: {title}\n\nABSTRACT:\n{abstract}'


def main():
    sample_path = 'sample_order.csv'
    raw_path = 'trials_raw.jsonl'
    out_path = 'blinded_inputs.jsonl'
    audit_path = 'inputs_audit.jsonl'

    # Load the raw snapshot keyed by NCT ID
    trials_by_nct = {}
    with open(raw_path) as f:
        for line in f:
            t = json.loads(line)
            nct = (t.get('protocolSection', {})
                    .get('identificationModule', {})
                    .get('nctId', ''))
            if nct:
                trials_by_nct[nct] = t

    audit_rows = []
    with open(sample_path) as fsin, open(out_path, 'w') as fout:
        reader = csv.DictReader(fsin)
        for row in reader:
            nct = row['nct_id']
            order_index = int(row['order_index'])
            trial = trials_by_nct.get(nct)
            if trial is None:
                raise RuntimeError(
                    f'NCT {nct} from sample_order.csv is missing in {raw_path}. '
                    f'trials_raw.jsonl should contain every sampled NCT. '
                    f'Aborting per the prereg sample-integrity commitment.'
                )
            pmid = _first_pmid_for_trial(trial)
            if not pmid:
                raise RuntimeError(
                    f'NCT {nct} is in sample_order.csv but has no PMID. '
                    f'sample_trials.py should have excluded it at eligibility. '
                    f'Fix corpus building and regenerate sample_order.csv.'
                )
            abstract = get_abstract(pmid)
            if not abstract:
                raise RuntimeError(
                    f'PMID {pmid} (NCT {nct}) has no abstract retrievable from PubMed. '
                    f'sample_trials.py should have verified abstract availability. '
                    f'Fix corpus building and regenerate sample_order.csv.'
                )
            title = _brief_title(trial)
            prompt_input = _build_prompt_input(title, abstract)
            digest = hashlib.sha256(prompt_input.encode('utf-8')).hexdigest()
            # Blinded file contains only order_index, sha256, and prompt_input.
            # Audit-only metadata (nct_id, pmid, title, abstract separately)
            # is written to inputs_audit.jsonl below so the classifier runner
            # cannot accidentally send identifying fields.
            fout.write(json.dumps({
                'order_index': order_index,
                'sha256': digest,
                'prompt_input': prompt_input,
            }) + '\n')
            audit_rows.append({
                'order_index': order_index,
                'nct_id': nct,
                'pmid': pmid,
                'sha256': digest,
                'title': title,
                'abstract': abstract,
            })


    with open(audit_path, 'w') as faudit:
        for row in audit_rows:
            faudit.write(json.dumps(row) + '\n')


if __name__ == '__main__':
    main()
