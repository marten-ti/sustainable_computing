"""Generate the analysis and a standalone Markdown report from campaign artifacts."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, UTC
from itertools import combinations
import json
import math
from pathlib import Path
import statistics as st
import time

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

import study
from package_trace import PackageTrace

BOOTSTRAPS = 20_000
SEED = 20261214
DURATIONS = (15, 30, 60, 120, 300)


def read(path):
    return study.read(path) if path.exists() else []


def json_file(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def csv_out(path, rows, empty=('status',)):
    fields = list(dict.fromkeys(key for row in rows for key in row)) or list(empty)
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def fmt(value, digits=2):
    if value is None or not math.isfinite(value):
        return 'Unavailable'
    return f'{value:,.{digits}f}'


def pct(value, digits=1):
    return (fmt(value * 100, digits) + '%') if value is not None and math.isfinite(value) else 'Unavailable'


def mean(rows):
    sample = [x for x in rows if x is not None]
    return st.mean(sample) if sample else None


def cv(x, axis=0):
    return np.std(x, ddof=1, axis=axis) / np.mean(x, axis=axis)


def interval(x):
    finite = np.asarray(x)[np.isfinite(x)]
    return tuple(np.percentile(finite, [2.5, 97.5])) if finite.size else (None, None)


def dep(x, y):
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return float(stats.spearmanr(x, y).statistic)


def lag(y):
    return dep(y[:-1], y[1:])


def table(headers, rows):
    return ('| ' + ' | '.join(headers) + ' |\n| ' + ' | '.join('---' for _ in headers) + ' |\n'
            + '\n'.join('| ' + ' | '.join(map(str, row)) + ' |' for row in rows))


def save_plot(fig, folder, name):
    fig.savefig(folder / f'{name}.png', dpi=180, bbox_inches='tight', facecolor='white')
    plt.close(fig)


class Analysis:
    def __init__(self, path):
        self.run = path
        self.data = path / 'study'
        self.figures = self.data / 'figures'
        self.figures.mkdir(exist_ok=True)
        self.clock = json_file(path / 'clock.json', {})
        journal = self.data / 'journal.jsonl'
        self.events = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        self.ends = [r for r in self.events if r['event'] == 'run_end']
        self.by_id = {r['row']['id']: r for r in self.ends}
        self.starts = {r['run_id']: r for r in self.events if r['event'] == 'run_start'}
        self.launches = {r['run_id']: r for r in self.events if r['event'] == 'load_start'}
        trace_file = self.data / 'package-trace.csv'
        self.trace = PackageTrace(trace_file) if trace_file.exists() else None
        self.integrity = json_file(self.data / 'trace-integrity.json', {})
        self.plans = {stem: read(self.data / f'{stem}-plan.csv') for stem in ('baseline', 'test')}
        self.rows = {stem: {r['id']: r for r in read(self.data / f'{stem}-results.csv')}
                     for stem in self.plans}
        self.groups = defaultdict(dict)
        for event in self.events:
            if event['event'] in ('group_start', 'group_end'):
                self.groups[event['group']][event['event']] = event
        self.selection = json_file(self.data / 'selection.json')
        self.calibration = json_file(self.data / 'calibration.json', {})
        self.restoration = json_file(self.data / 'restoration.json')
        self.quality = {}
        self.drift = []
        self.baseline_metrics = []
        self.ratios = []
        self.long_bins = []
        self.decisions = []
        self.policy = []
        self.pair_differences = []
        self.scenarios = []

    def energy(self, a, b):
        return self.trace.energy(a, b) if self.trace and a and b else None

    def event(self, event, stage=None, last=False):
        items = [r for r in self.events if r['event'] == event and (stage is None or r['stage'] == stage)]
        return items[-1 if last else 0] if items else {}

    def transform_attempts(self):
        rows = []
        for r in self.ends:
            id_ = r['run_id']
            start = self.starts[id_]
            launch = self.launches.get(id_, {})
            temp = launch.get('temperature', {})
            temperature = temp.get('coretemp/temp1_input')
            phase = None
            if 'start_epoch' in r:
                folder = self.run / 'collector/results' / id_
                path = folder / 'prometheus_raw.json'
                raw = json_file(path, {})
                samples = raw.get('metrics', {}).get('node_active', [])
                if samples:
                    stamps = [float(t) for t, _ in samples[0]['values'] if float(t) <= r['start_epoch']]
                    phase = r['start_epoch'] - max(stamps) if stamps else None
            a, b = start['epoch'], r['epoch']
            energy = self.energy(a, b)
            measured_trace_j = self.energy(r.get('start_epoch'), r.get('end_epoch_target'))
            in_window_j = r.get('package_j')
            trace_error_j = measured_trace_j - in_window_j if measured_trace_j is not None and in_window_j is not None else None
            full_run_j = self.energy(launch.get('epoch'), launch.get('epoch', 0) + r.get('wall_s', 0))
            row = dict(id=r['row']['id'], stage=r['stage'], block=r['row']['block'],
                       duration_s=int(r['row']['seconds']), arm=r['row']['arm'],
                       role=r['row'].get('role', ''), run_id=id_, attempt=r['attempt'], group=r['group'],
                       status=r['status'], reason=r['reason'], k=r['k'], raw_path=r['raw_path'],
                       began_epoch=a, ended_epoch=b, elapsed_s=r['monotonic'] - start['monotonic'],
                       full_attempt_package_j=energy, collector_wall_s=r.get('wall_s'),
                       collector_full_run_package_j=full_run_j, package_j=in_window_j,
                       trace_measured_window_package_j=measured_trace_j, trace_measurement_delta_j=trace_error_j,
                       app_j=r.get('app_j'), package_w=r.get('package_w'), checkout_count=r.get('checkouts'),
                       checkout_per_s=r.get('checkout_per_s'), requests=r.get('requests'),
                       failures=r.get('failures'), generator_cpu_s=r.get('generator_cpu_s'),
                       peak_cpu_fraction=r.get('peak_cpu_fraction'), p95_latency_ms=r.get('p95_latency_ms'),
                       initial_package_c=temperature, scrape_phase_s=phase)
            if r.get('checkouts'):
                row['package_j_per_checkout'] = r['package_j'] / r['checkouts']
            rows.append(row)
        self.quality = {r['id']: r for r in rows}
        matched = [r['trace_measurement_delta_j'] for r in rows if r['trace_measurement_delta_j'] is not None]
        self.trace_matches = len(matched)
        self.trace_max_error_j = max(map(abs, matched), default=None)
        csv_out(self.data / 'run-attempts.csv', rows, empty=('id', 'status'))

    def baseline(self):
        valid = self.rows['baseline']
        blocks = sorted({int(r['block']) for r in self.plans['baseline']
                         if all(valid.get(f"b{int(r['block']):02d}-{t}", {}).get('status') == 'ok'
                                for t in DURATIONS)})
        self.complete = blocks
        if not blocks:
            return
        metrics = {'package_j': 'Package J', 'package_j_per_checkout': 'Package J/checkout',
                   'app_j': 'Attributed application J', 'checkout_per_s': 'Successful checkouts/s'}
        grid = [[self.quality[f'b{b:02d}-{t}'] for t in DURATIONS] for b in blocks]
        rng = np.random.default_rng(SEED)
        n = len(blocks)
        iid = rng.integers(0, n, size=(BOOTSTRAPS, n))
        adjacent = [i for i in range(n - 2) if blocks[i + 2] == blocks[i] + 2]
        moving = None
        if adjacent:
            bases = rng.choice(adjacent, size=(BOOTSTRAPS, math.ceil(n / 3)))
            moving = (bases[:, :, None] + np.arange(3)[None, None, :]).reshape(BOOTSTRAPS, -1)[:, :n]
        for metric, label in metrics.items():
            series = np.array([[r[metric] for r in samples] for samples in grid])
            for i, t in enumerate(DURATIONS):
                group = [r[i] for r in grid]
                wall = mean([r['collector_wall_s'] for r in group])
                total_j = mean([r['collector_full_run_package_j'] for r in group])
                c = float(cv(series[:, i])) if n >= 2 else math.nan
                self.baseline_metrics.append(dict(metric=metric, label=label, duration_s=t, n=n,
                    mean=series[:, i].mean(), sd=series[:, i].std(ddof=1) if n >= 2 else math.nan, cv=c,
                    wall_s=wall, wall_times_cv_squared=wall * c ** 2 if wall else None,
                    full_run_package_j=total_j,
                    full_run_j_covered=sum(r['collector_full_run_package_j'] is not None for r in group)))
            if n < 2:
                continue
            with np.errstate(divide='ignore', invalid='ignore'):
                observed_cv = cv(series)
                iid_cv = cv(series[iid], axis=1)
                moving_cv = cv(series[moving], axis=1) if moving is not None else None
                for other in (120, 15, 60):
                    i = DURATIONS.index(other)
                    estimate = observed_cv[-1] / observed_cv[i]
                    draws = iid_cv[:, -1] / iid_cv[:, i]
                    sensitivity = (moving_cv[:, -1] / moving_cv[:, i] if moving_cv is not None else np.array([]))
                    lo, hi = interval(draws)
                    moving_lo, moving_hi = interval(sensitivity)
                    self.ratios.append(dict(metric=metric, numerator_s=300, denominator_s=other,
                        estimate=estimate, lower_95=lo, upper_95=hi, moving3_lower_95=moving_lo,
                        moving3_upper_95=moving_hi, bootstrap_undefined=BOOTSTRAPS - np.isfinite(draws).sum(),
                        moving3_undefined=len(sensitivity) - np.isfinite(sensitivity).sum(),
                        moving3_sequences=len(adjacent)))
        csv_out(self.data / 'baseline-metrics.csv', self.baseline_metrics)
        csv_out(self.data / 'baseline-cv-ratios.csv', self.ratios)
        self.baseline_diagnostics(grid)

    def baseline_diagnostics(self, grid):
        rows = sorted([r for block in grid for r in block], key=lambda r: r['began_epoch'])
        norm = {t: st.mean(row['package_j_per_checkout'] for row in rows if row['duration_s'] == t)
                for t in DURATIONS}
        for order, r in enumerate(rows, 1):
            t = r['duration_s']
            drift_row = dict(run_id=r['run_id'], order=order, block=r['block'], duration_s=t,
                             pct_deviation=100 * (r['package_j_per_checkout'] / norm[t] - 1),
                             initial_package_c=r['initial_package_c'], scrape_phase_s=r['scrape_phase_s'])
            self.drift.append(drift_row)
            if t == 300:
                self.bins(r)
        csv_out(self.data / 'baseline-drift.csv', self.drift)
        csv_out(self.data / 'baseline-long-bins.csv', self.long_bins)
        metrics = self.baseline_metrics
        fig, ax = plt.subplots(layout='constrained', figsize=(8.4, 4.7))
        for metric, label in dict((r['metric'], r['label']) for r in metrics).items():
            group = [r for r in metrics if r['metric'] == metric]
            ax.plot([r['duration_s'] for r in group], [100 * r['cv'] for r in group], 'o-', label=label)
        ax.set(xlabel='Measured duration (s)', ylabel='Sample coefficient of variation (%)', xticks=DURATIONS)
        ax.legend(frameon=False)
        save_plot(fig, self.figures, 'baseline-cv')
        fig, axs = plt.subplots(1, 3, layout='constrained', figsize=(11.5, 4.1), sharey=True)
        for ax, (field, label) in zip(axs, (('order', 'Run order'), ('initial_package_c', 'Package temp. at start (°C)'),
                                           ('scrape_phase_s', 'Seconds since last native scrape'))):
            for d in DURATIONS:
                compatible = [r for r in self.drift if r['duration_s'] == d and r[field] is not None]
                ax.scatter([r[field] for r in compatible], [r['pct_deviation'] for r in compatible],
                           s=14, alpha=.7, label=f'{d} s')
            ax.axhline(0, color='0.7', linewidth=.8)
            ax.set_xlabel(label)
        axs[0].set_ylabel('Deviation in package J/checkout (%)')
        axs[-1].legend(frameon=False, loc='best', fontsize='small')
        save_plot(fig, self.figures, 'baseline-drift')
        if self.long_bins:
            fig, axs = plt.subplots(1, 2, layout='constrained', figsize=(9.4, 3.8))
            for ax, (field, label) in zip(axs, (('power_w', 'Package power (W)'),
                                               ('checkouts_s', 'Successful checkouts/s'))):
                for block in grid:
                    rid = block[-1]['run_id']
                    rs = [r for r in self.long_bins if r['run_id'] == rid and r[field] is not None]
                    ax.plot([r['offset_s'] + 15 for r in rs], [r[field] for r in rs], alpha=.3, color='C0')
                ax.set(xlabel='Bin midpoint (s from measurement start)', ylabel=label)
            save_plot(fig, self.figures, 'baseline-300s-within-run')

    def bins(self, run):
        event = self.by_id[run['id']]
        folder = self.run / 'collector/results' / run['run_id']
        start = event['start_epoch']
        raw = json_file(folder / 'prometheus_raw.json', {}).get('metrics', {})
        counters = [np.array(x['values'], dtype=float) for key in ('node_active', 'node_idle') for x in raw.get(key, [])]
        times = [float(r['completed_epoch']) for r in read(folder / 'requests.csv')
                 if r['operation'] == 'checkout' and r['failed'] == '0']
        for offset in range(0, 300, 30):
            a, b = start + offset, start + offset + 30
            bin_j = sum(float(np.interp(b, x[:, 0], x[:, 1]) - np.interp(a, x[:, 0], x[:, 1]))
                        for x in counters) if len(counters) == 2 else None
            self.long_bins.append(dict(run_id=run['run_id'], block=run['block'], offset_s=offset,
                power_w=bin_j / 30 if bin_j is not None else None,
                checkouts_s=sum(a <= t < b for t in times) / 30))

    def test_analysis(self):
        plan = defaultdict(list)
        for r in self.plans['test']:
            plan[(int(r['seconds']), int(r['pairs']), r['comparison'], int(r['block']))].append(r)
        rows = self.rows['test']
        for (t, pairs, comparison, block), scheduled in plan.items():
            key = f'{block}-{t}s-x{pairs}-{comparison}'
            grouped = self.groups.get(key, {})
            first = grouped.get('group_start', {})
            last = grouped.get('group_end', {})
            first_epoch, last_epoch = first.get('epoch'), last.get('epoch')
            elapsed = last.get('monotonic', 0) - first['monotonic'] if last and first else None
            attempts = [r for r in self.ends if r['stage'] == 'test' and r['group'] == key]
            work = [rows.get(r['id'], {}) for r in scheduled]
            statuses = sorted({r.get('status', 'not_run') for r in work})
            state = 'valid' if statuses == ['ok'] else ('invalid' if first else 'not_run')
            if not first and rows and comparison == 'AB' and not any(
                    r['id'] in rows for r in scheduled):
                state = 'omitted_fallback'
            change = None
            refs, orders = [], []
            if state == 'valid':
                ratios = []
                for i in range(1, pairs + 1):
                    pair = [r for r in scheduled if int(r['pair']) == i]
                    assert sorted(r['role'] for r in pair) == ['cand', 'ref']
                    roles = {r['role']: rows[r['id']] for r in pair}
                    assert all(rows[r['id']]['verified_arm'] == r['arm'] for r in pair)
                    ref, cand = [study.energy(roles[role]) for role in ('ref', 'cand')]
                    refs.append(ref)
                    orders.append(pair[0]['role'])
                    ratio = math.log(cand / ref)
                    reversed_ratio = -math.log(ref / cand)
                    assert math.isclose(ratio, reversed_ratio, abs_tol=1e-12)
                    ratios.append(ratio)
                change = st.mean(ratios)
            self.decisions.append(dict(block=block, duration_s=t, pairs=pairs, comparison=comparison,
                status=state, ids=' '.join(r['id'] for r in scheduled), run_statuses=' '.join(statuses),
                first_roles=' '.join(orders), attempts=len(attempts), begin_epoch=first_epoch,
                end_epoch=last_epoch, full_decision_s=elapsed,
                full_decision_package_j=self.energy(first_epoch, last_epoch),
                ref_j_per_checkout=mean(refs), log_effect=change,
                effect_fraction=math.expm1(change) if change is not None else None,
                alert=int(change > math.log1p(.01)) if change is not None else None))
        csv_out(self.data / 'decisions.csv', self.decisions, empty=('block', 'status'))
        by_policy = defaultdict(list)
        for r in self.decisions:
            by_policy[r['duration_s'], r['pairs'], r['comparison']].append(r)
        rng = np.random.default_rng(SEED + 3)
        for (t, pairs, kind), group in sorted(by_policy.items()):
            ordered = sorted(group, key=lambda x: x['block'])
            valid = [r for r in ordered if r['status'] == 'valid']
            incurred = [r for r in ordered if r['status'] in ('valid', 'invalid')]
            n, attempted = len(valid), len(incurred)
            hits = sum(r['alert'] for r in valid)
            low, high = study.interval(hits, n) if n else (None, None)
            effect_array = np.array([r['log_effect'] for r in valid])
            change = math.expm1(effect_array.mean()) if n else None
            effect_range = interval(np.expm1(effect_array[rng.integers(0, n, size=(BOOTSTRAPS, n))].mean(axis=1))) if n >= 2 else (None, None)
            costs = [r['full_decision_package_j'] for r in incurred if r['full_decision_package_j'] is not None]
            complete_costs = [r['full_decision_package_j'] for r in valid if r['full_decision_package_j'] is not None]
            min_cost, max_cost = np.percentile(complete_costs, [10, 90]) if complete_costs else (None, None)
            invalid = attempted - n
            elapsed = mean([r['full_decision_s'] for r in incurred])
            cost = mean(costs)
            self.policy.append(dict(duration_s=t, pairs=pairs, comparison=kind, planned=len(group),
                attempted=attempted, valid=n, invalid=invalid, alerts=hits, rate=hits/n if n else None,
                exact_lower=low, exact_upper=high, floor_rate=hits/attempted if attempted else None,
                ceiling_rate=(hits + invalid)/attempted if attempted else None,
                geometric_effect=change, effect_lower=effect_range[0], effect_upper=effect_range[1],
                wall_s=elapsed, wall_s_per_100=100 * elapsed if elapsed is not None else None,
                wall_covered=sum(r['full_decision_s'] is not None for r in incurred),
                full_decision_wall_s_sum=sum(r['full_decision_s'] for r in incurred if r['full_decision_s'] is not None),
                full_decision_package_j_sum=sum(costs) if costs else None,
                complete_valid_wall_s=mean([r['full_decision_s'] for r in valid]),
                complete_valid_package_j=mean(complete_costs),
                valid_energy_covered=len(complete_costs),
                package_j=cost, package_j_per_100=100 * cost if cost is not None else None,
                energy_covered=len(costs), cost_p10=min_cost, cost_p90=max_cost,
                ref_j_per_checkout=mean([r['ref_j_per_checkout'] for r in valid]),
                lag_1_spearman=lag(effect_array),
                temporal_spearman=dep([r['block'] for r in valid], list(effect_array))))
        csv_out(self.data / 'policies.csv', self.policy, empty=('duration_s', 'comparison'))
        self.compare_policies(rng, by_policy)
        self.payback()
        if any(r['valid'] for r in self.policy):
            self.test_plots()

    def compare_policies(self, rng, by_policy):
        for kind in ('AA', 'AB'):
            keys = sorted(key for key in by_policy if key[2] == kind)
            for x, y in combinations(keys, 2):
                valid = [{r['block']: r for r in by_policy[key] if r['status'] == 'valid'} for key in (x, y)]
                common = sorted(set(valid[0]) & set(valid[1]))
                if not common:
                    continue
                left, right = [[v[b] for b in common] for v in valid]
                n = len(common)
                indices = rng.integers(0, n, size=(BOOTSTRAPS, n)) if n >= 2 else None
                dl = np.array([r['log_effect'] - s['log_effect'] for r, s in zip(left, right)])
                da = np.array([r['alert'] - s['alert'] for r, s in zip(left, right)])
                lo, hi = interval(da[indices].mean(axis=1)) if indices is not None else (None, None)
                elo, ehi = interval(np.expm1(dl[indices].mean(axis=1))) if indices is not None else (None, None)
                self.pair_differences.append(dict(comparison=kind, policy_left=f'{x[0]}s x{x[1]}',
                    policy_right=f'{y[0]}s x{y[1]}', n=n, common_blocks=' '.join(map(str, common)),
                    alert_rate_difference=da.mean(), alert_rate_lower=lo, alert_rate_upper=hi,
                    geometric_effect_ratio_minus_one=math.expm1(dl.mean()), effect_lower=elo, effect_upper=ehi))
        csv_out(self.data / 'paired-policy-differences.csv', self.pair_differences)

    def payback(self):
        by = {(r['duration_s'], r['pairs'], r['comparison']): r for r in self.policy}
        for (t, k, comparison), ab in by.items():
            if comparison != 'AB':
                continue
            aa = by.get((t, k, 'AA'))
            if aa is None:
                continue
            q, alpha = ab['rate'], aa['rate']
            energy_ref = aa['ref_j_per_checkout']
            r = ab['geometric_effect']
            for prevalence in (.001, .01, .05):
                for fixed in (.5, 1.):
                    def cost(c0, c1, q_, alpha_):
                        if None in (c0, c1, q_, alpha_):
                            return None
                        return ((1 - prevalence) * c0 + prevalence * c1) * (
                            1 + (1 - prevalence) * alpha_ + prevalence * q_)

                    def operations(cost_, q_, r_):
                        if None in (cost_, q_, r_, energy_ref):
                            return None
                        denom = prevalence * q_ * fixed * energy_ref * r_
                        return cost_ / denom if denom > 0 else math.inf

                    c = cost(aa['complete_valid_package_j'], ab['complete_valid_package_j'], q, alpha)
                    lo = cost(aa['cost_p10'], ab['cost_p10'], ab['exact_lower'], aa['exact_lower'])
                    hi = cost(aa['cost_p90'], ab['cost_p90'], ab['exact_upper'], aa['exact_upper'])
                    self.scenarios.append(dict(duration_s=t, pairs=k, prevalence=prevalence, fraction_fixed=fixed,
                        detection=q, false_alarm=alpha, achieved_fraction=r, local_reference_j=energy_ref,
                        cost_with_rechecks_j_per_change=c, break_even_operations=operations(c, q, r),
                        favorable_operations=operations(lo, ab['exact_upper'], ab['effect_upper']),
                        adverse_operations=operations(hi, ab['exact_lower'], ab['effect_lower'])))
        csv_out(self.data / 'break-even-scenarios.csv', self.scenarios)

    def test_plots(self):
        fig, axs = plt.subplots(1, 2, layout='constrained', figsize=(9.6, 4.2), sharey=True)
        for ax, kind, color in zip(axs, ('AA', 'AB'), ('C0', 'C1')):
            subset = [r for r in self.policy if r['comparison'] == kind]
            for i, r in enumerate(subset):
                if r['rate'] is not None:
                    p = r['rate']
                    ax.errorbar(100 * p, i, xerr=[[max(0, 100 * (p - r['exact_lower']))],
                                                 [max(0, 100 * (r['exact_upper'] - p))]],
                                color=color, fmt='o', capsize=3)
            ax.set_yticks(range(len(subset)), [f"{r['duration_s']} s × {r['pairs']}" for r in subset])
            ax.set(xlabel='Percentage of valid decisions with alerts', title='A/A false alarms' if kind == 'AA' else 'A/B detections',
                   xlim=(-2, 102))
            ax.axvline(5 if kind == 'AA' else 80, color='0.55', linestyle=':')
        save_plot(fig, self.figures, 'test-alerts')
        fig, axs = plt.subplots(1, 2, layout='constrained', figsize=(11, 4.2), sharey=True)
        for ax, kind in zip(axs, ('AA', 'AB')):
            for r in self.policy:
                if r['comparison'] != kind:
                    continue
                matches = [d for d in self.decisions if d['status'] == 'valid' and
                           (d['duration_s'], d['pairs'], d['comparison']) ==
                           (r['duration_s'], r['pairs'], r['comparison'])]
                ordered = sorted(matches, key=lambda d: d['block'])
                ax.plot([d['block'] for d in ordered], [100 * d['effect_fraction'] for d in ordered],
                        'o-', markersize=3, label=f"{r['duration_s']} s × {r['pairs']}")
            ax.set(xlabel='Fresh test block', title=kind)
            ax.axhline(1, color='0.6', linestyle=':')
        axs[0].set_ylabel('Geometric candidate change (%)')
        axs[0].legend(frameon=False, fontsize='small')
        save_plot(fig, self.figures, 'test-block-drift')

    def trace_periods(self):
        def at(event, stage=None, last=False):
            return self.event(event, stage=stage, last=last).get('epoch')

        end = self.integrity.get('requested_end_epoch')
        bounds = [
            ('Whole job through trace cutoff', self.clock.get('start_epoch'), end),
            ('Initial setup and smoke', self.clock.get('start_epoch'), at('stage_start', 'baseline')),
            ('Experiment 0 including waits and failed attempts', at('stage_start', 'baseline'), at('stage_end', 'baseline')),
            ('Selection through last guard and stock scoring', at('decision_cost_accounting_start'), at('test_end_after_score')),
            ('Adaptive policy selection', at('selection_start'), at('selection_end')),
            ('Tuning and confirmation only', at('calibration_start'), at('calibration_end')),
            ('Independent decisions including inter-decision waits and scoring', at('test_start'), at('test_end_after_score')),
            ('Restoration', at('test_end_after_score'), at('restored')),
            ('Post-restoration verification and reporting through trace cutoff', at('restored'), end),
        ]
        rows = [dict(period=name, begin_epoch=a, end_epoch=b, wall_s=b-a if a and b else None,
                     package_j=self.energy(a, b)) for name, a, b in bounds]
        csv_out(self.data / 'job-cost-periods.csv', rows)
        return table(['Interval', 'Wall s', 'Package J'], [(r['period'], fmt(r['wall_s'], 0),
                       fmt(r['package_j'], 0)) for r in rows])

    def simulation(self):
        sims = read(self.data / 'simulation.csv')
        if not sims:
            return 'Selection did not produce baseline-conditional simulations.'
        indexed = {(int(r['seconds']), int(r['pairs']), float(r['shift_pct'])): float(r['modeled_rate']) for r in sims}
        shifts = (.5, 1., 2., 5.)
        fig, axs = plt.subplots(1, 2, layout='constrained', figsize=(9.4, 4), sharey=True)
        for k, ax in enumerate(axs, 1):
            for d in DURATIONS:
                ax.plot(shifts, [100 * indexed[d, k, shift] for shift in shifts], 'o-', label=f'{d} s')
            ax.set(ylim=(-2, 102), xticks=shifts, xlabel='Modeled increase (%)', title=f'{k} pair' + ('s' if k > 1 else ''))
            ax.axhline(80, color='0.7', linestyle=':')
        axs[0].set_ylabel('Conditional alert rate (%)')
        axs[-1].legend(frameon=False, loc='lower right', fontsize='small')
        save_plot(fig, self.figures, 'baseline-conditional-simulation')
        rows = [(d, k, *[pct(indexed[d, k, shifted]) for shifted in shifts]) for d in DURATIONS for k in (1, 2)]
        return table(['Duration s', 'Pairs', '+0.5%', '+1%', '+2%', '+5%'], rows)

    def verify_scores(self):
        stock = self.data / 'score.txt'
        if not stock.exists():
            return
        selected = [r for r in self.policy if r['valid']]
        lines = stock.read_text().splitlines()
        assert len(lines) == len(selected), 'Policy counts differ from the stock scoring helper'
        for r in selected:
            prefix = f"('{r['duration_s']}', '{r['pairs']}', '{r['comparison']}')"
            expected = f"{prefix}: {r['alerts']}/{r['valid']} alerts"
            assert any(line.startswith(expected) for line in lines), expected

    def report(self):
        self.transform_attempts()
        self.baseline()
        self.test_analysis()
        self.verify_scores()
        ratio = next((r for r in self.ratios if r['metric'] == 'package_j_per_checkout'
                      and r['denominator_s'] == 120), {})
        effect = self.calibration.get('confirmed_fraction')
        measured = [r for r in self.policy if r['comparison'] == 'AB' and r['valid']]
        prospect = []
        for r in measured:
            aa = next(s for s in self.policy if s['comparison'] == 'AA' and
                      (s['duration_s'], s['pairs']) == (r['duration_s'], r['pairs']))
            if aa['rate'] is not None and r['rate'] >= .8 and aa['rate'] <= .05:
                prospect.append((mean([r['complete_valid_wall_s'], aa['complete_valid_wall_s']]) or math.inf,
                                 mean([r['complete_valid_package_j'], aa['complete_valid_package_j']]), r))
        winner = min(prospect, key=lambda x: (x[0], x[2]['duration_s'], x[2]['pairs'])) if prospect else None
        r_point, r_low, r_high = (ratio.get(key) for key in ('estimate', 'lower_95', 'upper_95'))
        if r_point is None or not math.isfinite(r_point):
            stability = 'The 300 s to 120 s stability comparison is unavailable.'
        else:
            evidence = ('The interval includes equal CV.' if r_low is None or r_low <= 1 <= r_high
                        else ('The interval favors 300 s.' if r_high < 1 else 'The interval favors 120 s.'))
            stability = (f"The 300 s to 120 s CV ratio for package J/checkout was **{fmt(r_point)}** "
                         f"(95% block-bootstrap interval {fmt(r_low)} to {fmt(r_high)}). {evidence} "
                         "The protocol specified no materiality margin.")
        achieved = (f"Four fresh 60 s confirmation pairs estimated **{pct(effect, 2)}** at "
                    f"K = {self.calibration.get('confirmed_k')}. "
                    + ('The estimate fell inside the +1.5% to +2.5% target.' if self.calibration.get('in_target')
                       else 'The estimate fell outside the +1.5% to +2.5% target.')) if effect is not None else (
                    'A reliable positive control was not confirmed. Real detection remains unmeasured.')
        observed = ', '.join(f"{r['duration_s']} s × {r['pairs']} {r['comparison']} {r['alerts']}/{r['valid']}"
                             for r in self.policy if r['valid'])
        nomination = (f"**{winner[2]['duration_s']} s × {winner[2]['pairs']} per arm**, averaging roughly "
                      f"{fmt(winner[0], 1)} s and {fmt(winner[1], 0)} package J per complete decision across A/A and A/B. "
                      "It met both point targets and had the lowest mean observed wall cost among qualifying policies."
                      if winner else 'No policy qualified for nomination under the two observed point targets.')
        restoration = ('Verified original checkout spec, running image IDs, application readiness and frontend health.'
                       if self.restoration else 'Restoration verification is unavailable. Check the stage and watchdog logs.')
        smoke = json_file(self.data / 'three-user-gate.json', {})
        timing = self.integrity.get('requested_end_epoch', self.events[-1]['epoch'] if self.events else time.time())
        started = self.clock.get('start_epoch', timing)
        deadline = self.clock.get('deadline_epoch')
        failures = Counter(r['status'] for r in self.ends)
        schedules = []
        for stem in ('baseline', 'test'):
            statuses = Counter(r['status'] for r in self.rows[stem].values())
            omitted = len(self.plans[stem]) - len(self.rows[stem])
            schedules.append((stem, len(self.plans[stem]), statuses['ok'], statuses['infrastructure'],
                              statuses['functional'], statuses['not_run'], omitted))
        start_label = datetime.fromtimestamp(started, UTC).isoformat()
        end_label = datetime.fromtimestamp(timing, UTC).isoformat()
        deadline_label = datetime.fromtimestamp(deadline, UTC).isoformat() if deadline else 'Unavailable'
        lines = [
            '# Adaptive overnight energy regression study', '',
            '**Online Boutique on a dedicated single-node MicroK8s benchmark host**', '',
            '## Five answers', '',
            f'1. **Did five minutes improve stability?** {stability}',
            f'2. **How large was the injected effect?** {achieved}',
            f'3. **How often did alerts fire?** {observed or "There are no valid independent decisions to score."}',
            f'4. **Which policy merits independent validation?** {nomination}',
            '5. **What remains uncertain?** False alarms are sparsely estimated, runs share one host and session, '
            'and a checkout CPU intervention represents one regression mechanism. Package energy includes background '
            'work and the co-located generator.', '',
            '## Execution and accounting', '',
            f'The trace spans the study from {start_label} through {end_label} ({fmt((timing-started)/3600, 3)} h). '
            f'The monotonic deadline was set to correspond to {deadline_label}. {restoration} The second system was deferred.', '',
            'The ZIP’s START-HERE.md and the separate protocol attachment were byte-identical. The supplied baseline '
            'schedule and adaptive scoring helper were preserved. The run used the locally verified public main revision '
            '578ca64c840b79e410fa6796fcf860d955bf5dc2, an isolated collector with a fresh results directory, and the existing pilot '
            'Locust and Prometheus collection code. Pilot results played no part in selection or testing.', '',
            table(['Phase', 'Plan rows', 'Valid', 'Infrastructure invalid', 'Functional failures', 'Unrun recorded',
                   'Rows omitted or not finalized'], schedules), '',
            f'The attempt journal records {len(self.ends)} finished attempts, including {failures["infrastructure"]} '
            f'infrastructure-invalid and {failures["functional"]} functional failures. The elapsed time and package cost '
            'include attempts before retry when those intervals are bracketed. run-attempts.csv lists every finished attempt '
            'and its raw location. journal.jsonl additionally records interrupted and planned work, switch acknowledgements, '
            'cutoff discrepancies, stage boundaries and retry reasons.', '',
        ]
        incident = self.data / 'incident.md'
        if incident.exists():
            lines[lines.index('## Execution and accounting') + 2:lines.index('## Execution and accounting') + 2] = [
                incident.read_text().rstrip(), '']
        if smoke:
            three, five = smoke['three'], smoke['five']
            lines += [
                f'Three-user smoke recorded {three["failures"]} failures, peak CPU '
                f'{pct(three["peak_node_cpu_fraction"])} and p95 latency {fmt(three["p95_latency_ms"])} ms. '
                f'Five users recorded {five["failures"]} failures, peak CPU {pct(five["peak_node_cpu_fraction"])} '
                f'and p95 latency {fmt(five["p95_latency_ms"])} ms. The user count stayed fixed at three.', '',
            ]
        lines += [
            'The closed-loop workload had no think time and used seed 20261119. Warm-up lasted 15 s under load and '
            'the cutoff guard lasted 11 s under load. Package energy sums raw Kepler active and idle counter deltas '
            'interpolated at the target boundaries. Successful checkout completion rows in the same half-open interval '
            'provide the denominator. Pod attribution and throughput are secondary metrics. The retained per-attempt '
            'files include HTTP operation mix, latency, failures, generator CPU, temperatures and both energy cutoffs.', '',
            'The controller checks pod IDs, deployment generation, restart counts, replicas, boot and package labels. '
            'Measurement gates require positive work and energy, bracketed native samples, gaps at most 10.5 s, timer '
            'drift below 0.5 s, a completed guard, successful Locust exit and failures at most 0.1%. '
            'The frozen pilot Locust exit policy is stricter for measured functional failures.', '',
            self.trace_periods(), '',
            f'The trace integrity audit records {self.integrity.get("native_samples", 0)} native package observations '
            f'and {len(self.integrity.get("broken_segments", []))} flagged segment breaks. Interval costs spanning '
            'a gap, counter reset, label change or unbracketed boundary are reported as unavailable. '
            'Package measurements do not measure electricity at the wall. Final file packaging follows the last trace cutoff.', '',
            f'Independent interpolation from the archived trace cross-checks {self.trace_matches} measured intervals. '
            f'The largest absolute difference from the original collector was {fmt(self.trace_max_error_j, 6)} J.', '',
            '## Experiment 0. Duration and variability', '',
            f'{len(self.complete)} complete randomized blocks contribute to the CV estimates. Each block contains '
            'one run at each of 15, 30, 60, 120 and 300 s. CV is sample SD divided by the sample mean.', '',
        ]
        if self.baseline_metrics:
            primary = {r['duration_s']: r for r in self.baseline_metrics if r['metric'] == 'package_j_per_checkout'}
            cv_index = {(r['duration_s'], r['metric']): r['cv'] for r in self.baseline_metrics}
            lines += [table(['s', 'Mean J/checkout', 'Package J CV', 'J/checkout CV', 'App J CV', 'Throughput CV',
                             'Mean run wall s', 'Mean full-run J', 'Wall × CV²'],
                            [(t, fmt(primary[t]['mean'], 4), *[pct(cv_index[t, m], 3) for m in
                             ('package_j', 'package_j_per_checkout', 'app_j', 'checkout_per_s')],
                              fmt(primary[t]['wall_s']), fmt(primary[t]['full_run_package_j'], 0),
                              fmt(primary[t]['wall_times_cv_squared'], 6)) for t in DURATIONS]), '',
                      '![CV by duration](figures/baseline-cv.png)', '',
                      '![Order, starting temperature and scrape phase](figures/baseline-drift.png)', '']
        if self.ratios:
            lines += [table(['Metric', 'Comparison', 'CV ratio', 'Paired 95% interval', 'Adjacent 3-block 95% interval',
                             'Undefined paired draws'],
                            [(r['metric'], f"300/{r['denominator_s']}", fmt(r['estimate'], 3),
                              f"{fmt(r['lower_95'], 3)} to {fmt(r['upper_95'], 3)}",
                              f"{fmt(r['moving3_lower_95'], 3)} to {fmt(r['moving3_upper_95'], 3)}",
                              r['bootstrap_undefined']) for r in self.ratios]), '',
                      'Intervals use 20,000 percentile resamples of jointly sampled complete blocks and seed 20261214. '
                      'The temporal sensitivity repeats the analysis with overlapping runs of three consecutive observed '
                      'block numbers and truncates each bootstrap sample to the original block count. The analysis is '
                      'exploratory, and an equivalence margin was not registered.', '']
        if self.drift:
            lines += [table(['Diagnostic against within-duration deviation', 'Spearman ρ', 'Runs'],
                            [(field, fmt(dep([r[key] for r in self.drift if r[key] is not None],
                                             [r['pct_deviation'] for r in self.drift if r[key] is not None]), 3),
                              sum(r[key] is not None for r in self.drift))
                             for key, field in (('order', 'Run order'), ('initial_package_c', 'Package temperature'),
                                                ('scrape_phase_s', 'Scrape phase'))]), '']
        if self.long_bins:
            outcomes = defaultdict(dict)
            for r in self.long_bins:
                if r['offset_s'] in (0, 270):
                    outcomes[r['run_id']][r['offset_s']] = r
            changes = {}
            for key, name in (('power_w', 'package W'), ('checkouts_s', 'checkout/s')):
                vals = [r[270][key] - r[0][key] for r in outcomes.values()
                        if r[270][key] is not None and r[0][key] is not None]
                changes[name] = fmt(st.median(vals)) if vals else 'Unavailable'
            lines += ['![Within-run 30-second trajectories](figures/baseline-300s-within-run.png)', '',
                      f'Across the 300 s runs, the median last-bin minus first-bin change was {changes["package W"]} W '
                      f'and {changes["checkout/s"]} successful checkouts/s. The 30 s bins diagnose within-run drift '
                      'and do not add independent observations.', '']
        lines += ['## Frozen selection and conditional projections', '']
        if self.selection:
            metrics = self.selection['metrics']
            picked = self.selection['policies']
            winners = self.selection['winners']
            methods = {'wall_s': 'lowest elapsed cost', 'cv': 'lowest package J/checkout CV',
                       'efficiency': 'lowest elapsed cost × CV²'}
            reasons = [methods[key] for key, t in winners.items() if t == 300]
            if reasons:
                reason_300 = 'The five-minute duration entered the policy set with ' + ', '.join(reasons) + '.'
            elif any(t == 300 for t, _ in picked):
                reason_300 = 'The five-minute duration filled the remaining vacancy as the second-ranked efficiency duration.'
            else:
                reason_300 = 'The five-minute duration won none of the ranking criteria and did not fill a vacancy.'
            lines += [f"The three ranked winners were {winners['wall_s']} s for elapsed cost, {winners['cv']} s for "
                      f"stability and {winners['efficiency']} s for elapsed cost × CV². The final policies were "
                      + ', '.join(f'{t} s × {k} per arm' for t, k in picked) + '.', '',
                      reason_300, '',
                      table(['Duration s', 'Wall s', 'CV', 'Wall × CV²'],
                            [(t, fmt(metrics[str(t)]['wall_s']), pct(metrics[str(t)]['cv'], 3),
                              fmt(metrics[str(t)]['efficiency'], 6)) for t in DURATIONS]), '']
        lines += [self.simulation(), '']
        if self.selection:
            lines += ['![Conditional simulation curves](figures/baseline-conditional-simulation.png)', '',
                      'Each cell uses 10,000 simulated decisions that sample distinct baseline observations within a '
                      'decision. A constant log shift models the regression. The projections depend on baseline noise '
                      'and exchangeability, and do not supply independent test replications.', '']
        lines += ['## Experiment 1. Controlled intervention', '', achieved, '']
        parity = json_file(self.data / 'parity.json')
        if parity:
            original, sham = parity['original'], parity['instrumented']
            lines += [f"The K=0 build passed the same three-user smoke gate. Original and K=0 p95 latency were "
                      f"{fmt(original['p95_latency_ms'])} and {fmt(sham['p95_latency_ms'])} ms, with peak CPU "
                      f"{pct(original['peak_node_cpu_fraction'])} and {pct(sham['peak_cpu_fraction'])}. "
                      "The frontend checked expected response markers, including completion of the mock order.", '']
        if self.calibration.get('tuning'):
            lines += [table(['K', 'Two pair changes', 'Geometric change'],
                            [(r['k'], ' / '.join(pct(x, 2) for x in r['pairs']), pct(r['geometric_fraction'], 2))
                             for r in self.calibration['tuning']]), '']
        if self.calibration.get('confirmation_pair_fractions'):
            changes = self.calibration['confirmation_pair_fractions']
            lines += ['Confirmation pair changes were ' + ', '.join(pct(x, 2) for x in changes)
                      + f". The sample SD on the log scale was {fmt(self.calibration['confirmation_sample_sd_log'], 4)}.", '']
        if (self.run / 'variant/build.json').exists():
            lines += ['The original checkout image carried a locally compiled Go 1.23.4 binary from the pinned upstream '
                      'revision as a read-only mount while instrumented. Both arms used that same binary. A watcher '
                      'reloaded a private leased file, and every run checked acknowledgement, token and post-run '
                      'invocation and operation counts. The counts cover activation through the loaded guard and are '
                      'separate from the measured-window checkout denominator. Expired settings execute zero extra '
                      'SHA-256 operations.', '']
        lines += ['## Experiment 2. Independent screening', '',
                  'Within each decision, candidate minus reference on the log J/checkout scale follows the assigned '
                  'roles even for candidate-first pairs. A decision alerts strictly above +1% after averaging pair '
                  'log ratios. A/A estimates false alarms and A/B estimates detection at the achieved shift.', '']
        if self.policy:
            lines += [table(['Policy', 'Type', 'Alerts/valid', 'Valid-only exact 95% interval', 'Attempted', 'Invalid',
                             'Attempted-denominator bounds', 'Geometric change (bootstrap 95%)', 'Lag-1 ρ'],
                            [(f"{r['duration_s']} s × {r['pairs']}", r['comparison'],
                              f"{r['alerts']}/{r['valid']}", f"{pct(r['exact_lower'])} to {pct(r['exact_upper'])}",
                              r['attempted'], r['invalid'], f"{pct(r['floor_rate'])} to {pct(r['ceiling_rate'])}",
                              f"{pct(r['geometric_effect'], 2)} ({pct(r['effect_lower'], 2)} to {pct(r['effect_upper'], 2)})",
                              fmt(r['lag_1_spearman'], 3)) for r in self.policy]), '',
                      'The lower attempted-denominator value counts invalid attempts as no alert. For A/A, the upper '
                      'bound also shows the adverse case when every invalid attempt would have alerted. Effect intervals '
                      'resample observed decisions for one policy and comparison type at a time. Paired policy '
                      'differences resample block IDs shared by both policies.', '']
            if any(r['valid'] for r in self.policy):
                lines += ['![Exact alert rate intervals](figures/test-alerts.png)', '',
                          '![Decision effect by fresh block](figures/test-block-drift.png)', '']
        if self.pair_differences:
            lines += [table(['Comparison', 'Left policy', 'Right policy', 'Common blocks', 'Alert difference (95% interval)'],
                            [(r['comparison'], r['policy_left'], r['policy_right'], r['n'],
                              f"{pct(r['alert_rate_difference'])} ({pct(r['alert_rate_lower'])} to {pct(r['alert_rate_upper'])})")
                             for r in self.pair_differences]), '']
        if measured:
            test = self.rows['test']
            arms = defaultdict(list)
            for row in self.plans['test']:
                key = row['id']
                if row['comparison'] == 'AB' and test.get(key, {}).get('status') == 'ok':
                    arm_row = self.quality[key]
                    arms[(int(row['seconds']), int(row['pairs']), row['arm'])].append(arm_row)
            lines += [table(['Policy', 'A/B arm', 'Runs', 'Package W', 'Checkout/s', 'HTTP p95 ms',
                             'Generator CPU s/run', 'Failures'],
                            [(f'{d} s × {k}', arm, len(group),
                              fmt(mean([r['package_w'] for r in group])),
                              fmt(mean([r['checkout_per_s'] for r in group])),
                              fmt(mean([r['p95_latency_ms'] for r in group])),
                              fmt(mean([r['generator_cpu_s'] for r in group])),
                              sum(r['failures'] for r in group))
                             for (d, k, arm), group in sorted(arms.items())]), '',
                      'These run-level descriptive means show whether a change in energy per checkout coincided '
                      'with a change in power or throughput.', '']
        lines += ['A two-sided exact 95% interval from 0/24 false alarms still reaches about 14.2% under independent '
                  'decisions. Serial dependence can further limit the information. Treat all observed point targets '
                  'as screening decisions and use a separate validation campaign.', '',
                  '## Experiment 4. Decision cost and illustrative break-even', '']
        if self.policy:
            def scale(value):
                return value * 100 if value is not None else None
            lines += [table(['Policy', 'Type', 'Valid s/decision', 'Valid wall s/100', 'Valid package J/decision',
                             'Valid package J/100', 'All attempts wall s', 'All attempts package J', 'Cost trace coverage'],
                            [(f"{r['duration_s']} s × {r['pairs']}", r['comparison'],
                              fmt(r['complete_valid_wall_s']), fmt(scale(r['complete_valid_wall_s']), 0),
                              fmt(r['complete_valid_package_j'], 0), fmt(scale(r['complete_valid_package_j']), 0),
                              fmt(r['full_decision_wall_s_sum'], 0), fmt(r['full_decision_package_j_sum'], 0),
                              f"{r['energy_covered']}/{r['attempted']}") for r in self.policy]), '']
        lines += ['Full decision cost covers readiness, arm switches, startup, warm-up, measured windows, guards, '
                  'collection, and replays within the decision. Measured-window joules remain separately available '
                  'in the run data. The per-decision and per-100 values use full valid decisions. All-attempt totals '
                  'include the partial decisions and their costs. Selection, deployment, calibration and scoring '
                  'are separately timed in the job intervals.', '',
                  'The illustrative per-change model uses the gross package joules of complete decisions as a proxy for '
                  'incremental test cost and charges one same-policy recheck per initial alert. It assumes that the fraction fixed '
                  'includes follow-up triage, that each change triggers one decision, and that the observed real and '
                  'sham alert rates apply at the corresponding achieved shift. Local reference joules per checkout '
                  'stand in for unknown production energy. Break-even operations equal cost per change divided by '
                  'regression prevalence × detection probability × fraction fixed × reference energy per operation '
                  '× achieved fractional regression. The favorable and adverse columns combine decision-cost '
                  'percentiles, alert limits and achieved-effect limits. They are illustrative scenarios.', '']
        def operations(x):
            return 'No finite payback' if x is not None and math.isinf(x) else fmt(x, 0)
        if self.scenarios:
            lines += [table(['Policy', 'Prevalence', 'Fixed', 'J/change with rechecks', 'Operations', 'Favorable', 'Adverse'],
                            [(f"{r['duration_s']} s × {r['pairs']}", pct(r['prevalence']), pct(r['fraction_fixed']),
                              fmt(r['cost_with_rechecks_j_per_change'], 0), operations(r['break_even_operations']),
                              operations(r['favorable_operations']), operations(r['adverse_operations']))
                             for r in self.scenarios]), '']
        else:
            lines += ['No break-even point is estimated without observed sensitivity and a confirmed positive effect.', '']
        lines += ['## Limitations and next experiments', '',
                  '- Validate the chosen alert rule on unseen sessions, a wider range of hosts and several realistic '
                  'regression classes. With zero false alerts, at least 72 independent A/A decisions are needed for a '
                  'two-sided exact 95% upper limit under 5%. Dependence or one false alert requires more evidence.',
                  '- Establish why the currency and payment containers were killed before another long campaign. '
                  'Keep container lifecycle evidence alongside the next run journal.', '',
                  '- Replicate the 120 s and 300 s contrast across independent sessions and prespecify a practical '
                  'stability margin. Track throughput and latency as co-outcomes when changing the generator or load.',
                  '- Measure production operations and wall-plug or whole-machine energy separately. The co-located '
                  'generator, single machine, resource contention, five-second counter cadence and modeled pod '
                  'attribution constrain interpretation.',
                  '- A single randomized session reduces systematic order effects but cannot isolate background '
                  'maintenance, temperature, exporter overhead or slower drift. The efficiency ranking assumes '
                  'independent observations and is sensitive to small differences in estimated CV.', '',
                  '## Raw artifacts and reproduction', '',
                  'The original pilot checkout remains separate. baseline-results.csv and test-results.csv use '
                  'the registered result schema. calibration-results.csv and calibration.json retain the separate '
                  'tuning runs. run-attempts.csv supplies raw paths, and package-trace.csv plus trace-raw/ preserve '
                  'native trace samples. manifest.json identifies the software and host. See REPRODUCE.md for '
                  'the repository-relative commands and artifact inventory.', '',
                  '## Research basis', '',
                  '- Measurement protocol, controls and reproducibility. [Ardito et al., 2019](https://onlinelibrary.wiley.com/doi/10.1155/2019/5284645)',
                  '- Repetition and effect-size uncertainty in systems benchmarks. [Kalibera and Jones, 2013](https://kar.kent.ac.uk/33611/45/p63-kaliber.pdf)',
                  '- Mutation-based exploration of test workloads for finding energy regressions. [Danglot, Falleri and Rouvoy, 2021](https://arxiv.org/abs/2108.05691)',
                  '- Injected energy mutations in Android testing. [μDroid](https://seal.ics.uci.edu/projects/mudroid/)',
                  '- Exact interval construction for proportions. [NIST Dataplot](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm)', '']
        notes = self.data / 'operator-decisions.md'
        if notes.exists():
            lines += [notes.read_text().rstrip(), '']
        departures = [r for r in self.events if r['event'] in ('departure', 'infrastructure_diagnosis', 'fallback')]
        if departures:
            lines += ['## Departures and diagnostic actions', '']
            for r in departures:
                details = r.get('reason') or r.get('resolution', '')
                lines += [f"- {r['stage']} at {datetime.fromtimestamp(r['epoch'], UTC).isoformat()} — {details}"]
            lines += ['']
        (self.data / 'REPORT.md').write_text('\n'.join(lines))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    Analysis(args.run.resolve()).report()
