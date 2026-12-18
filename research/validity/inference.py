"""Prespecified inference. All inputs are log ratios from entire matched pairs."""
import math
from statistics import mean, stdev
from scipy.stats import t, spearmanr, pearsonr

TARGETS = {'lower': 4, 'upper': 6}
KINDS = (*TARGETS, 'anchor', 'sham')


def pct(x):
    return 100 * math.expm1(x)


def interval(x, family=1):
    """Two-sided 95% family coverage if the marginal t intervals are valid."""
    if len(x) < 2:
        return math.nan, math.nan
    radius = t.ppf(1 - .025/family, len(x)-1) * stdev(x)/math.sqrt(len(x))
    return mean(x) - radius, mean(x) + radius


def adjacent(values):
    """Use only the original consecutive pairs of blocks, even when data are missing."""
    return {(b+1)//2: mean([values[b], values[b+1]]) for b in sorted(values)
            if b % 2 and b+1 in values}


def criteria(kind, n, minimum, point, lo, hi):
    target = TARGETS[kind]
    side = hi < 5 if kind == 'lower' else lo > 5
    inside = lo > target-1 and hi < target+1
    close = abs(point-target) <= .5
    return dict(minimum=minimum, side=int(side), inside=int(inside), close=int(close),
                qualified=int(n >= minimum and inside and close))


def estimate(values, kind, minimum):
    x = list(values.values())
    point = pct(mean(x)) if x else math.nan
    lo, hi = map(pct, interval(x, family=4))
    a, b = map(pct, interval(x))
    return dict(n=len(x), change_pct=point, lo_pct=lo, hi_pct=hi,
                pointwise_lo_pct=a, pointwise_hi_pct=b,
                **criteria(kind, len(x), minimum, point, lo, hi))


def summarize(groups):
    summaries, checks, influence = [], [], []
    for u in (1, 3):
        for kind in KINDS:
            subset = [g for g in groups if g['users']==u and g['kind']==kind and g['eligible']]
            subset.sort(key=lambda g:g['block'])
            key = dict(users=u, kind=kind, k=next(g['k'] for g in groups
                       if g['users']==u and g['kind']==kind))
            values = {r['block']:r['log_ratio'] for r in subset}
            assert len(values)==len(subset)
            if kind in TARGETS:
                direct = {r['block']:r['log_direct'] for r in subset}
                for label, obs, n in [('primary', values, 10), ('direct', direct, 10),
                                      ('adjacent', adjacent(values), 5)]:
                    summaries.append(dict(**key, analysis=label, **estimate(obs, kind, n)))
            if len(values)<2:
                continue
            x = list(values.values())
            block = list(values)
            lo,hi = interval(x)
            for b in block:
                influence.append(dict(**key, omitted=b,
                    change_pct=pct(mean(v for i,v in values.items() if i!=b))))
            lagged = [(values[b],values[b+1]) for b in block if b+1 in values]
            def component(metric, sample=subset):
                return pct(mean(g[metric] for g in sample)) if sample else None
            checks.append(dict(**key, n=len(x), change_pct=pct(mean(x)), lo_pct=pct(lo), hi_pct=pct(hi),
                sd_log_pp=100*stdev(x), rho_time=spearmanr(block,x).statistic,
                lag1_r=pearsonr(*zip(*lagged)).statistic if len(lagged)>=3 else None,
                ref_first_pct=component('log_ratio',[g for g in subset if g['first']=='ref']),
                cand_first_pct=component('log_ratio',[g for g in subset if g['first']=='cand']),
                power_pct=component('log_w'), throughput_pct=component('log_rate'),
                sham_alerts=sum(v>math.log1p(.05) for v in x) if kind=='sham' else None))
    return summaries, checks, influence


def contrast(groups):
    x = {(g['block'],g['users']): g['log_ratio'] for g in groups
         if g['eligible'] and g['kind']=='anchor'}
    diffs = [100*(x[b,3]-x[b,1]) for b,u in sorted(x) if u==1 and (b,3) in x]
    lo, hi = interval(diffs)
    return dict(matched_blocks=len(diffs), difference_log_pp=mean(diffs) if diffs else None,
                lo_log_pp=lo, hi_log_pp=hi, positive=sum(d>0 for d in diffs))
