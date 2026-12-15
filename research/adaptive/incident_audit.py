"""Preserve read-only evidence for the service restarts and failed test run."""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import sys
import time

from campaign import command, get, kubernetes, save_json


def journal(unit, start, end):
    return command(['journalctl', '--utc', '--since', f'@{int(start)}', '--until', f'@{int(end)}',
                    '-u', unit, '--no-pager', '-o', 'short-iso']).splitlines()


def audit(run):
    data = run / 'study'
    collector = run / 'collector'
    events = [json.loads(line) for line in (data / 'journal.jsonl').read_text().splitlines()]
    incidents = [e for e in events if e['event'] == 'run_end' and e['stage'] == 'test'
                 and e['status'] == 'functional']
    state = next(e['pods'] for e in events if e['event'] == 'pin_state' and e['stage'] == 'test')
    restored = json.loads((data / 'restoration.json').read_text())['pods']
    changed = {name for name, old in state.items() if old != restored[name] and name != 'checkoutservice'}
    pods = json.loads(kubernetes('get', 'pods', '-o', 'json'))
    states = {}
    for pod in pods['items']:
        name = pod['metadata']['labels']['app']
        if name in changed:
            fields = ('reason', 'exitCode', 'startedAt', 'finishedAt', 'signal', 'containerID')
            states[name] = {
                'test': state[name], 'restored': restored[name],
                'last_termination': [{k: c.get('lastState', {}).get('terminated', {}).get(k) for k in fields}
                                     for c in pod['status']['containerStatuses']],
            }
    ids = {term['containerID'].removeprefix('containerd://') for pod in states.values()
           for term in pod['last_termination'] if term['containerID']}
    sys.path.insert(0, str(collector / 'research'))
    import experiment
    url = json.loads((run / 'endpoints.json').read_text())['prometheus']
    results = []
    for incident in incidents:
        rid = incident['run_id']
        folder = collector / 'results' / rid
        timing = json.loads((folder / 'run.json').read_text())
        by_op = defaultdict(list)
        with (folder / 'requests.csv').open() as f:
            for row in csv.DictReader(f):
                if row['failed'] == '1':
                    by_op[row['operation']].append(float(row['completed_epoch']))
        query_time = timing['guard_end_epoch'] + 4
        window = math.ceil(query_time - timing['warmup_start_epoch'] + 15)
        metrics = {name: get(url, '/api/v1/query', query=f'{expr}[{window}s]', time=query_time)['data']['result']
                   for name, expr in experiment.METRICS.items()}
        retrospective = folder / 'prometheus_retrospective.json'
        save_json(retrospective, dict(queried_at_epoch=query_time, fetched_at_epoch=time.time(),
                   validity='functional failure; excluded from decision analysis', metrics=metrics))
        runtime = journal('snap.microk8s.daemon-containerd', timing['start_epoch'], query_time)
        kubelet = journal('snap.microk8s.daemon-kubelite', timing['start_epoch'], query_time)
        results.append(dict(run_id=rid, measured_start_epoch=timing['start_epoch'],
             measured_end_epoch=timing['end_epoch_target'], requests=timing['requests'],
             failures=timing['failures'], failed_fraction=timing['failure_rate'],
             failed_operations={op: dict(count=len(seq), first_epoch=min(seq), last_epoch=max(seq))
                                for op, seq in sorted(by_op.items())},
             retrospective_prometheus=str(retrospective.relative_to(run)),
             runtime_entries=[line for line in runtime if any(cid in line for cid in ids)],
             kubelet_entries=[line for line in kubelet if any(cid in line for cid in ids)]))
    save_json(data / 'incident-evidence.json', dict(audited_epoch=time.time(),
              changed_non_checkout_pods=states, functional_runs=results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    audit(args.run.resolve())
