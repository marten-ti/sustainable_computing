"""Prospective paired validation of the fixed 45 s rule in CONFIRM.md."""
import hashlib
import json
import random
import statistics
import time
from types import SimpleNamespace

from design import DurationCampaign, pair
from control import DATA, RUN, URLS, HERE, CLOCK, deployment, save_json, target
from campaign import atomic
import study


def plan():
    rng = random.Random(20261216)
    schedule = []
    for block in range(1, 11):
        entries = [('low', j % 2) for j in range(4)]
        entries.extend([('high', 0), ('high', 1), ('high', block % 2), ('sham', 1 - block % 2)])
        rng.shuffle(entries)
        for i, (level, reverse) in enumerate(entries, 1):
            for j in (1, 2):
                key = f'f{block:02}-d{i:02}-p{j}'
                schedule.extend(pair(key, block, level, 45, reverse if j == 1 else 1 - reverse))
    assert len({r['id'] for r in schedule}) == len(schedule) == 320
    return schedule


def conduct():
    c = DurationCampaign(SimpleNamespace(run=RUN, stage='parity', **URLS))
    c.gate()
    c.pin_state()
    schedule = plan()
    study.write(DATA/'plan.csv', schedule)
    freeze = json.loads((DATA/'frozen.json').read_text())
    params = freeze['k']
    assert params == dict(low=139, high=176, mid=158, sham=0)
    freeze['parent_plan_sha256'] = freeze['plan_sha256']
    freeze['plan_sha256'] = hashlib.sha256((DATA/'plan.csv').read_bytes()).hexdigest()
    freeze.update(policy_epoch=time.time(), recheck_above=.04, seconds=45)
    save_json(DATA/'frozen.json', freeze)
    c.event('frozen_design', protocol_hash=hashlib.sha256((HERE/'CONFIRM.md').read_bytes()).hexdigest(),
            plan_hash=freeze['plan_sha256'])
    deployment.install(RUN)
    c.arm_control = deployment.ArmControl(RUN/'variant')
    time.sleep(40)
    c.expected_config = None
    c.pin_state()
    spot = dict(id='parity', block=0, condition='sham', role='ref', arm='A', seconds=20, group='parity')
    assert c.run_group([spot], 'parity', retry=False)['parity']['status'] == 'ok'
    smoke = next(r for r in reversed([json.loads(s) for s in (DATA/'journal.jsonl').read_text().splitlines()])
                 if r['event']=='run_end')
    assert smoke['failures']==0 and smoke['peak_cpu_fraction']<=.75 and smoke['p95_latency_ms']<100
    c.stage = 'validation'
    results = {}
    c.export_all = results
    c.event('validation_started', k=params)
    try:
        for block in range(1, 11):
            rows = [r for r in schedule if r['block']==block]
            budget = max(76, statistics.mean(c.attempt_elapsed.get(45, [74])) + 1.5)
            if time.monotonic() + budget*len(rows) + 900 >= CLOCK['deadline_monotonic']:
                c.event('deadline_stop', next_block=block, seconds_per_arm=budget)
                break
            assert target()['scrapeInterval']=='1s'
            for i in range(0, len(rows), 2):
                first = rows[i]
                c.run_group(rows[i:i+2], first['group'], params[first['condition']], retry=False)
                c.export('validation', schedule, results)
            c.event('complete_block', block=block)
            atomic(DATA/'progress.md', f'# Independent 45 s study\n\n{block} blocks complete. '
                   f'{len(results)} of {len(schedule)} scheduled arms processed.\n')
    finally:
        c.export('validation', schedule, results)
        c.event('validation_finished', processed=len(results))

