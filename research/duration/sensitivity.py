"""Post hoc duration and meter checks. Keep these out of the frozen primary analysis."""
import csv
import math
import statistics as st
from pathlib import Path
import sys
import numpy as np
from analyze import exact

out=Path(sys.argv[1])


def read(path):
    with (out/path).open() as f:
        return list(csv.DictReader(f))


def write(path,rows):
    with (out/path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def sensitivity():
    rows=read('C/study/decisions.csv')
    status=read('C/study/comparison-status.csv')
    locked=read('C/study/policies.csv')
    comparisons=[]
    for field in ('effect_pct','direct_effect_pct'):
        for d in (10,15,20,30,45):
            by={r['group']:r for r in rows if int(r['seconds'])==d}
            for a,b in zip(status[::2],status[1::2]):
                if a['status']=='not_run':
                    continue
                x,y=by.get(a['group']),by.get(b['group'])
                repeat=x is not None and float(x[field])>4
                needed=[(a,x),(b,y)] if repeat else [(a,x)]
                valid=all(z is not None for _,z in needed)
                alert=None
                if valid:
                    alert=int(st.mean(math.log1p(float(z[field])/100) for _,z in needed)>math.log1p(.05))
                j=sum(float(z['package_j_projected']) if z else float(r['full_rapl_j']) for r,z in needed)
                t=sum(float(z['wall_s_projected']) if z else float(r['full_wall_s']) for r,z in needed)
                key=a['group'][:-3]
                if d==45 and field=='effect_pct':
                    ref=next(r for r in locked if r['decision']==key and r['policy']=='conditional')
                    assert ref['alert']==('' if alert is None else str(alert))
                    assert math.isclose(j,float(ref['package_j']),abs_tol=1e-6)
                comparisons.append(dict(meter=field,seconds=d,decision=key,condition=a['condition'],block=a['block'],
                    repeat=int(repeat),alert=alert,valid=int(valid),projected_j=j,projected_s=t))
    write('exploratory-decisions.csv',comparisons)
    output=[]
    for field in ('effect_pct','direct_effect_pct'):
        for d in (10,15,20,30,45):
            for case in ('low','high','sham','mix'):
                group=[r for r in comparisons if r['meter']==field and r['seconds']==d
                       and (case=='mix' or r['condition']==case)]
                k=sum(r['alert'] or 0 for r in group)
                n=sum(r['valid'] for r in group)
                lo,hi=exact(k,n)
                output.append(dict(meter=field,seconds=d,condition=case,attempts=len(group),valid=n,
                     alerts=k,lower=lo,upper=hi,repeats=sum(r['repeat'] for r in group),
                     mean_projected_j=st.mean(r['projected_j'] for r in group),
                     mean_projected_s=st.mean(r['projected_s'] for r in group)))
    write('exploratory-duration.csv',output)


def order_and_spread():
    rows=[]
    for ses in 'ABC':
        data=read(ses+'/study/decisions.csv')
        for d in ([45] if ses=='C' else [45,80,100]):
            for cond in ('low','high'):
                sub=[r for r in data if int(r['seconds'])==d and r['condition']==cond]
                for order in ['ref','cand']:
                    items=[r for r in sub if r['first_role']==order]
                    logs=[float(r['log_effect']) for r in items]
                    rows.append(dict(session=ses,seconds=d,control=cond,first=order,n=len(items),
                         geometric_pct=100*math.expm1(st.mean(logs)),median_pct=np.median([float(r['effect_pct']) for r in items]),
                         log_sd_pct=100*st.stdev(logs),alerts=sum(int(r['alert']) for r in items)))
    write('order.csv',rows)
    outcomes=read('C/study/policies.csv')
    paired=[]
    for case in ('low','high','sham'):
        sub=[r for r in outcomes if r['policy']=='repeat_all' and r['valid']=='1' and r['condition']==case]
        x,y=[np.log1p(np.array([float(r[k]) for r in sub])/100) for k in ('pair1_pct','pair2_pct')]
        paired.append(dict(condition=case,n=len(x),sd1_pct=100*x.std(ddof=1),sd2_pct=100*y.std(ddof=1),
                      correlation=np.corrcoef(x,y)[0,1],sd_mean_pct=100*((x+y)/2).std(ddof=1),
                      hits_lost=sum((x>math.log1p(.05))&((x+y)/2<=math.log1p(.05))).item(),
                      hits_gained=sum((x<=math.log1p(.05))&((x+y)/2>math.log1p(.05))).item()))
    write('replication.csv',paired)


def mechanism():
    result=[]
    for session in 'ABC':
        base=session+'/study/'
        valid={r['group'] for r in read(base+'comparison-status.csv') if r['status']=='valid'}
        arms={r['id']:r for r in read(base+'attempts.csv') if r['stage']=='validation'}
        rows=read(base+'prefixes.csv')
        for d in ([45] if session=='C' else [45,80,100]):
            items={r['id']:r for r in rows if int(r['seconds'])==d}
            for case in ('low','high','sham'):
                keys=sorted(k for k in valid if items[k+'-ref']['condition']==case)
                row=dict(session=session,seconds=d,control=case,n=len(keys))
                for table,field in [(items,'package_w'),(items,'throughput'),(items,'j_per_checkout')]:
                    row[field+'_change_pct']=100*math.expm1(st.mean(math.log(float(table[k+'-cand'][field])/
                                                float(table[k+'-ref'][field])) for k in keys))
                if d==(45 if session=='C' else 100):
                    for field in ('p95_ms','generator_cpu_s','app_j_window'):
                        row[field+'_change_pct']=100*math.expm1(st.mean(math.log(float(arms[k+'-cand'][field])/
                                                float(arms[k+'-ref'][field])) for k in keys))
                else:
                    for field in ('p95_ms','generator_cpu_s','app_j_window'):
                        row[field+'_change_pct']=None
                result.append(row)
    write('mechanism.csv',result)


if __name__=='__main__':
    sensitivity()
    order_and_spread()
    mechanism()
