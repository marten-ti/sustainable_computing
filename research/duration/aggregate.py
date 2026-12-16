"""Summarize sessions without treating adjacent seconds, paired looks or sessions as IID."""
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys
import numpy as np
from scipy.stats import spearmanr, binom
from analyze import WINDOWS, exact
from advisor import advise

A,B,C,OUT = map(Path,sys.argv[1:5])
OUT.mkdir(parents=True,exist_ok=True)


def read(root,file):
    with (root/'study'/file).open() as f:
        return list(csv.DictReader(f))


def write(name,data):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)


def quality():
    rows,diagnostics,periods=[],[],[]
    for name,root in zip('ABC',(A,B,C)):
        events=[json.loads(line) for line in (root/'study/journal.jsonl').read_text().splitlines()]
        attempts=read(root,'attempts.csv')
        validation=[r for r in attempts if r['stage']=='validation']
        sample=read(root,'rapl.csv')
        epochs=np.array([float(r['epoch']) for r in sample])
        joules=np.diff([int(r['energy_uj']) for r in sample])
        joules[joules<0]+=int(sample[0]['range_uj'])
        measured=read(root,'periods.csv')
        for r in measured:
            periods.append(dict(session=name,**r))
        periods.append(dict(session=name,stage='trace_total',start_epoch=epochs[0],end_epoch=epochs[-1],
                            wall_s=epochs[-1]-epochs[0],package_j=joules.sum()/1e6))
        periods.append(dict(session=name,stage='outside_stages',start_epoch='',end_epoch='',
                        wall_s=epochs[-1]-epochs[0]-sum(float(r['wall_s']) for r in measured),
                        package_j=joules.sum()/1e6-sum(float(r['package_j']) for r in measured)))
        prefixes=read(root,'prefixes.csv')
        full=[r for r in prefixes if int(r['seconds'])==(45 if name=='C' else 100) and r['stage']=='validation']
        diff=np.array([100*(float(r['direct_j'])/float(r['package_j'])-1) for r in full])
        ok=[r for r in validation if r['status']=='ok']
        assert len(ok)==len(full)
        rows.append(dict(session=name,arms=len(validation),valid=len(ok),
              functional=sum(r['status']=='functional' for r in validation),
              infrastructure=sum(r['status']=='infrastructure' for r in validation),
              departures=sum(e['event']=='departure' for e in events),
              replays=sum(e['event']=='replay' for e in events),
              requests=sum(int(r['requests'] or 0) for r in validation),
              failed_requests=sum(int(r['failures'] or 0) for r in validation),
              checkouts_ok=sum(int(r['checkouts']) for r in ok),
              max_direct_gap_s=max(np.diff(epochs)),native_min_n=min(int(r['native_samples']) for r in full),
              max_native_gap_s=max(float(r['max_gap_s']) for r in full),
              median_abs_meter_diff_pct=np.median(abs(diff)),max_abs_meter_diff_pct=max(abs(diff)),
              temp_min=min(float(r['temp_c']) for r in ok),temp_max=max(float(r['temp_c']) for r in ok),
              throttles=int(sample[-1]['throttles'])-int(sample[0]['throttles']),
              mean_p95_ms=st.mean(float(r['p95_ms']) for r in ok),
              max_peak_cpu=max(float(r['peak_cpu']) for r in ok)))
        meta={r['id']:r for r in ok}
        valid={r['group'] for r in read(root,'comparison-status.csv') if r['status']=='valid'}
        for d in ([45] if name=='C' else WINDOWS):
            refs=[r for r in prefixes if r['role']=='ref' and int(r['seconds'])==d
                  and r['id'].rsplit('-',1)[0] in valid]
            for part in (['all','p1','p2'] if name=='C' else ['all']):
                sub=[r for r in refs if part=='all' or r['id'].endswith('-'+part+'-ref')]
                x=[float(r['j_per_checkout']) for r in sub]
                def rho(col):
                    return spearmanr(col,x).statistic if len(set(col))>1 else None
                diagnostics.append(dict(session=name,seconds=d,pair=part,n=len(x),mean_j_unit=st.mean(x),
                          cv_pct=100*st.stdev(x)/st.mean(x),time_rho=rho(range(len(x))),
                          temp_rho=rho([float(meta[r['id']]['temp_c']) for r in sub]),
                          phase_rho=rho([float(r['phase_s']) for r in sub]),
                          lag1_rho=spearmanr(x[:-1],x[1:]).statistic))
    write('integrity.csv',rows)
    write('diagnostics.csv',diagnostics)
    write('periods.csv',periods)
    return diagnostics


def economics(diags):
    resources,scenarios=[],[]
    def add(name,d,policy,condition,rows,kind):
        valid=[x for x in rows if x['alert'] is not None]
        n=len(rows)
        alerts=sum(x['alert'] for x in valid)
        energy=st.mean(x['j'] for x in rows)
        seconds=st.mean(x['s'] for x in rows)
        lo,hi=exact(alerts,n)
        result=dict(session=name,seconds=d,policy=policy,condition=condition,cost_type=kind,
                    attempted=n,valid=len(valid),alerts=alerts,alerts_per_attempt=alerts/n,lower=lo,upper=hi,
                    change=math.expm1(st.mean(x['log'] for x in valid)),mean_j=energy,mean_s=seconds,
                    kwh_per_100=energy/36000,runner_hours_per_100=seconds/36)
        resources.append(result)
        return result
    for name,root in zip('ABC',(A,B,C)):
        if name=='C':
            rows=read(root,'policies.csv')
            variants=[(45,p) for p in ('single','repeat_all','conditional')]
        else:
            rows=read(root,'decisions.csv')
            variants=[(d,'single') for d in WINDOWS]
            status=read(root,'comparison-status.csv')
            for bounds in (False,True):
                result=advise(rows,bounds=bounds)
                (OUT/f'advisor-{name}-{"bounds" if bounds else "point"}.json').write_text(json.dumps(result,indent=2))
        for d,policy in variants:
            e=next(row['mean_j_unit'] for row in diags if row['session']==name
                   and row['seconds']==d and row['pair']=='all')
            samples=[]
            if name=='C':
                for r in rows:
                    if r['policy']!=policy:
                        continue
                    samples.append(dict(condition=r['condition'],j=float(r['package_j']),s=float(r['wall_s']),
                                   log=math.log1p(float(r['effect_pct'])/100) if r['effect_pct'] else None,
                                   alert=int(r['alert']) if r['alert'] else None))
                kind='replay' if policy=='conditional' else 'measured pairs'
            else:
                for r in rows:
                    if int(r['seconds'])==d:
                        samples.append(dict(condition=r['condition'],j=float(r['package_j_projected']),
                                      s=float(r['wall_s_projected']),log=float(r['log_effect']),alert=int(r['alert'])))
                for r in status:
                    if r['status']=='invalid':
                        samples.append(dict(condition=r['condition'],j=float(r['full_rapl_j']),
                                       s=float(r['full_wall_s']),log=None,alert=None))
                kind='measured pairs' if d==100 else 'projected prefix, failures charged in full'
            by={case:add(name,d,policy,case,[x for x in samples if case=='mix' or x['condition']==case],kind)
                for case in ('low','high','sham','mix')}
            pos=by['high']
            # Hold the physical effect fixed across C policies to avoid selection-induced shifts.
            r=pos['change']
            if name=='C':
                r=math.expm1(st.mean(math.log1p(float(x['effect_pct'])/100) for x in rows
                            if x['policy']=='repeat_all' and x['condition']=='high' and x['valid']=='1'))
            for near in (0.,.1,1.):
                for p in (.001,.01,.05):
                    def cost(field):
                        return p*pos[field]+(1-p)*(near*by['low'][field]+(1-near)*by['sham'][field])
                    j=cost('mean_j')
                    q=pos['alerts_per_attempt']
                    hits=p*q
                    alerts=cost('alerts_per_attempt')
                    for f in (.5,1.):
                        def payback(detect):
                            return j/(p*detect*f*e*r) if detect>0 and r>0 else 'infinite'
                        scenarios.append(dict(session=name,seconds=d,policy=policy,near_share_negative=near,
                               prevalence=p,fix_fraction=f,detection_per_attempt=q,achieved_change=r,
                               reference_j_unit=e,expected_j=j,expected_wall_s=cost('mean_s'),
                               runner_hours_per_100=cost('mean_s')/36,kwh_per_100=j/36000,
                               projected_alerts_per_100=100*alerts,projected_precision=hits/alerts if alerts else None,
                               operations=payback(q),favorable_q_operations=payback(pos['upper']),
                               adverse_q_operations=payback(pos['lower'])))
    write('costs.csv',resources)
    write('break-even.csv',scenarios)

    # Conditional repetition versus a single 45 s pair under a common physical effect.
    diagnostic=[]
    main=[x for x in scenarios if x['session']=='C' and x['fix_fraction']==.5 and x['prevalence']==.01]
    def at(policy,near):
        return next(x for x in main if x['policy']==policy and x['near_share_negative']==near)
    def gap(near):
        return at('conditional',near)['operations']-at('single',near)['operations']
    crossing=-gap(0)/(gap(1)-gap(0))
    for near in (0.,.1,1.):
        x,y=at('conditional',near),at('single',near)
        p,q=x['prevalence'],x['detection_per_attempt']
        incremental=(x['expected_j']-y['expected_j'])/(p*(q-y['detection_per_attempt'])*
                     x['fix_fraction']*x['reference_j_unit']*x['achieved_change']) if q>y['detection_per_attempt'] else None
        for false_alarm in (.001,.01,.05):
            diagnostic.append(dict(near_share_negative=near,assumed_negative_alert_rate=false_alarm,
                 prevalence=p,precision=p*q/(p*q+(1-p)*false_alarm),
                 crossover_near_share=crossing if 0<=crossing<=1 else None,
                 incremental_operations=incremental))
    write('deployment-sensitivity.csv',diagnostic)


def planning():
    out=[]
    for n in range(10,1001):
        a,b=np.arange(n+1),np.arange(n+1)
        low=int(np.count_nonzero(binom.cdf(a,n,.05)<=.025))-1
        high=int(n+1-np.count_nonzero(binom.sf(b-1,n,.8)<=.025))
        out.append(dict(n=n,max_low_alerts=low,min_high_hits=high,
                    power_low_at_1pct=binom.cdf(low,n,.01),power_high_at_90pct=binom.sf(high-1,n,.90)))
    write('planning.csv',out)


if __name__=='__main__':
    economics(quality())
    planning()
