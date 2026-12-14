"""Archive native Prometheus package scrapes and interpolate full-cost intervals."""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
import time

from campaign import get, save_json

STEMS = ('active', 'idle')
EXPRS = {kind: 'kepler_node_cpu_' + kind + '_joules_total{zone="package"}' for kind in STEMS}


class PackageTrace:
    def __init__(self, path):
        with path.open() as f:
            rows = list(csv.DictReader(f))
        self.epochs = [float(r['epoch']) for r in rows]
        self.counters = [[float(r[kind + '_j']) for r in rows] for kind in STEMS]
        self.segments = [int(r['segment']) for r in rows]

    def energy(self, start, end):
        if not (self.epochs and self.epochs[0] <= start < end <= self.epochs[-1]):
            return None
        a = bisect.bisect_right(self.epochs, start) - 1
        b = bisect.bisect_left(self.epochs, end)
        if self.segments[a] != self.segments[b]:
            return None

        def value(values, t):
            upper = bisect.bisect_left(self.epochs, t, a, b + 1)
            if self.epochs[upper] == t:
                return values[upper]
            lower = upper - 1
            proportion = (t - self.epochs[lower]) / (self.epochs[upper] - self.epochs[lower])
            return values[lower] + proportion * (values[upper] - values[lower])

        delta = sum(value(x, end) - value(x, start) for x in self.counters)
        return delta if delta >= 0 else None


def collect(url, start, end, folder, archive_name):
    if not (start < end <= time.time()):
        raise ValueError('Invalid trace interval')
    series_for_kind = {kind: {} for kind in STEMS}
    source_dir = folder / 'trace-raw'
    source_dir.mkdir(exist_ok=True)
    identity = {}
    chunk_high = math.floor(start) + 600
    for boundary in range(chunk_high, math.ceil(end) + 612, 600):
        hi = min(boundary, math.ceil(end) + 8, math.floor(time.time()))
        if hi <= start:
            continue
        chunk_path = source_dir / f'{hi}.json'
        if chunk_path.exists():
            responses = json.loads(chunk_path.read_text())
        else:
            responses = {kind: get(url, '/api/v1/query', query=f'{expr}[620s]', time=hi)
                         for kind, expr in EXPRS.items()}
            save_json(chunk_path, responses)
        for kind in STEMS:
            result = responses[kind]['data']['result']
            for row in result:
                labels = {k: v for k, v in row['metric'].items() if k != '__name__'}
                key = json.dumps(labels, sort_keys=True)
                identity[key] = labels
                samples = series_for_kind[kind]
                for epoch, v in row['values']:
                    value = float(v)
                    seen = samples.get(epoch)
                    if seen and seen != (key, value):
                        samples[epoch] = ('ambiguous', math.nan)
                    elif not seen:
                        samples[epoch] = (key, value)
        if hi >= math.ceil(end) + 8:
            break

    common = set(series_for_kind['active']) & set(series_for_kind['idle'])
    epochs = sorted(t for t in common if start - 15 <= t <= end + 15)
    out_path = folder / archive_name
    segment = 0
    prev = None
    deviations = []
    with out_path.open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['epoch', 'active_j', 'idle_j', 'package_j', 'segment'])
        for epoch in epochs:
            key_a, a = series_for_kind['active'][epoch]
            key_i, i = series_for_kind['idle'][epoch]
            if key_a != key_i or not (math.isfinite(a) and math.isfinite(i)):
                deviations.append({'epoch': epoch, 'reason': 'mismatched or ambiguous package identity'})
                prev = None
                segment += 1
                continue
            if prev:
                t, key, prev_a, prev_i = prev
                if epoch - t > 10.5 or key != key_a or a < prev_a - 1e-6 or i < prev_i - 1e-6:
                    deviations.append({'epoch': epoch, 'previous_epoch': t,
                                       'reason': 'gap >10.5 s, reset, or changed package identity'})
                    segment += 1
            writer.writerow([epoch, a, i, a + i, segment])
            prev = (epoch, key_a, a, i)
    trace = PackageTrace(out_path)
    overview = dict(requested_start_epoch=start, requested_end_epoch=end,
                    first_epoch=trace.epochs[0] if trace.epochs else None,
                    last_epoch=trace.epochs[-1] if trace.epochs else None,
                    interval_package_j=trace.energy(start, end), native_samples=len(trace.epochs),
                    unmatched_native_timestamps=len(set(series_for_kind['active']) ^ set(series_for_kind['idle'])),
                    broken_segments=deviations, metric_labels=list(identity.values()))
    save_json(folder / 'trace-integrity.json', overview)
    return overview


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--end', type=float, default=None)
    args = parser.parse_args()
    clock = json.loads((args.run / 'clock.json').read_text())
    url = json.loads((args.run / 'endpoints.json').read_text())['prometheus']
    end = args.end or time.time() - 12
    print(json.dumps(collect(url, clock['start_epoch'], end, args.run / 'study', 'package-trace.csv'), indent=2))
