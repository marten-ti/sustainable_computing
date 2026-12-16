"""Independent 45 s validation. Use the same first and second pair for every policy."""
import json
import math
import statistics
import numpy as np
from analyze import DATA, direct, pairwise, read, write, exact
from advisor import score

POLICIES = ('single', 'repeat_all', 'conditional')
LEVELS = ('sham','low','high')


def combine(events):
    decisions, status = pairwise(events, direct())
    records = {r['group']:r for r in decisions if r['seconds']==45}
    prefix = {r['id']:r for r in read('prefixes.csv') if r['seconds']=='45'}
    complete = {int(e['block']) for e in events if e['event']=='complete_block'}
    out = []
    for a,b in zip(status[::2],status[1::2]):
        key = a['group'][:-3]
        assert a['group']==key+'-p1' and b['group']==key+'-p2'
        assert a['first_role']!=b['first_role'] and a['condition']==b['condition']
        if int(a['block']) not in complete:
            continue
        assert all(r['status'] in ('invalid','valid') for r in (a,b))
        first, second = [records.get(r['group']) for r in (a,b)]
        def inputs(r):
            x,y = (prefix[r['group']+'-'+role] for role in ('ref','cand'))
            return dict(ref_j=x['package_j'],cand_j=y['package_j'],ref_units=x['checkouts'],
                        cand_units=y['checkouts'],id=r['group'],context='C-45s',valid=True,
                        order='AB' if r['first_role']=='ref' else 'BA')
        for policy in POLICIES:
            use_b = policy=='repeat_all' or (policy=='conditional' and first is not None
                                              and first['log_effect']>math.log1p(.04))
            used = [a,b] if use_b else [a]
            valid = first is not None and (not use_b or second is not None)
            x = alt = alert = alt_alert = None
            if valid:
                values = [first,second] if use_b else [first]
                x = statistics.mean(z['log_effect'] for z in values)
                alt = statistics.mean(math.log1p(z['direct_effect_pct']/100) for z in values)
                alert = int(x>math.log1p(.05))
                alt_alert = int(alt>math.log1p(.05))
                if policy=='conditional':
                    answer = score([inputs(z) for z in values])
                    assert answer['result']==('alert' if alert else 'no_alert')
                    assert math.isclose(answer['change_pct'], math.expm1(x)*100, abs_tol=1e-8)
            out.append(dict(decision=key,block=int(a['block']),condition=a['condition'],policy=policy,
                         first_role=a['first_role'],valid=int(valid),pairs=len(used),alert=alert,
                         effect_pct=None if x is None else math.expm1(x)*100,
                         direct_alert_same_pairs=alt_alert, wall_s=sum(z['full_wall_s'] for z in used),
                         package_j=sum(z['full_rapl_j'] for z in used),
                         pair1_pct=first and first['effect_pct'],pair2_pct=second and second['effect_pct']))
    write('policies.csv',out)
    return out


def evaluate(rows):
    blocks = sorted({r['block'] for r in rows})
    rng = np.random.default_rng(20261216)
    draw = rng.integers(len(blocks),size=(20000,len(blocks)))
    def boot(sample,key):
        groups = [[key(r) for r in sample if r['block']==b] for b in blocks]
        sums = np.array([sum(g) for g in groups])[draw].sum(axis=1)
        n = np.array([len(g) for g in groups])[draw].sum(axis=1)
        return np.divide(sums,n,out=np.full(len(draw),np.nan),where=n>0)
    def interval(x):
        return np.nanpercentile(x,[2.5,97.5]) if np.isfinite(x).any() else (None,None)
    summaries, contrasts = [], []
    for level in (*LEVELS,'mix'):
        subset = [r for r in rows if level=='mix' or r['condition']==level]
        by_policy = {p:[r for r in subset if r['policy']==p] for p in POLICIES}
        for p,sample in by_policy.items():
            valid = [r for r in sample if r['valid']]
            n,t = len(valid), len(sample)
            h = sum(r['alert'] for r in valid)
            low,high = exact(h,n)
            def log_ratio(r):
                return math.log1p(r['effect_pct']/100)
            el,eh = interval(100*np.expm1(boot(valid,log_ratio)))
            cl,ch = interval(boot(sample,lambda r:r['package_j']))
            def shift(s):
                return 100*math.expm1(statistics.mean(map(log_ratio,s))) if s else None
            summaries.append(dict(policy=p,condition=level,attempted=t,valid=n,alerts=h,rate=h/n if n else None,
                            lower=low,upper=high,attempt_floor=h/t,attempt_ceiling=(h+t-n)/t,
                            geometric_pct=shift(valid),effect_low_pct=el,effect_high_pct=eh,
                            ref_first_pct=shift([r for r in valid if r['first_role']=='ref']),
                            cand_first_pct=shift([r for r in valid if r['first_role']=='cand']),
                            repeats=sum(r['pairs']==2 for r in sample),
                            disagreements=sum(r['alert']!=r['direct_alert_same_pairs'] for r in valid),
                            mean_wall_s=statistics.mean(r['wall_s'] for r in sample),
                            mean_package_j=statistics.mean(r['package_j'] for r in sample),
                            cost_lower_j=cl,cost_upper_j=ch))
        for left,right in [('conditional','single'),('conditional','repeat_all'),('repeat_all','single')]:
            data = []
            for x,y in zip(by_policy[left],by_policy[right],strict=True):
                assert x['decision']==y['decision']
                data.append(dict(block=x['block'],alert=(x['alert']-y['alert']) if x['valid'] and y['valid'] else None,
                            package_j=x['package_j']-y['package_j'], wall_s=x['wall_s']-y['wall_s']))
            for metric in ('alert','package_j','wall_s'):
                if metric=='alert' and level=='mix':
                    continue
                usable = [r for r in data if r[metric] is not None]
                lo,hi = interval(boot(usable,lambda r:r[metric]))
                contrasts.append(dict(left=left,right=right,condition=level,metric=metric,common=len(usable),
                    difference=statistics.mean(r[metric] for r in usable) if usable else None,lower=lo,upper=hi))
    write('policy-summary.csv',summaries)
    write('paired-contrasts.csv',contrasts)
    for r in summaries:
        print(r['policy'],r['condition'],r['alerts'],r['valid'],round(r['mean_wall_s'],2),round(r['mean_package_j']))


if __name__=='__main__':
    events = list(map(json.loads,(DATA/'journal.jsonl').read_text().splitlines()))
    evaluate(combine(events))
