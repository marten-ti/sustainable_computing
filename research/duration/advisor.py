"""Offline duration selection and a two-look advisory rule. No cluster access."""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict


def positive(value):
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise ValueError('expected a positive, finite value')
    return x


def ratio(row):
    """A trusted adapter must verify the quality of both arms before scoring."""
    if row.get('valid') is not True:
        raise ValueError('arm integrity or functional quality check failed')
    a = positive(row['ref_j']) / positive(row['ref_units'])
    b = positive(row['cand_j']) / positive(row['cand_units'])
    return positive(b / positive(a))


def score(pairs, threshold=5., recheck=4.):
    if not (0 <= recheck < positive(threshold)):
        raise ValueError('recheck must be below the alert threshold')
    if len(pairs) not in (1, 2):
        raise ValueError('supply one initial pair and at most one repeat')
    first = pairs[0]
    if first['order'] not in ('AB', 'BA') or not first['context'] or not first['id']:
        raise ValueError('missing order, context or pair identity')
    value = ratio(first)
    if value <= 1 + recheck / 100:
        return dict(result='no_alert', pairs=1, change_pct=100*(value-1))
    if len(pairs) == 1:
        return dict(result='repeat', pairs=1, change_pct=100*(value-1), order=first['order'][::-1])
    second = pairs[1]
    if (second['order'] != first['order'][::-1] or second['context'] != first['context']
            or not second['id'] or second['id'] == first['id']):
        raise ValueError('repeat must be fresh, reversed and from the same context')
    combined = math.exp((math.log(value) + math.log(ratio(second))) / 2)
    return dict(result='alert' if combined > 1+threshold/100 else 'no_alert',
                pairs=2, change_pct=100*(combined-1))


def advise(rows, threshold=5., ceiling=.05, detection=.8, minimum=10,
           max_seconds=math.inf, max_joules=math.inf, objective='joules', bounds=False):
    """Screen matched samples. A selected window still needs prospective validation."""
    if not (0 <= ceiling < detection <= 1 and minimum >= 1 and positive(threshold)):
        raise ValueError('invalid reliability criteria')
    if bounds:
        from scipy.stats import beta
    grid = defaultdict(dict)
    for r in rows:
        if r['condition'] not in ('low', 'high'):
            continue
        d = int(r['seconds'])
        name = r['group']
        if not name or d <= 0 or name in grid[d]:
            raise ValueError('duplicate group or invalid duration')
        grid[d][name] = (r['condition'], positive(1+float(r['effect_pct'])/100),
                         positive(r['wall_s_projected']), positive(r['package_j_projected']))
    if not grid:
        raise ValueError('no observations')
    identity = None
    curve = []
    sustained = True
    for d, group in sorted(grid.items(), reverse=True):
        labels = {key: v[0] for key, v in group.items()}
        if identity is not None and labels != identity:
            raise ValueError('unmatched group or changed control label across windows')
        identity = labels
        item = dict(seconds=d, wall_s=statistics.mean(v[2] for v in group.values()),
                    joules=statistics.mean(v[3] for v in group.values()))
        for level in ('low','high'):
            subset = [v for v in group.values() if v[0] == level]
            n = len(subset)
            if not n:
                raise ValueError('both independently labelled control classes are required')
            k = sum(v[1] > 1+threshold/100 for v in subset)
            bound = k/n
            if bounds:
                if level == 'low':
                    bound = float(beta.ppf(.975, k+1, n-k)) if k < n else 1.
                else:
                    bound = float(beta.ppf(.025, k, n-k+1)) if k else 0.
            item[level] = dict(n=n, alerts=k, rate=k/n, criterion=bound)
            sustained &= n >= minimum and (bound <= ceiling if level == 'low' else bound >= detection)
        item['sustained'] = sustained
        item['eligible'] = sustained and item['wall_s'] <= max_seconds and item['joules'] <= max_joules
        curve.append(item)
    best = min((x for x in curve if x['eligible']), key=lambda x: (x[objective],x['seconds']), default=None)
    return dict(result='candidate_for_validation' if best else 'abstain',
                seconds=best['seconds'] if best else None, curve=curve[::-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for mode in ('score', 'advise'):
        arg = commands.add_parser(mode)
        arg.add_argument('file', type=argparse.FileType('r'))
        arg.add_argument('--threshold', type=float, default=5.)
        if mode == 'score':
            arg.add_argument('--recheck', type=float, default=4.)
        else:
            arg.add_argument('--ceiling', type=float, default=.05)
            arg.add_argument('--detection', type=float, default=.8)
            arg.add_argument('--minimum', type=int, default=10)
            arg.add_argument('--max-seconds', type=positive, default=math.inf)
            arg.add_argument('--max-joules', type=positive, default=math.inf)
            arg.add_argument('--objective', choices=['joules','wall_s'], default='joules')
            arg.add_argument('--bounds', action='store_true')
    args = vars(parser.parse_args())
    command, stream = args.pop('command'), args.pop('file')
    try:
        if command == 'score':
            result = score(json.load(stream), **args)
        else:
            result = advise(csv.DictReader(stream), **args)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        print(json.dumps(dict(result='abstain', error=str(exc))))
        raise SystemExit(2)


if __name__ == '__main__':
    main()
