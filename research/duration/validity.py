"""Fresh-night holdout of controls derived solely from the previous 60 s session."""
import csv
import hashlib
import json
import math
import random
import statistics
import time
from types import SimpleNamespace

from design import DurationCampaign, pair
from control import DATA, RUN, URLS, HERE, CLOCK, deployment, save_json, target
from campaign import atomic
from workload import check_parity
import study

BASE = HERE.parent / 'validity'
DEVELOPMENT = HERE.parent / 'transfer/study-2026-12-16/study/calibration-estimates.csv'
SEED = 20261218
DOSE = dict(u1_lower=148, u1_upper=219, u3_lower=136, u3_upper=203,
            anchor=176, sham=0)
BLOCKS = 12


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def derive():
    with DEVELOPMENT.open() as stream:
        pilot = list(csv.DictReader(stream))
    slopes = {}
    for u in (1, 3):
        data = {x['condition']: math.log1p(float(x['change_pct']) / 100)
                for x in pilot if int(x['users']) == u}
        slope = (139 * data['low'] + 176 * data['high']) / (139**2 + 176**2)
        slopes[u] = slope
        for label, goal in [('lower', .04), ('upper', .06)]:
            assert round(math.log1p(goal) / slope) == DOSE[f'u{u}_{label}']
    return slopes


def plan():
    rng = random.Random(SEED)
    groups = [(u, s) for u in (1, 3) for s in ('lower', 'upper', 'anchor', 'sham')]
    directions = {g: [0, 1] * (BLOCKS // 2) for g in groups}
    for values in directions.values():
        rng.shuffle(values)
    rows = []
    for block in range(1, BLOCKS + 1):
        for u, label in rng.sample(groups, len(groups)):
            side = directions[u, label].pop()
            repeated = label in ('lower', 'upper')
            cond = f'u{u}_{label}' if repeated else label
            for j in range(1 + int(repeated)):
                name = f'v{block:02}-u{u}-{label}-p{j+1}'
                rows.extend(dict(x, users=u, kind=label, pair_no=j+1)
                            for x in pair(name, block, cond, 60, side ^ j))
    assert len(rows) == len({x['id'] for x in rows}) == BLOCKS * 24
    return rows


def conduct():
    c = DurationCampaign(SimpleNamespace(run=RUN, stage='parity', **URLS))
    gate = c.gate()
    one = next(x for x in json.loads((RUN/'collector/results/smoke_gate.json').read_text())['candidates']
               if x['users'] == 1)
    assert one['failures'] == 0 and one['peak_node_cpu_fraction'] <= .75 and one['p95_latency_ms'] < 100
    save_json(DATA/'workload-gates.json', dict(one=one, three=gate['three']))
    c.pin_state()
    schedule = plan()
    study.write(DATA/'plan.csv', schedule)
    assert digest(DATA/'plan.csv') == digest(BASE/'plan.csv')
    assert digest(DATA/'PROTOCOL.md') == digest(BASE/'PROTOCOL.md')
    freeze = dict(k=DOSE, seed=SEED, slopes=derive(), frozen_epoch=time.time(),
                  development_sha256=digest(DEVELOPMENT), plan_sha256=digest(DATA/'plan.csv'),
                  protocol_sha256=digest(BASE/'PROTOCOL.md'))
    save_json(DATA/'frozen.json', freeze)
    c.event('frozen_design', **freeze)
    deployment.install(RUN)
    c.arm_control = deployment.ArmControl(RUN/'variant')
    time.sleep(40)
    c.expected_config = None
    c.pin_state()
    for u in (1, 3):
        check_parity(c, u)
    c.stage = 'calibration'
    results = {}
    c.export_all = results
    c.event('holdout_started', k=DOSE)
    try:
        for block in range(1, BLOCKS+1):
            rows = [r for r in schedule if r['block'] == block]
            cost = len(rows) * max(90, statistics.mean(c.attempt_elapsed.get(60, [89])) + 1.5)
            remaining = CLOCK['deadline_monotonic'] - time.monotonic()
            c.event('block_budget', block=block, seconds=cost, remaining=remaining)
            if cost + 3600 >= remaining:
                c.event('deadline_stop', next_block=block)
                break
            assert target()['scrapeInterval'] == '1s'
            for i in range(0, len(rows), 2):
                first = rows[i]
                c.run_group(rows[i:i+2], first['group'], DOSE[first['condition']], retry=False)
                c.export(c.stage, schedule, results)
                for r in rows[i:i+2]:
                    if results[r['id']]['status'] == 'ok':
                        rid = f"night1-calibration-b{block:03d}-{r['id']}-attempt1"
                        meta = json.loads((RUN/'collector/results'/rid/'run.json').read_text())
                        assert (meta['users'], meta['requested_duration_s']) == (r['users'], 60)
            c.event('complete_block', block=block)
            atomic(DATA/'progress.md', f'# Control validity\n\n{block} of {BLOCKS} blocks complete. '
                   f'{len(results)} of {len(schedule)} arms processed.\n')
    finally:
        c.export(c.stage, schedule, results)
        c.event('holdout_finished', processed=len(results))
