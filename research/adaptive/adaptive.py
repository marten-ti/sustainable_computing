"""Freeze the protocol selection, calibrate the mutation and execute fresh decisions."""
import hashlib
from itertools import groupby
import json
import math
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import time

from campaign import Halt, atomic, pod_state, save_json
import deployment
import study

HERE = Path(__file__).resolve().parent
FROZEN = ('selection.json', 'simulation.csv', 'test-plan.csv')


def freeze(c):
    if any((c.data / filename).exists() for filename in FROZEN):
        raise Halt('Selection artifacts already exist. Preserve the existing study.')
    c.event('selection_start')
    baseline = study.read(c.data / 'baseline-results.csv')
    planned = study.read(c.data / 'baseline-plan.csv')
    by_id = {r['id']: r for r in baseline}
    if set(by_id) != {r['id'] for r in planned} or len(by_id) != len(baseline):
        raise Halt('Baseline result IDs do not match the complete planned schedule')
    complete = [b for b, items in groupby(planned, lambda r: r['block'])
                if all(by_id[r['id']]['status'] == 'ok' for r in items)]
    if len(complete) < 12:
        c.event('departure', reason='Adaptive minimum not met', complete_baseline_blocks=complete)
        return None
    with (c.run / 'selection.log').open('x') as log:
        subprocess.run([sys.executable, str(HERE / 'study.py'), 'select'], cwd=c.data,
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=90)
    hashes = {}
    for filename in FROZEN:
        path = c.data / filename
        hashes[filename] = hashlib.sha256(path.read_bytes()).hexdigest()
        path.chmod(0o444)
    save_json(c.data / 'selection-hashes.json', hashes)
    c.event('selection_end', hashes=hashes, complete_baseline_blocks=complete)
    return json.loads((c.data / 'selection.json').read_text())


def verify_frozen(c):
    frozen = json.loads((c.data / 'selection-hashes.json').read_text())
    for name, digest in frozen.items():
        if hashlib.sha256((c.data / name).read_bytes()).hexdigest() != digest:
            raise Halt(f'Frozen artifact {name} has changed')


def wait_attribution(c, max_duration):
    # The unmodified collector asks for a window extending 15 s before warm-up.
    # Let the old pod age out of every query the selected durations could issue.
    wait = max(max_duration, 60) + 52
    c.event('pod_attribution_wait', seconds=wait)
    time.sleep(wait)


def build_and_install(c, max_duration):
    log = c.run / 'variant-build.log'
    with log.open('x') as output:
        subprocess.run([sys.executable, str(HERE / 'checkout/build.py'), str(c.run)],
                       check=True, stdout=output, stderr=subprocess.STDOUT, timeout=660)
    measurements = [float(x) for x in re.findall(r'BenchmarkFixedSHA256-\d+\s+\d+\s+([\d.]+)\s+ns/op',
                                                 log.read_text())]
    if len(measurements) != 3:
        raise RuntimeError('No replicated local SHA-256 timing estimate')
    ns = statistics.median(measurements)
    k = max(1, min(deployment.MAX_K, round(1_500_000 / ns)))
    c.event('microbenchmark', ns_per_sha256=measurements, median_ns=ns,
            rationale='Initial local CPU work target 1.5 ms per checkout for closed-loop tuning',
            k_initial=k, k_bound=deployment.MAX_K)
    if not c.fits([{'seconds': 60}] * 12, reserve=1250 + max_duration):
        raise Halt('The minimum tuning/confirmation sequence no longer fits')
    c.event('intervention_install_start')
    deployment.install(c.run)
    c.arm_control = deployment.ArmControl(c.run / 'variant')
    c.event('intervention_install_end')
    wait_attribution(c, max_duration)
    c.pin_state()
    return k


def parity(c):
    c.stage = 'parity'
    row = dict(id='parity-20', block='1', seconds='20', arm='A', role='ref', seed='20261119')
    answers = c.run_group([row], 'instrumented-sham-smoke')
    result = answers[row['id']]
    if result['status'] != 'ok':
        raise RuntimeError('K=0 instrumented checkout did not pass functional/measurement parity')
    events = [json.loads(line) for line in (c.data / 'journal.jsonl').read_text().splitlines()]
    result_event = [r for r in events if r['event'] == 'run_end' and r['stage'] == 'parity'][-1]
    if (result_event['failures'] != 0 or result_event['peak_cpu_fraction'] > .75
            or result_event['p95_latency_ms'] >= 100):
        raise RuntimeError('K=0 instrumented checkout did not satisfy the three-user smoke gate')
    original = json.loads((c.data / 'three-user-gate.json').read_text())['three']
    save_json(c.data / 'parity.json', dict(original=original, instrumented=result_event, passed=True))


def calibration_rows(band, order, block):
    return [dict(id=f'{band}-{role}', block=str(block), seconds='60', arm='A' if role == 'ref' else 'B',
                 role=role, seed='20261119') for role in order]


def compare_pair(c, name, order, block, k):
    rows = calibration_rows(name, order, block)
    results = c.run_group(rows, name, k)
    roles = {r['role']: results[r['id']] for r in rows}
    return (math.log(study.energy(roles['cand']) / study.energy(roles['ref']))
            if len(results) == 2 and all(r['status'] == 'ok' for r in results.values()) else None)


def tune(c, initial):
    c.stage = 'calibration'
    c.event('calibration_start')
    k = initial
    rng = random.Random(20261217)
    tuning = []
    effects = None
    state = {'target_low_pct': 1.5, 'target_high_pct': 2.5,
             'tuning': tuning, 'status': 'incomplete', 'k_initial': k}
    rows = []
    results = {}
    c.export_all = results
    ready = False
    try:
        # Keep capacity for the four-pair confirmation while tuning.
        for setting in range(1, 4):
            if not c.fits([{'seconds': 60}] * 12):
                break
            order = [('ref', 'cand'), ('cand', 'ref')]
            rng.shuffle(order)
            pairs = []
            for p, pair in enumerate(order, 1):
                name = f'tune{setting}-pair{p}'
                rows.extend(calibration_rows(name, pair, setting))
                pairs.append(compare_pair(c, name, pair, setting, k))
                c.export('calibration', rows, results)
            valid = [x for x in pairs if x is not None]
            shift = math.expm1(statistics.mean(valid)) if len(valid) == 2 else None
            tuning.append(dict(k=k, pairs=[None if x is None else math.expm1(x) for x in pairs],
                               geometric_fraction=shift))
            save_json(c.data / 'calibration.json', state)
            if shift is None:
                break
            if .015 <= shift <= .025:
                break
            scale = min(3, max(1/3, .02 / shift)) if shift > 0 else 2
            next_k = min(deployment.MAX_K, max(1, round(k * scale)))
            if next_k == k:
                break
            k = next_k
        safe = [r for r in tuning if r['geometric_fraction'] is not None]
        if safe and c.fits([{'seconds': 60}] * 8):
            closest = min(safe, key=lambda x: abs(x['geometric_fraction'] - .02))
            k = closest['k']
            balanced = [('ref', 'cand'), ('cand', 'ref')] * 2
            rng.shuffle(balanced)
            effects = []
            for p, pair in enumerate(balanced, 1):
                name = f'confirm-pair{p}'
                rows.extend(calibration_rows(name, pair, 4))
                effects.append(compare_pair(c, name, pair, 4, k))
                c.export('calibration', rows, results)
            if None not in effects:
                shift = math.expm1(statistics.mean(effects))
                state.update(confirmed_k=k, confirmation_pair_fractions=[math.expm1(x) for x in effects],
                             confirmed_fraction=shift, confirmation_sample_sd_log=statistics.stdev(effects),
                             in_target=.015 <= shift <= .025)
                ready = shift > 0
        state['status'] = 'positive' if ready else 'fallback'
        return k if ready else None
    finally:
        c.export_all = None
        c.export('calibration', rows, results)
        save_json(c.data / 'calibration.json', state)
        c.event('calibration_end', **state)


def test(c, k):
    verify_frozen(c)
    normal = k is not None
    plans = [r for r in study.read(c.data / 'test-plan.csv') if normal or r['comparison'] == 'AA']
    c.stage = 'test'
    c.event('test_start', positive_control=normal, k=k, threshold_fraction=.01,
            planned_test_rows=len(plans))
    block = '0'
    results = {}
    c.export_all = results
    c.pin_state()
    try:
        for block, items in groupby(plans, lambda r: r['block']):
            block_rows = list(items)
            if not c.fits(block_rows):
                c.event('departure', reason='Next complete test block does not fit', next_block=block)
                break
            c.event('test_block_start', block=block)
            i = 0
            keys = ('seconds', 'pairs', 'comparison')
            for (seconds, repetitions, comparison), decision in groupby(
                    block_rows, lambda r: tuple(r[x] for x in keys)):
                group = list(decision)
                i += len(group)
                c.run_group(group, f'{block}-{seconds}s-x{repetitions}-{comparison}', k or 0,
                            remaining=block_rows[i:])
            c.event('test_block_end', block=block)
            c.checkpoint('test', block, plans, results)
    finally:
        c.checkpoint('test', block, plans, results)
        c.export_all = None
        verify_frozen(c)
        with (c.data / 'score.txt').open('w') as f:
            subprocess.run([sys.executable, str(HERE / 'study.py'), 'score'], cwd=c.data,
                           check=True, stdout=f, stderr=subprocess.STDOUT, timeout=45)
        c.event('test_end_after_score', positive_control=normal, k=k)


def run_adaptive(c):
    save_json(c.run / 'endpoints.json', vars(c.args))
    current = pod_state()
    original_state = c.data / 'original-pods.json'
    if not original_state.exists():
        save_json(original_state, current)
    c.event('decision_cost_accounting_start')
    baseline_stops = [json.loads(line) for line in (c.data / 'journal.jsonl').read_text().splitlines()]
    unresolved = any(r['stage'] == 'baseline' and r['event'] == 'stage_end' and r['status'] != 'finished'
                     for r in baseline_stops)
    try:
        settings = freeze(c)
        if settings is None:
            return
        if unresolved:
            c.event('departure', reason='Baseline stopped unexpectedly; cease load after reporting usable baseline data')
            return
        max_duration = max(t for t, _ in settings['policies'])
        k = None
        try:
            if not c.fits([{'seconds': 60}] * 12, reserve=1800 + max_duration):
                raise Halt('Estimated build, calibration and cleanup time do not fit')
            initial = build_and_install(c, max_duration)
            parity(c)
            k = tune(c, initial)
            if k is None:
                c.event('departure', reason='No reliably activated, confirmed positive effect')
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
            c.event('departure', reason=f'Positive control unavailable: {type(error).__name__}: {error}')
        finally:
            c.stage = 'adaptive'
            if k is None and (c.run / 'restore.pending').exists():
                deployment.restore(c.run, c.args.host)
                wait_attribution(c, max_duration)
        if c.halt:
            c.event('departure', reason='Unresolved consecutive infrastructure faults; skip further load')
            return
        if k is None:
            c.arm_control = None
            c.infra_consecutive = 0
            deployment.restore(c.run, c.args.host)
            c.event('fallback', reason='Restored original checkout service; A/A only')
        test(c, k)
    finally:
        c.stage = 'adaptive'
        deployment.restore(c.run, c.args.host)
        c.event('restored', snapshot='restoration.json')
