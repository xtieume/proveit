"""Suggest next checks for a named run. This tool never grants proof or runs a check."""
import argparse
import json
from pathlib import Path

import goalrun
import report
import run_cli
from run_store import RunError, Store


NEXT = {
    'PASS': 'Verify the row with its break before whole-ledger verification.',
    'WAIT': 'Request a current human signature for this row.',
    'SKIPPED': 'Supply a discriminating break or review waiver scope.',
    'HOLLOW': 'Observe a field that differs under the break and assert its value.',
    'FAIL': 'Replay the failing check on clean inputs before changing its expectations.',
    'CRASHED': 'Repair setup so the test fails at the assertion instead of crashing.',
    'RAN NOTHING': 'Fix test selection and confirm a named test actually runs.',
    'STUCK': 'Check the timeout and isolate the hanging operation.',
    'BREAK FAILED': 'Rebind the break to current source and verify restoration.',
    'BLAST': 'Isolate the mutation from unrelated checks.',
    'UNSWEPT': 'Complete the remaining sweep before claiming coverage.',
}


def probe_results(path):
    probes = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(probes, dict) or not probes:
        raise ValueError('provide a nonempty object keyed by requirement')
    output = {}
    for req, pair in probes.items():
        if not req.strip() or not isinstance(pair, dict):
            raise ValueError('each requirement needs a pair of observations')
        good, bad, fields = pair.get('correct'), pair.get('wrong'), pair.get('fields')
        if not (isinstance(good, dict) and isinstance(bad, dict) and isinstance(fields, list)
                and fields and all(isinstance(k, str) and k.strip() for k in fields)):
            raise ValueError(f'{req}: expected correct, wrong and a nonempty list of field names')
        missing = sorted(set(fields) - (good.keys() & bad.keys()))
        changed = sorted(k for k in set(fields) - set(missing)
                         if json.dumps(good[k], sort_keys=True) != json.dumps(bad[k], sort_keys=True))
        output[req] = {'missing': missing, 'different': changed,
                       'next': 'Expose missing fields.' if missing else
                               'Assert the differing fields.' if changed else
                               'Add an independent observation before generating more cases.'}
    return output


def compare(old, new):
    a, b = old['cases'], new['cases']
    result = {'since': old['n'], 'added': sorted(b.keys() - a.keys()),
              'removed': {k: a[k]['req'] for k in sorted(a.keys() - b.keys())},
              'changed': {}, 'untracked': [], 'escaped': [], 'not_reverified': []}
    def linked(cases):
        return {req for case in cases.values() for req in report._case_reqs(case['req'])}

    result['lost_case_links'] = sorted(linked(a) - linked(b))
    for tc in sorted(a.keys() & b.keys()):
        left, right = old.get('case_fields', {}).get(tc), new.get('case_fields', {}).get(tc)
        if left is None or right is None:
            result['untracked'].append(tc)
            continue
        changes = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
        if changes:
            result['changed'][tc] = changes
    for row, status in old['rows'].items():
        if status != 'VERIFIED' or row not in old.get('mutations', {}) or old.get('inputs_changed'):
            continue
        same = old['mutations'][row] == new.get('mutations', {}).get(row) and not new.get('inputs_changed')
        latest = new['rows'].get(row)
        if same and latest == 'HOLLOW':
            result['escaped'].append(row)
        elif not same or latest != 'VERIFIED':
            result['not_reverified'].append(row)
    result['mutation_history_available'] = 'mutations' in old and 'mutations' in new
    return result


def diagnose(store, name, since):
    view = run_cli.evidence_view(store, store.inspect(name), goalrun)
    files = store.reports(view['paths']['run_dir'])
    with files.lock():
        runs = files.history()
        if since is not None and not any(r['n'] == since for r in runs[:-1]):
            raise ValueError('--since must name an earlier run number in this history')
        if not runs:
            return {'blockers': ['no_history'], 'next': 'Run the ledger checks first.'}
        model = report.build(runs, evidence=True, files=files, run_dir=files.run_dir, run_state=view)
    last = runs[-1]
    manual = {entry[0] for entry in last['ledger'] if len(entry) > 2 and entry[2]}
    actions = {}
    for row, status in last['rows'].items():
        if status == 'VERIFIED' or (status == 'PASS' and row in manual):
            continue
        repeated = (status != 'PASS' and len(runs) > 1 and runs[-2]['rows'].get(row) == status
                    and bool(last.get('fingerprint')) and runs[-2].get('fingerprint') == last['fingerprint']
                    and not runs[-2].get('inputs_changed') and not last.get('inputs_changed'))
        actions[row] = {'status': status, 'repeated': repeated,
                        'next': ('Change approach before retrying. ' if repeated else '')
                                + NEXT.get(status, 'Inspect the row log and isolate the cause.')}
    missing = [{k: item[k] for k in ('row', 'tc', 'kind')}
               for item in model['evidence_result']['items'] if not item['file']]
    result = {'n': last['n'], 'blockers': model['blockers'], 'actions': actions,
              'missing_artifacts': missing, 'unmeasured': sorted(r[0] for r in last['ledger']
                                                                if r[0] not in last['rows']),
              'proof_stale_because': view['proof_stale_because']}
    if len(runs) > 1:
        prior = runs[-2] if since is None else next(r for r in runs if r['n'] == since)
        result['comparison'] = compare(prior, last)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('--since', type=int, help='compare the latest command with history number N')
    parser.add_argument('--probes', type=Path, help='paired observations keyed by requirement')
    args = parser.parse_args()
    try:
        data = diagnose(Store(), args.run, args.since)
        if args.probes:
            data['probes'] = probe_results(args.probes)
        print(json.dumps(data, indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, RunError, TypeError) as exc:
        parser.error(str(exc))
