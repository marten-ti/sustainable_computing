"""Within-SUT workload transfer. Executed by the duration runner with its rollback guard."""
from collections import Counter
import hashlib
import json
import math
import random
import statistics as st
import time
from types import SimpleNamespace

from design import DurationCampaign, pair
from control import DATA, RUN, URLS, HERE, CLOCK, deployment, save_json, target
from campaign import atomic
import study

DOSE = {'sham': 0, 'low': 139, 'high': 176}
CELLS = [(u, d) for u in (1, 3) for d in (30, 45)]
SEED = 20261217
BASE = HERE.parent / 'transfer'


def plan():
    rng = random.Random(SEED)
    calibration, schedule = [], []
    for i in range(1, 5):
        cases = [(u, label) for label in ('low', 'high') for u in (1, 3)]
        rng.shuffle(cases)
        for u, label in cases:
            key = f'cal{i}-u{u}-{label}'
            rows = pair(key, 0, label, 60, (i + (label == 'low')) % 2)
            calibration.extend(dict(x, users=u, matched=i) for x in rows)
    sides = {label: [0, 1] * 3 if label=='sham' else [0, 1] * 4 + [int(label=='low')] for label in DOSE}
    for directions in sides.values():
        rng.shuffle(directions)
    for block in range(1, 7):
        cases = ['sham', 'low', 'high', 'low' if block % 2 else 'high']
        rng.shuffle(cases)
        for i, label in enumerate(cases, 1):
            order = sides[label].pop()
            matched = (block-1)*4 + i
            for u, d in rng.sample(CELLS, len(CELLS)):
                for j, rev in enumerate((order, 1-order), 1):
                    key = f't{block:02}-m{matched:02}-u{u}-s{d}-p{j}'
                    rows = pair(key, block, label, d, rev)
                    schedule.extend(dict(x, users=u, matched=matched) for x in rows)
    assert len({x['id'] for x in schedule+calibration}) == 416
    for u,d in CELLS:
        arm = [x for x in schedule[::4] if x['users']==u and x['seconds']==d]
        assert Counter(x['condition'] for x in arm)=={'sham':6,'low':9,'high':9}
        assert sum(x['role']=='ref' for x in arm)==12
    return calibration, schedule


def check_parity(c, u):
    key = f'parity-u{u}'
    row = dict(id=key,block=0,condition='sham',role='ref',arm='A',seconds=20,group=key,users=u,matched=0)
    result = c.run_group([row], key, retry=False)[key]
    assert result['status']=='ok'
    smoke = next(r for r in reversed([json.loads(s) for s in (DATA/'journal.jsonl').read_text().splitlines()])
                 if r['event']=='run_end')
    assert smoke['failures']==0 and smoke['peak_cpu_fraction']<=.75 and smoke['p95_latency_ms']<100


def record(c, rows, results, stage, plan_rows):
    first = rows[0]
    c.run_group(rows,first['group'],DOSE[first['condition']],retry=False)
    c.export(stage,plan_rows,results)
    for row in rows:
        result = results[row['id']]
        if result['status']=='ok':
            rid = f"night1-{stage}-b{row['block']:03d}-{row['id']}-attempt1"
            observed = json.loads((RUN/'collector/results'/rid/'run.json').read_text())
            assert (observed['users'],observed['requested_duration_s'])==(row['users'],row['seconds'])


def conduct():
    c = DurationCampaign(SimpleNamespace(run=RUN, stage='parity', **URLS))
    gate = c.gate()
    one = next(x for x in json.loads((RUN/'collector/results/smoke_gate.json').read_text())['candidates']
               if x['users']==1)
    assert one['failures']==0 and one['peak_node_cpu_fraction']<=.75 and one['p95_latency_ms']<100
    save_json(DATA/'workload-gates.json',dict(one=one,three=gate['three']))
    c.pin_state()
    calibration, schedule = plan()
    study.write(DATA/'plan.csv',schedule)
    study.write(DATA/'characterization-plan.csv',calibration)
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    freeze = dict(k=DOSE, seed=SEED, threshold=.05, recheck_above=.04, frozen_epoch=time.time(),
                  plan_sha256=digest(DATA/'plan.csv'), calibration_sha256=digest(DATA/'characterization-plan.csv'),
                  protocol_sha256=digest(BASE/'PROTOCOL.md'))
    save_json(DATA/'frozen.json',freeze)
    c.event('frozen_design',**freeze)
    deployment.install(RUN)
    c.arm_control = deployment.ArmControl(RUN/'variant')
    time.sleep(40)
    c.expected_config = None
    c.pin_state()
    for u in (1,3):
        check_parity(c,u)
    c.stage = 'calibration'
    results = {}
    c.export_all = results
    effects = []
    for i in range(0,len(calibration),2):
        rows = calibration[i:i+2]
        record(c,rows,results,c.stage,calibration)
        if all(results[x['id']]['status']=='ok' for x in rows):
            values = {x['role']:study.energy(results[x['id']]) for x in rows}
            effects.append(dict(group=rows[0]['group'],users=rows[0]['users'],condition=rows[0]['condition'],
                                log_change=math.log(values['cand']/values['ref'])))
    save_json(DATA/'characterization.json',effects)
    c.stage = 'validation'
    results = {}
    c.export_all = results
    c.event('validation_started', k=DOSE)
    try:
        for block in range(1,7):
            rows = [r for r in schedule if r['block']==block]
            def estimate(d):
                return max(d+30,st.mean(c.attempt_elapsed.get(d,[d+29]))+1.5)
            cost = sum(estimate(x['seconds']) for x in rows)
            remaining = CLOCK['deadline_monotonic'] - time.monotonic()
            c.event('block_budget', block=block, seconds=cost, remaining=remaining)
            if cost+1800 >= remaining:
                c.event('deadline_stop',next_block=block)
                break
            assert target()['scrapeInterval']=='1s'
            for i in range(0,len(rows),2):
                record(c,rows[i:i+2],results,c.stage,schedule)
            c.event('complete_block',block=block)
            atomic(DATA/'progress.md',f'# Transfer study\n\n{block} of 6 blocks and {len(results)} of 384 arms processed.\n')
    finally:
        c.export('validation',schedule,results)
        c.event('validation_finished',processed=len(results))
