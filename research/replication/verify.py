"""Cross-check this completed session without starting the controller or unpacking runs."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, stdev
import sys
import zipfile

from scipy.stats import t

REPO = Path(__file__).resolve().parents[2]


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify(root):
    data = root / 'study'

    def load(name):
        return json.loads((data / name).read_text())

    def rows(name):
        with (data / name).open() as f:
            return list(csv.DictReader(f))

    for line in (root / 'SHA256SUMS').read_text().splitlines():
        expected, path = line.split('  ', 1)
        assert digest(root / path) == expected, path
    manifest = json.loads((root / 'manifest.json').read_text())
    for name, value in manifest['hashes'].items():
        assert digest(REPO / name) == value, name
    saved = load('restoration.json')
    assert saved['spec_equal'] and saved['synthetic_checkout_healthy'] and not saved['injected_work_present']
    original = load('original-pods.json')
    assert len(original) == 11 and saved['pods'].keys() == original.keys()
    for name, pod in original.items():
        assert [x['imageID'] for x in pod['containers']] == [x['imageID'] for x in saved['pods'][name]['containers']]
    for name, interval in [('original', '5s'), ('study', '1s'), ('restored', '5s')]:
        target = load(f'monitor-{name}.json')['target']
        assert target['scrapeInterval'] == interval and target['health'] == 'up'
    assert load('monitor-restored.json')['spec_equal']
    assert load('three-user-gate.json')['passed']
    attempts = rows('attempts.csv')
    assert Counter(a['stage'] for a in attempts) == {'parity': 1, 'calibration': 144, 'probe': 24}
    assert all(a['status'] == 'ok' and int(a['failures']) == 0 for a in attempts)
    raw = set()
    for path in root.glob('raw-replication-*.zip'):
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
            for name in z.namelist():
                assert name.startswith('collector/results/') and '..' not in Path(name).parts and name not in raw
                raw.add(name)
    assert {Path(f).parent.name for f in raw if f.endswith('/requests.csv')} == (
        {a['run_id'] for a in attempts} | {'smoke-u1', 'smoke-u3', 'smoke-u5'})
    arms = rows('arms.csv')
    assert [a['run_id'] for a in arms] == [a['run_id'] for a in attempts]
    assert all(int(a['seconds']) == (20 if a['stage'] == 'parity' else 60) for a in arms)
    assert sum(int(a['requests']) for a in arms if a['stage'] != 'parity') == 3026980
    assert sum(int(a['checkouts']) for a in arms if a['stage'] != 'parity') == 605415
    gate = load('gate.json')
    assert gate['passed'] is False and gate['completed'] == list(range(1, 13))
    assert gate['input_sha256'] == digest(data / 'calibration-results.csv')
    validation = rows('validation-results.csv')
    assert len(validation) == 240 and all(r['status'] == 'not_run' and not r['package_j'] for r in validation)
    journal = [json.loads(s) for s in (data / 'journal.jsonl').read_text().splitlines()]
    decision, = [e for e in journal if e['event'] == 'gate_final']
    assert not decision['passed'] and decision['sha256'] == digest(data / 'gate.json')
    withheld, = [e for e in journal if e['event'] == 'validation_withheld']
    assert withheld['monotonic'] > decision['monotonic']
    assert not any(e['event'] == 'repeat_choice' for e in journal)
    starts = [e for e in journal if e['event'] == 'run_start']
    assert [e['run_id'] for e in starts] == [a['run_id'] for a in attempts]
    assert not any(e['stage'] == 'validation' for e in starts)

    # Reconstruct each block as a difference of two means of log energies per order.
    # This route does not call the primary gate or use its pair summaries.
    for condition, target in [('lower', 4), ('upper', 6)]:
        x = []
        for b in gate['completed']:
            group = [a for a in arms if a['stage'] == 'calibration' and int(a['block']) == b
                     and a['condition'] == condition]
            assert Counter(a['role'] for a in group) == {'ref': 2, 'cand': 2}
            x.append(sum((1 if a['role'] == 'cand' else -1) *
                         math.log(float(a['package_j']) / int(a['checkouts'])) for a in group) / 2)
        lo, hi = t.interval(.9875, len(x)-1, loc=mean(x), scale=stdev(x)/math.sqrt(len(x)))
        point, lower, upper = [100 * math.expm1(v) for v in (mean(x), lo, hi)]
        record = gate['controls'][condition]
        for field, value in [('change_pct', point), ('lo_pct', lower), ('hi_pct', upper)]:
            assert abs(record[field] - value) < 1e-6
        assert target-1 < lower < upper < target+1
        assert (abs(point-target) <= .5) == bool(record['qualified']) == (condition == 'lower')
    assert sum(float(a['overlap_s']) > 0 for a in arms) == 4
    probes = rows('probe-pairs.csv')
    assert len(probes) == 12 and sum(int(p['alert']) for p in probes) == 0
    assert all((float(p['overlap_s']) > 0) == (p['slot'] == '2') and not float(p['partner_overlap_s'])
               for p in probes)
    assert sum(int(p['compactions']) for p in probes) == 1
    contrasts = []
    for i in range(0, 12, 3):
        triple = probes[i:i+3]
        assert len({(p['event'], p['target'], p['position']) for p in triple}) == 1
        left, mid, right = [(1 if p['target'] == 'cand' else -1) *
                            math.log1p(float(p['assigned_change_pct'])/100) for p in triple]
        contrasts.append(mid - (left + right) / 2)
    summary, = [r for r in rows('probe-summary.csv') if r['metric'] == 'effect']
    assert min(contrasts) > 0 and abs(100*math.expm1(mean(contrasts))-float(summary['change_pct'])) < 1e-8
    costs = rows('costs.csv')
    assert costs[-1]['scope'] == 'total'
    for field in ('package_j', 'wall_s'):
        assert math.isclose(sum(float(r[field]) for r in costs[:-1]), float(costs[-1][field]))
        assert all(float(r[field]) >= 0 for r in costs)
    print('Verified source, raw inventory, 169 attempts, one failed gate, no validation, '
          'four event contrasts, cost and restoration.')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
