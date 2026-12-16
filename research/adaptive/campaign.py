#!/usr/bin/env python3
"""Run the registered schedule using the unmodified pilot collector."""
import argparse
import csv
import datetime
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace
import urllib.parse
import urllib.request

import study

RESULT_FIELDS = ['id', 'status', 'verified_arm', 'package_j', 'checkouts', 'wall_s']
BOOT = Path('/proc/sys/kernel/random/boot_id')
NS = 'online-boutique'
KUBE = ['microk8s', 'kubectl', '--context=microk8s', '--request-timeout=8s', '-n', NS]
RESERVE = 900


def atomic(path, content):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(content)
    tmp.replace(path)


def save_json(path, data):
    atomic(path, json.dumps(data, indent=2, allow_nan=False) + '\n')


def command(args, **kw):
    return subprocess.check_output(args, timeout=kw.pop('timeout', 15), text=True, **kw)


def kubernetes(*args):
    return command(KUBE + list(args))


def get(url, path, **parameters):
    query = urllib.parse.urlencode(parameters)
    with urllib.request.urlopen(f'{url}{path}?{query}', timeout=10) as response:
        return json.load(response)


def pod_state():
    result = json.loads(kubernetes('get', 'pods', '-o', 'json'))
    state = {}
    for pod in result['items']:
        meta, status = pod['metadata'], pod['status']
        if 'deletionTimestamp' in meta:
            raise RuntimeError(f"Terminating pod: {meta['name']}")
        ready = any(c['type'] == 'Ready' and c['status'] == 'True'
                    for c in status.get('conditions', []))
        if not ready:
            raise RuntimeError(f"Unready pod: {meta['name']}")
        app = meta['labels']['app']
        if app in state:
            raise RuntimeError(f'Multiple pods for {app}')
        state[app] = {
            'pod': meta['name'], 'uid': meta['uid'], 'node': pod['spec']['nodeName'],
            'containers': [{k: c[k] for k in ('name', 'image', 'imageID', 'restartCount')}
                           for c in status['containerStatuses']],
        }
    if len(state) != 11:
        raise RuntimeError(f'Expected 11 application pods, observed {len(state)}')
    return state


def functional_trip(summary, path):
    with (path / 'requests.csv').open() as stream:
        requests = list(csv.DictReader(stream))
    start, end = summary['start_epoch'], summary['end_epoch_target']
    successful = [r for r in requests if r['operation'] == 'checkout' and r['failed'] == '0'
                  and start <= float(r['completed_epoch']) < end]
    return len(successful), len(requests)


def mark_stopped(signum, frame):
    raise KeyboardInterrupt(f'Terminated by signal {signum}')


class Campaign:
    def __init__(self, args):
        self.run = args.run.resolve()
        self.data = self.run / 'study'
        self.collector = self.run / 'collector'
        sys.path.insert(0, str(self.collector / 'research'))
        import experiment
        self.experiment = experiment
        if experiment.ROOT != self.collector:
            raise RuntimeError('Collector is not in the isolated run directory')
        self.clock = json.loads((self.run / 'clock.json').read_text())
        self.args = SimpleNamespace(host=args.host, prometheus=args.prometheus,
                                    locust=args.locust, warmup=15, seed=20261119)
        self.stage = args.stage
        self.export_all = None
        self.arm_control = None
        self.attempt_elapsed = {}
        self.infra_consecutive = 0
        self.expected_pods = None
        self.counter_keys = None
        self.expected_config = None
        self.halt = None

    def event(self, event, **fields):
        record = dict(event=event, stage=self.stage, epoch=time.time(),
                      monotonic=time.monotonic(), **fields)
        with (self.data / 'journal.jsonl').open('a') as f:
            f.write(json.dumps(record, separators=(',', ':'), allow_nan=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
        return record

    def gate(self):
        results = self.collector / 'results'
        stock = json.loads((results / 'smoke_gate.json').read_text())
        three = next(r for r in stock['candidates'] if r['users'] == 3)
        five = next(r for r in stock['candidates'] if r['users'] == 5)
        def eligible(row):
            return (row['failures'] == 0 and row['peak_node_cpu_fraction'] <= .75
                    and row['p95_latency_ms'] < 100)
        details = {'passed': eligible(three), 'fixed_users': 3, 'three': three, 'five': five,
                   'five_also_eligible': eligible(five), 'stock_selected': stock['users_selected']}
        save_json(self.data / 'three-user-gate.json', details)
        if not details['passed']:
            raise RuntimeError('Explicit three-user smoke gate failed')
        return details

    def verify_config(self):
        deploy = json.loads(kubernetes('get', 'deployments', '-o', 'json'))
        state = {d['metadata']['name']: (d['metadata']['generation'], d['spec']['replicas'])
                 for d in deploy['items']}
        if any(rep != 1 for generation, rep in state.values()) or len(state) != 11:
            raise RuntimeError('Unexpected replicas or deployment count')
        if self.expected_config is not None and state != self.expected_config:
            raise RuntimeError('Deployment configuration changed unexpectedly')
        return state

    def counter_identity(self, raw):
        keys = {}
        for name in ('node_active', 'node_idle'):
            series = raw[name]
            if len(series) != 1:
                raise RuntimeError(f'Expected one CPU package for {name}')
            keys[name] = {k: v for k, v in series[0]['metric'].items() if k != '__name__'}
            if keys[name].get('zone') != 'package':
                raise RuntimeError(f'Unexpected zone for {name}')
        if keys['node_active'] != keys['node_idle']:
            raise RuntimeError('Active and idle series refer to different packages')
        if self.counter_keys is not None and keys != self.counter_keys:
            raise RuntimeError('Package counter identity changed')
        return keys

    def pin_state(self):
        self.verify_boot()
        self.expected_pods = pod_state()
        self.expected_config = self.verify_config()
        original = self.collector / 'results/smoke-u3/prometheus_raw.json'
        self.counter_keys = self.counter_identity(json.loads(original.read_text())['metrics'])
        self.event('pin_state', pods=self.expected_pods, deployments=self.expected_config,
                   counter_keys=self.counter_keys, boot_id=self.clock['boot_id'])

    def verify_boot(self):
        if BOOT.read_text().strip() != self.clock['boot_id']:
            raise RuntimeError('Host reboot or node changed')

    def verify_state(self):
        self.verify_boot()
        state = pod_state()
        if state != self.expected_pods:
            raise RuntimeError('Unexpected pod replacement, image change or restart')
        self.verify_config()
        return state

    def attempt(self, row, attempt, group, k=0):
        seconds = int(row['seconds'])
        rid = f"night1-{self.stage}-b{int(row['block']):03d}-{row['id']}-attempt{attempt}"
        out = self.collector / 'results' / rid
        before = self.event('run_start', row=row, group=group, attempt=attempt, run_id=rid,
                            raw_path=str(out), k=k)
        verified = ''
        acknowledgement = None
        s = {}
        quality = {}
        launch = None
        status, reason = 'infrastructure', 'Interrupted before completion'
        try:
            self.verify_state()
            if self.arm_control:
                acknowledgement = self.arm_control.activate(k, seconds + 100)
            elif row['arm'] != 'A':
                raise RuntimeError('No verified positive-control deployment')
            verified = row['arm']
            launch = self.event('load_start', run_id=rid, verified_arm=verified,
                                temperature=self.experiment.temperatures(), activation=acknowledgement)
            s = self.experiment.one_run(self.args, rid, self.stage, seconds, int(row.get('users', 3)), int(row['block']))
            post = self.arm_control.verify(acknowledgement) if self.arm_control else None
            self.verify_state()
            raw = json.loads((out / 'prometheus_raw.json').read_text())['metrics']
            self.counter_identity(raw)
            actual_pods = {x['metric']['pod_name'] if 'pod_name' in x['metric'] else x['metric']['pod']
                           for x in raw['app_energy']}
            if actual_pods != {p['pod'] for p in self.expected_pods.values()}:
                raise RuntimeError('Attributed application counter pod identities differ')
            trips, requests = functional_trip(s, out)
            if requests != s['requests'] or trips <= 0:
                raise FunctionalError('Invalid count of successful work')
            if trips != s['completed_journeys']:
                # The journey tally uses measuring only, while request rows also check the
                # absolute target. A post-target callback can precede the timer greenlet.
                if (trips > s['completed_journeys'] or
                        (s['completed_journeys'] - trips) > 3 or
                        s['end_epoch'] <= s['end_epoch_target']):
                    raise FunctionalError(f"Unreconciled checkout count {trips}/{s['completed_journeys']}")
                self.event('departure', run_id=rid, reason='Checkout counter cutoff race possible',
                           interval_checkouts=trips, journey_tally=s['completed_journeys'],
                           timer_delta_s=s['end_epoch'] - s['end_epoch_target'])
            if self.arm_control:
                self.arm_control.check_counts(acknowledgement, post, trips)
            peak_cpu = max(float(v) for x in raw['node_usage'] for t, v in x['values']
                           if s['start_epoch'] <= float(t) < s['end_epoch_target'])
            quality = dict(checkouts=trips, requests=requests, failures=s['failures'],
                           package_j=s['node_package_j'], app_j=s['app_attributed_package_j'],
                           wall_s=s['wall_time_including_startup_s'], package_w=s['mean_node_package_w'],
                           checkout_per_s=trips / seconds, generator_cpu_s=s['generator_cpu_s'],
                           peak_cpu_fraction=peak_cpu, p95_latency_ms=s['p95_latency_ms'],
                           start_epoch=s['start_epoch'], end_epoch_target=s['end_epoch_target'],
                           guard_end_epoch=s['guard_end_epoch'], post_activation=post)
            status, reason = 'ok', ''
        except (Exception, KeyboardInterrupt) as error:
            status = 'functional' if isinstance(error, FunctionalError) else 'infrastructure'
            if (out / 'run.json').exists():
                s = json.loads((out / 'run.json').read_text())
                if s['failures'] > 0 or s.get('locust_failures', 0) > 0:
                    status = 'functional'
            reason = f'{type(error).__name__}: {error}'
            if isinstance(error, KeyboardInterrupt):
                raise
        finally:
            ended = self.event('run_end', row=row, group=group, attempt=attempt, run_id=rid,
                               raw_path=str(out), k=k, status=status, reason=reason,
                               verified_arm=verified, readiness=verified != '',
                               switch_s=(launch['monotonic'] - before['monotonic']) if launch else None,
                               wall_seconds=time.monotonic() - before['monotonic'],
                               temperature=self.experiment.temperatures(), **quality)
            self.attempt_elapsed.setdefault(seconds, []).append(ended['monotonic'] - before['monotonic'])
        result = dict(id=row['id'], status=status, verified_arm=verified)
        result.update({k: quality.get(k, '') for k in RESULT_FIELDS[3:]})
        self.infra_consecutive = self.infra_consecutive + 1 if status == 'infrastructure' else 0
        if self.infra_consecutive == 2:
            try:
                self.verify_state()
                for metric in ('node_active', 'node_idle', 'app_energy'):
                    raw = get(self.args.prometheus, '/api/v1/query',
                              query=self.experiment.METRICS[metric] + '[35s]')['data']['result']
                    if len(raw) != (11 if metric == 'app_energy' else 1):
                        raise RuntimeError(f'Unexpected {metric} series count')
                    if any(len(s['values']) < 5 for s in raw):
                        raise RuntimeError(f'Insufficient recent {metric} samples')
                self.event('infrastructure_diagnosis', resolution='Current readiness and native scrape health pass')
            except Exception as error:
                self.event('infrastructure_diagnosis', resolution='unresolved', reason=str(error))
                self.halt = 'Consecutive infrastructure failures with unresolved diagnosis'
        if self.infra_consecutive > 2:
            self.halt = 'Additional infrastructure failure after the single diagnosis'
        return result

    def fits(self, rows, reserve=RESERVE):
        # Include setup/collection/switch time and guard beyond the nominal
        # measurement. A retry is separately screened against the deadline.
        def budget(duration):
            samples = self.attempt_elapsed.get(duration, [])
            return max(duration + 36, max(samples, default=0) + 3)
        return (time.monotonic() + sum(budget(int(r['seconds'])) for r in rows) + reserve
                < self.clock['deadline_monotonic'])

    def run_group(self, rows, key, k=0, retry=True, remaining=()):
        self.event('group_start', group=key, ids=[r['id'] for r in rows])
        final = {}
        try:
            for attempt in (1, 2):
                answers = {}
                for row in rows:
                    final[row['id']] = self.attempt(row, attempt, key, k if row['arm'] == 'B' else 0)
                    answers[row['id']] = final[row['id']]
                    if self.halt:
                        raise Halt(self.halt)
                statuses = {r['status'] for r in answers.values()}
                if (retry and attempt == 1 and 'infrastructure' in statuses
                        and 'functional' not in statuses and self.fits([*rows, *remaining])):
                    self.event('replay', group=key, reason='Transient infrastructure/monitoring failure')
                    continue
                break
        finally:
            if self.export_all is not None:
                self.export_all.update(final)
            self.event('group_end', group=key, statuses={k: r['status'] for k, r in final.items()})
        return final

    def export(self, stem, plans, values):
        name = self.data / f'{stem}-results.csv'
        temp = name.with_suffix('.csv.tmp')
        with temp.open('w', newline='') as f:
            out = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
            out.writeheader()
            out.writerows(values.get(r['id'], {'id': r['id'], 'status': 'not_run'}) for r in plans)
        temp.replace(name)

    def checkpoint(self, stem, block, plan, results):
        self.export(stem, plan, results)
        counts = {status: sum(r['status'] == status for r in results.values())
                  for status in ('ok', 'infrastructure', 'functional')}
        counts['not_run'] = len(plan) - len(results)
        self.event('checkpoint', block=block, counts=counts)
        atomic(self.data / 'REPORT.partial.md', f'# Adaptive campaign checkpoint\n\n'
               f'{stem}, through block {block} at {datetime.datetime.now(datetime.UTC).isoformat()}.\n\n'
               f'{counts["ok"]} valid, {counts["infrastructure"]} invalid infrastructure, '
               f'{counts["functional"]} functional failures and {counts["not_run"]} unrun rows.\n')

    def baseline(self):
        self.gate()
        plans = study.read(self.data / 'baseline-plan.csv')
        if plans != [{k: str(v) for k, v in r.items()} for r in study.baseline()]:
            raise RuntimeError('Submitted baseline order differs from frozen generator')
        results = {}
        self.export_all = results
        block = '0'
        self.pin_state()
        try:
            for block in dict.fromkeys(r['block'] for r in plans):
                rows = [r for r in plans if r['block'] == block]
                if not self.fits(rows):
                    self.event('departure', reason='Next complete baseline block does not fit')
                    break
                self.run_group(rows, f'baseline-{block}')
                self.checkpoint('baseline', block, plans, results)
        finally:
            self.checkpoint('baseline', block, plans, results)
            self.export_all = None

    def dry_run(self):
        plans = study.read(self.data / 'baseline-plan.csv')
        assert plans == [{k: str(v) for k, v in r.items()} for r in study.baseline()]
        assert len(plans) == 80 and len({r['id'] for r in plans}) == 80
        attempts = [f"night1-baseline-b{int(r['block']):03d}-{r['id']}-attempt{i}"
                    for r in plans for i in (1, 2)]
        assert len(set(attempts)) == 160
        assert self.fits(plans)
        print(f'{len(plans)} rows, {len(attempts)} unique attempt IDs; '
              f'{sum(int(r["seconds"]) + 36 for r in plans)} s startup estimate, {RESERVE} s reserve')


class FunctionalError(RuntimeError):
    pass


class Halt(RuntimeError):
    pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['baseline', 'dry-run', 'adaptive'])
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--host', required=True)
    parser.add_argument('--prometheus', required=True)
    parser.add_argument('--locust', required=True)
    args = parser.parse_args()
    c = Campaign(args)
    signal.signal(signal.SIGTERM, mark_stopped)
    if args.stage == 'dry-run':
        return c.dry_run()
    with (c.run / 'campaign.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        c.event('stage_start', process_id=os.getpid(), deadline=c.clock)
        try:
            if args.stage == 'baseline':
                if (c.data / 'baseline-results.csv').exists():
                    raise RuntimeError('Baseline already started, preserve existing data')
                c.baseline()
            else:
                from adaptive import run_adaptive
                run_adaptive(c)
        except (Exception, KeyboardInterrupt) as error:
            c.event('stage_end', status='stopped', reason=f'{type(error).__name__}: {error}')
            raise
        c.event('stage_end', status='finished')


if __name__ == '__main__':
    main()
