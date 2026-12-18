"""Secondary audit of prior claims. No control from the new session labels a prior case."""
import csv
import math
from pathlib import Path
from statistics import mean, stdev
import sys
from scipy.stats import binomtest
from inference import interval, pct

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'transfer/study-2026-12-16/study'
FIRST = HERE.parent/'duration/study-2026-12-15/C/study'


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def matched(a, b):
    """Count alert switches under pairing. The conditional p assumes exchangeable directions."""
    assert set(a)==set(b)
    both = sum(a[i] and b[i] for i in a)
    left = sum(a.values())-both
    right = sum(b.values())-both
    p = binomtest(right, left+right, .5).pvalue if left+right else 1.
    return dict(n=len(a), neither=len(a)-both-left-right, only_30=left, only_45=right,
                both=both, difference_pp=100*(right-left)/len(a), exact_p=p)


def historical(dest):
    decisions = read(OLD/'decisions.csv')
    assert all(r['valid']=='1' for r in decisions)
    by_key = {(int(r['matched']), int(r['users']), int(r['seconds']), r['policy']):r for r in decisions}
    assert len(by_key)==len(decisions)==288
    rows, sensitivity = [], []
    for condition in ('sham','low','high'):
        ids = sorted({int(r['matched']) for r in decisions if r['condition']==condition})
        for u in (1,3):
            def alerts(d):
                return {i:int(by_key[i,u,d,'conditional']['alert']) for i in ids}
            rows.append(dict(users=u, condition=condition, **matched(alerts(30),alerts(45))))
        # This gives each of six time blocks equal weight. The original analysis
        # gave each matched set equal weight, with one or two sets per dose/block.
        diffs = {}
        for i in ids:
            def effect(u,d):
                return 100*float(by_key[i,u,d,'always']['log_effect'])
            b = int(by_key[i,1,30,'always']['block'])
            loc = diffs.setdefault(b,[])
            d30, d45 = [effect(3,d)-effect(1,d) for d in (30,45)]
            loc.append(((d30+d45)/2, d45-d30))
        for j,label in enumerate(('load','interaction')):
            x = [mean(z[j] for z in v) for v in diffs.values()]
            lo,hi = interval(x)
            sensitivity.append(dict(condition=condition, measure=label, blocks=len(x),
              log_pp=mean(x), lo_log_pp=lo, hi_log_pp=hi))
    write(dest/'historical-matched.csv',rows)
    write(dest/'historical-blocks.csv',sensitivity)
    prev = read(FIRST/'policies.csv')
    initial = [math.log1p(float(r['effect_pct'])/100) for r in prev
               if r['policy']=='repeat_all' and r['condition']=='high' and r['valid']=='1']
    later = [float(r['log_effect']) for r in decisions if r['policy']=='always' and r['condition']=='high'
             and r['users']=='3' and r['seconds']=='45']
    stats = []
    for name,x in [('first_45',initial),('transfer_45',later)]:
        stats.append(dict(session=name,n=len(x),geometric_pct=pct(mean(x)),sd_log_pp=100*stdev(x),
             above_5=sum(q>math.log1p(.05) for q in x),
             within_0_25_pp=sum(abs(pct(q)-5)<=.25 for q in x)))
    write(dest/'historical-45.csv',stats)


def payback(cost, prevalence, response, fix, energy, change):
    benefit = prevalence*response*fix*energy*change
    return cost/benefit if benefit>0 else math.inf


def amortize(dest):
    costs = read(dest/'costs.csv')
    total = sum(float(r['package_j']) for r in costs if r['scope']=='trace')
    u3 = sum(float(r['package_j']) for r in costs if r['section'].startswith('u3_'))
    base = [r for r in read(OLD/'break-even.csv') if r['users']=='3' and r['policy']=='conditional'
            and float(r['prevalence'])==.01 and float(r['fix'])==.5 and float(r['near'])==0]
    assert len(base)==2
    table = []
    for scope,budget in [('prior_only',0.),('three_user_pairs',u3),('entire_trace',total)]:
        for n in ([1] if budget==0 else [100,1000,10000]):
            for row in base:
                c = float(row['expected_test_j'])
                q = float(row['high_alerts_per_attempt'])
                e = float(row['proxy_j_unit'])
                r = float(row['calibrated_change'])
                assert math.isclose(payback(c,.01,q,.5,e,r),float(row['operations']))
                table.append(dict(scope=scope, amortization_checks=n if budget else None,
                    seconds=row['seconds'], prior_test_j=c, calibration_j=budget,
                    j_per_check=c+budget/n, prior_alert_fraction=q, proxy_j=e, prior_change=r,
                    operations=payback(c+budget/n,.01,q,.5,e,r)))
    write(dest/'amortization.csv',table)


if __name__=='__main__':
    dest = Path(sys.argv[1])/'study'
    historical(dest)
    amortize(dest)
